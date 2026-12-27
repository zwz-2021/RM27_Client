#include "MqttDataSource.h"

#include "application/HeavyControlWriteClock.h"
#include "domain/PositionAccess.h"
#include "protocol/BasicCodec.h"
#include <MQTTAsync.h>
#include <QHostAddress>
#include <QHostInfo>
#include <QPointer>
#include <QThread>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstring>
#include <mutex>
#include <optional>
#include <utility>
#include <variant>
#include <vector>

namespace rm27::transport {
namespace {

using Clock = std::chrono::steady_clock;

// 最新值允许覆盖。有序消息不能跳过中间的身份、局次或事件。
// Valid 表示先解码再入队，避免坏包挤掉有效数据。字节块另按最近若干份保留。
enum class Storage { Latest, LatestValid, Ordered, OrderedValid, RecentBlocks };

struct ReceiveTopic {
    const char *name;
    Storage storage = Storage::Latest;
    std::size_t capacity = 1;
    const char *queueLabel = nullptr;
    bool (*fieldAccess)(domain::OperatorSeat, int) = nullptr;
    bool affectsControl = false;

    bool decodeBeforeQueue() const
    {
        return storage == Storage::LatestValid || storage == Storage::OrderedValid
            || storage == Storage::RecentBlocks;
    }
};

// 订阅资格来自领域层。下列容量只限制本机暂存量，不代表协议频率。
constexpr std::array<ReceiveTopic, 20> topics{{
    {"GameStatus", Storage::Ordered, 32, "比赛状态", nullptr, true},
    {"GlobalUnitStatus"},
    {"GlobalLogisticsStatus", Storage::LatestValid},
    {"RobotStaticStatus", Storage::Ordered, 8, "静态身份", nullptr, true},
    {"RobotDynamicStatus", Storage::LatestValid},
    {"RobotModuleStatus"},
    {"RobotInjuryStat", Storage::Ordered, 8, "受伤统计"},
    {"RobotRespawnStatus", Storage::Ordered, 8, "复活状态"},
    {"GlobalSpecialMechanism", Storage::Ordered, 8, "全局特殊机制"},
    {"Event", Storage::Ordered, 32, "比赛事件"},
    {"RuneStatusSync", Storage::OrderedValid, 8, "能量机关", domain::receivesRuneStatus},
    {"RobotPerformanceSelectionSync", Storage::OrderedValid, 8, "性能选择", domain::receivesPerformanceSelection},
    {"Buff", Storage::OrderedValid, 32, "增益", domain::isHeavySeat},
    {"PenaltyInfo", Storage::OrderedValid, 32, "判罚", domain::isOperatorSeat},
    {"CustomByteBlock", Storage::RecentBlocks, 16, "自定义下行", domain::isOperatorSeat},
    {"TechCoreMotionStateSync", Storage::OrderedValid, 8, "科技核心运动状态", domain::receivesTechCoreMotionState},
    {"RobotPosition", Storage::OrderedValid, 8, "位置", domain::receivesPosition},
    {"SentryStatusSync", Storage::OrderedValid, 8, "哨兵姿态", domain::receivesSentryStatus},
    {"SentryCtrlResult", Storage::OrderedValid, 32, "哨兵干预结果", domain::receivesSentryCtrlResult},
    {"DartSelectTargetStatusSync", Storage::OrderedValid, 8, "飞镖状态", domain::receivesDartStatus},
}};

constexpr int MaxPayloadBytes = 1024 * 1024;
constexpr int MaxQos = 1;
constexpr int RejectedSubscription = 0x80;
constexpr int KeepAliveSeconds = 10;
constexpr int MailboxPollMs = 20;
constexpr int InitialRetryMs = 500;
constexpr int MaxRetryMs = 4000;

QString codeText(int code)
{
    const char *text = MQTTAsync_strerror(code);
    return QStringLiteral("%1 (%2)").arg(code).arg(QString::fromUtf8(text ? text : "unknown"));
}

struct PendingPacket {
    std::size_t topicIndex;
    std::variant<QByteArray, domain::BasicMessage> payload;
    quint64 arrival;
    Clock::time_point receivedAt;

    qint64 ageMs() const
    {
        return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - receivedAt).count();
    }
};

using Mailbox = std::array<std::vector<PendingPacket>, topics.size()>;

} // namespace

struct MqttDataSource::ReceivedBatch {
    QString failure;
    QString diagnostic;
    bool connected = false;
    bool allAccepted = false;
    Mailbox mailbox;

    // 按到达顺序合并各主题，保留局次和身份切换相对于其他报文的位置。
    std::vector<PendingPacket> inArrivalOrder()
    {
        std::vector<PendingPacket> packets;
        for (auto &queue : mailbox) {
            for (auto &packet : queue)
                packets.push_back(std::move(packet));
        }
        std::sort(packets.begin(), packets.end(), [](const auto &left, const auto &right) {
            return left.arrival < right.arrival;
        });
        return packets;
    }
};

struct MqttDataSource::Context {
    struct Subscription {
        Context *owner;
        std::size_t index;
    };

    std::mutex mutex;
    bool accepting = true;
    bool connected = false;
    std::vector<std::size_t> topicIndices;
    std::array<bool, topics.size()> accepted{};
    Mailbox mailbox;
    quint64 arrival = 0;
    std::size_t pendingControlState = 0;
    bool controlInFlight = false;
    std::shared_ptr<application::HeavyControlWriteClock> controlWrites;
    std::array<Subscription, topics.size()> subscriptions;
    QString failure;
    QString diagnostic;

    Context(domain::OperatorSeat seat, int robotId)
    {
        for (std::size_t i = 0; i < topics.size(); ++i) {
            if (const auto allowed = topics[i].fieldAccess; allowed && !allowed(seat, robotId))
                continue;
            topicIndices.push_back(i);
            subscriptions[i] = {this, i};
        }
    }

    ReceivedBatch takeBatch()
    {
        std::lock_guard lock(mutex);
        ReceivedBatch batch;
        batch.failure.swap(failure);
        batch.diagnostic.swap(diagnostic);
        batch.connected = connected;
        batch.allAccepted = std::all_of(topicIndices.begin(), topicIndices.end(),
            [this](std::size_t index) { return accepted[index]; });
        // 先到的数据留在有界队列内，全部 SUBACK 通过后才交给 Qt。
        if (batch.allAccepted)
            batch.mailbox.swap(mailbox);
        return batch;
    }

    // 与回调共用一把锁。原子检查连接、待交付状态和上次写出时间，再占用唯一在途位置。
    QString reserveControl()
    {
        std::lock_guard lock(mutex);
        if (!accepting || !connected || !failure.isEmpty()) {
            return QStringLiteral("当前 MQTT 连接已失效。");
        }
        if (pendingControlState != 0) {
            return QStringLiteral("请等待本次身份或比赛状态处理完成。");
        }
        if (controlInFlight) {
            return QStringLiteral("上一份自定义控制数据仍在传输中。");
        }
        if (!controlWrites->ready(Clock::now())) {
            return QStringLiteral("距离上次写出不足 1/75 秒，已丢弃本次样本。");
        }
        controlInFlight = true;
        return {};
    }

    // Paho 立即拒绝时由调用方直接反馈。异步失败留给 Qt 取走，旧连接不再发诊断。
    void releaseControl(const QString &error = {})
    {
        std::lock_guard lock(mutex);
        controlInFlight = false;
        if (accepting && !error.isEmpty()) {
            diagnostic = error;
        }
    }

    static void controlSent(void *data, MQTTAsync_successData *)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        // QoS 0 成功仅表示本地写完。先更新时间再允许下一次提交。
        self.controlWrites->record(Clock::now());
        self.controlInFlight = false;
    }

    static void controlFailed(void *data, MQTTAsync_failureData *response)
    {
        auto &self = *static_cast<Context *>(data);
        const int code = response ? response->code : MQTTASYNC_FAILURE;
        self.releaseControl(QStringLiteral("自定义控制数据发送失败：%1").arg(codeText(code)));
    }

    static void connectedCallback(void *data, MQTTAsync_successData *)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        if (self.accepting)
            self.connected = true;
    }

    static void connectFailed(void *data, MQTTAsync_failureData *response)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        if (self.accepting && self.failure.isEmpty()) {
            self.failure = QStringLiteral("MQTT 连接失败：%1")
                .arg(codeText(response ? response->code : MQTTASYNC_FAILURE));
        }
    }

    static void connectionLost(void *data, char *)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        if (self.accepting && self.failure.isEmpty())
            self.failure = QStringLiteral("MQTT 连接已断开。");
    }

    static void subscribed(void *data, MQTTAsync_successData *response)
    {
        auto &subscription = *static_cast<Subscription *>(data);
        auto &self = *subscription.owner;
        std::lock_guard lock(self.mutex);
        if (!self.accepting || !self.failure.isEmpty())
            return;
        const int qos = response ? response->alt.qos : RejectedSubscription;
        if (qos >= 0 && qos <= MaxQos) {
            self.accepted[subscription.index] = true;
        } else {
            self.failure = QStringLiteral("订阅被拒绝或 QoS 超过 1：%1（返回 %2）")
                .arg(QString::fromLatin1(topics[subscription.index].name)).arg(qos);
        }
    }

    static void subscribeFailed(void *data, MQTTAsync_failureData *response)
    {
        auto &subscription = *static_cast<Subscription *>(data);
        auto &self = *subscription.owner;
        std::lock_guard lock(self.mutex);
        if (!self.accepting || !self.failure.isEmpty())
            return;
        const QString topic = QString::fromLatin1(topics[subscription.index].name);
        const int code = response ? response->code : MQTTASYNC_FAILURE;
        // Paho 1.3.15 将 MQTT 3.1.1 的 0x80 拒订交给失败回调。
        if (code == MQTT_BAD_SUBSCRIBE) {
            self.failure = QStringLiteral("Broker 拒绝订阅 %1（SUBACK 0x80）。").arg(topic);
        } else {
            self.failure = QStringLiteral("订阅失败：%1，%2").arg(topic, codeText(code));
        }
    }
    // 以下收包步骤在单次连接的锁内执行。Paho 释放原消息后，只能保留副本或解码结果。
    std::optional<std::size_t> findTopic(const char *name, int nameLength) const
    {
        // 显式长度可能包含中间的零字节，不能用截断后的前缀匹配。
        const auto bytes = nameLength > 0 ? std::size_t(nameLength) : std::strlen(name);
        for (const auto index : topicIndices) {
            const char *expected = topics[index].name;
            if (bytes == std::strlen(expected) && std::memcmp(name, expected, bytes) == 0)
                return index;
        }
        return std::nullopt;
    }

    bool makeRoom(const ReceiveTopic &topic, std::vector<PendingPacket> &queue)
    {
        if (queue.size() < topic.capacity)
            return true;
        switch (topic.storage) {
        case Storage::Latest:
        case Storage::LatestValid:
            queue.clear();
            return true;
        case Storage::RecentBlocks:
            queue.erase(queue.begin());
            diagnostic = QStringLiteral("自定义下行积压，已丢弃最早的待处理样本。");
            return true;
        case Storage::Ordered:
        case Storage::OrderedValid:
            failure = QStringLiteral("%1报文积压超过接收上限，已丢弃本次连接的数据。")
                .arg(QString::fromUtf8(topic.queueLabel));
            return false;
        }
        Q_UNREACHABLE();
    }

    void enqueue(std::size_t index, const MQTTAsync_message &message)
    {
        const auto &topic = topics[index];
        auto &queue = mailbox[index];
        PendingPacket packet{index, {}, ++arrival, Clock::now()};
        const auto *data = static_cast<const char *>(message.payload);
        if (topic.decodeBeforeQueue()) {
            const auto name = QString::fromLatin1(topic.name);
            auto decoded = protocol::decode(name, QByteArray::fromRawData(data, message.payloadlen));
            if (!decoded.message) {
                diagnostic = QStringLiteral("已丢弃 %1 坏包：%2").arg(name, decoded.error);
                return;
            }
            packet.payload = std::move(*decoded.message);
        }
        if (!makeRoom(topic, queue))
            return;
        if (!topic.decodeBeforeQueue())
            packet.payload = QByteArray(data, message.payloadlen);
        queue.push_back(std::move(packet));
        if (topic.affectsControl)
            ++pendingControlState;
    }

    void receive(const char *name, int nameLength, const MQTTAsync_message &message)
    {
        if (!accepting || !failure.isEmpty())
            return;
        const auto index = findTopic(name, nameLength);
        if (!index) {
            diagnostic = QStringLiteral("已丢弃未经订阅的 Topic。");
            return;
        }
        if (message.retained) {
            diagnostic = QStringLiteral("已忽略 %1 的保留报文，等待本次连接后的实时数据。")
                .arg(QString::fromLatin1(topics[*index].name));
            return;
        }
        if (message.qos < 0 || message.qos > MaxQos
            || message.payloadlen < 0 || message.payloadlen > MaxPayloadBytes) {
            diagnostic = QStringLiteral("已丢弃 %1：QoS 或负载长度超出接收边界。")
                .arg(QString::fromLatin1(topics[*index].name));
            return;
        }
        enqueue(*index, message);
    }

    static int messageArrived(void *data, char *name, int nameLength, MQTTAsync_message *message)
    {
        auto &self = *static_cast<Context *>(data);
        {
            std::lock_guard lock(self.mutex);
            self.receive(name, nameLength, *message);
        }
        // 拒绝的包也要消费并释放，否则 Paho 会反复交付。
        MQTTAsync_freeMessage(&message);
        MQTTAsync_free(name);
        return 1;
    }
};

MqttDataSource::MqttDataSource(QString host, int port, int robotId, int connectTimeoutMs,
                             domain::OperatorSeat seat, QObject *parent)
    : IDataSource(parent), host_(std::move(host)), port_(port), robotId_(robotId), seat_(seat),
      timeoutMs_(connectTimeoutMs), poll_(this), retryTimer_(this)
{
    poll_.setInterval(MailboxPollMs);
    connect(&poll_, &QTimer::timeout, this, &MqttDataSource::drain);
    retryTimer_.setSingleShot(true);
    retryTimer_.setTimerType(Qt::PreciseTimer);
    connect(&retryTimer_, &QTimer::timeout, this, &MqttDataSource::beginAttempt);
}

MqttDataSource::~MqttDataSource()
{
    releaseAttempt();
}

void MqttDataSource::setIdentityWhileStopped(int robotId, domain::OperatorSeat seat)
{
    Q_ASSERT(QThread::currentThread() == thread() && !active_);
    if (active_)
        return;
    robotId_ = robotId;
    seat_ = seat;
}

void MqttDataSource::start()
{
    Q_ASSERT(QThread::currentThread() == thread());
    if (active_)
        return;
    active_ = true;
    nextRetryMs_ = InitialRetryMs;
    beginAttempt();
}

void MqttDataSource::beginAttempt()
{
    if (!active_ || context_)
        return;
    const auto generation = generation_;
    context_ = std::make_unique<Context>(seat_, robotId_);
    context_->controlWrites = controlWrites_;
    phaseClock_.start();
    poll_.start();
    emit connectionChanged(domain::ConnectionState::Connecting,
        QStringLiteral("正在连接 MQTT %1:%2，clientID=%3……").arg(host_).arg(port_).arg(robotId_));
    if (!active_ || generation != generation_)
        return;
    QHostAddress address(host_);
    if (!address.isNull()) {
        connectAddress(address.toString());
        return;
    }

    // 先由 Qt 异步解析。取消连接时，Paho 销毁过程不必等待系统 DNS。
    lookupId_ = QHostInfo::lookupHost(host_, this, [this, generation](const QHostInfo &info) {
        if (!active_ || generation_ != generation)
            return;
        lookupId_ = -1;
        const auto addresses = info.addresses();
        if (info.error() != QHostInfo::NoError || addresses.isEmpty()) {
            fail(QStringLiteral("MQTT 地址解析失败：%1").arg(info.errorString()));
            return;
        }
        const auto ipv4 = std::find_if(addresses.cbegin(), addresses.cend(), [](const QHostAddress &candidate) {
            return candidate.protocol() == QAbstractSocket::IPv4Protocol;
        });
        connectAddress((ipv4 == addresses.cend() ? addresses.first() : *ipv4).toString());
    });
}

void MqttDataSource::connectAddress(const QString &address)
{
    const QString host = address.contains(':') ? QStringLiteral("[%1]").arg(address) : address;
    const QByteArray uri = QStringLiteral("tcp://%1:%2").arg(host).arg(port_).toUtf8();
    const QByteArray id = QByteArray::number(robotId_);
    int result = MQTTAsync_create(&client_, uri.constData(), id.constData(), MQTTCLIENT_PERSISTENCE_NONE, nullptr);
    if (result == MQTTASYNC_SUCCESS) {
        result = MQTTAsync_setCallbacks(client_, context_.get(), &Context::connectionLost,
                                        &Context::messageArrived, nullptr);
    }
    if (result != MQTTASYNC_SUCCESS) {
        fail(QStringLiteral("无法创建 MQTT 接收器：%1").arg(codeText(result)));
        return;
    }
    MQTTAsync_connectOptions options = MQTTAsync_connectOptions_initializer;
    options.MQTTVersion = MQTTVERSION_3_1_1;
    options.cleansession = 1;
    options.keepAliveInterval = KeepAliveSeconds;
    // Paho 按整秒计时，向上取整。Qt 仍按毫秒控制连接和订阅各阶段。
    options.connectTimeout = qMax(1, (timeoutMs_ + 999) / 1000);
    options.automaticReconnect = 0;
    options.onSuccess = &Context::connectedCallback;
    options.onFailure = &Context::connectFailed;
    options.context = context_.get();
    result = MQTTAsync_connect(client_, &options);
    if (result != MQTTASYNC_SUCCESS)
        fail(QStringLiteral("无法发起 MQTT 连接：%1").arg(codeText(result)));
}

void MqttDataSource::subscribe()
{
    const auto generation = generation_;
    subscribing_ = true;
    phaseClock_.restart();
    emit connectionChanged(domain::ConnectionState::Subscribing,
        QStringLiteral("MQTT 已连接，正在确认 %1 类消息的订阅……").arg(context_->topicIndices.size()));
    if (!active_ || generation != generation_)
        return;
    for (const auto i : context_->topicIndices) {
        MQTTAsync_responseOptions options = MQTTAsync_responseOptions_initializer;
        options.context = &context_->subscriptions[i];
        options.onSuccess = &Context::subscribed;
        options.onFailure = &Context::subscribeFailed;
        const int result = MQTTAsync_subscribe(client_, topics[i].name, MaxQos, &options);
        if (result != MQTTASYNC_SUCCESS) {
            fail(QStringLiteral("无法发起订阅 %1：%2")
                .arg(QString::fromLatin1(topics[i].name), codeText(result)));
            return;
        }
    }
}

void MqttDataSource::drain()
{
    if (!active_ || !context_)
        return;
    const QPointer<MqttDataSource> alive(this);
    const auto generation = generation_;
    auto batch = context_->takeBatch();
    if (!batch.failure.isEmpty()) {
        fail(batch.failure);
        return;
    }
    if (!batch.diagnostic.isEmpty())
        emit diagnosticReceived(batch.diagnostic);
    if (!alive || !active_ || generation != generation_)
        return;
    if (batch.connected && !subscribing_) {
        subscribe();
        return;
    }
    if (!ready_ && batch.allAccepted) {
        ready_ = true;
        nextRetryMs_ = InitialRetryMs;
        emit connectionChanged(domain::ConnectionState::Connected,
            QStringLiteral("%1 类消息订阅就绪（QoS≤1）；收到报文后显示数据。").arg(context_->topicIndices.size()));
        if (!alive || !active_ || generation != generation_)
            return;
    }
    if (ready_) {
        deliverBatch(batch);
    } else if (phaseClock_.elapsed() >= timeoutMs_) {
        fail(subscribing_ ? QStringLiteral("MQTT 订阅确认超时，请检查 Broker 权限。")
                          : QStringLiteral("MQTT 连接超时，请检查地址、端口及 Broker。"));
    }
}

void MqttDataSource::deliverBatch(ReceivedBatch &batch)
{
    const QPointer<MqttDataSource> alive(this);
    const auto generation = generation_;
    for (const auto &packet : batch.inArrivalOrder()) {
        const auto &topic = topics[packet.topicIndex];
        if (const auto *message = std::get_if<domain::BasicMessage>(&packet.payload)) {
            emit basicMessageReceived(*message, packet.ageMs());
        } else {
            const auto name = QString::fromLatin1(topic.name);
            const auto decoded = protocol::decode(name, std::get<QByteArray>(packet.payload));
            if (decoded.message)
                emit basicMessageReceived(*decoded.message, packet.ageMs());
            else
                emit diagnosticReceived(QStringLiteral("已丢弃 %1 坏包：%2").arg(name, decoded.error));
        }

        // 同步槽可能停止或切换会话。身份和比赛状态处理结束前不能解除发送阻挡。
        if (!alive || !active_ || generation != generation_)
            return;
        if (topic.affectsControl) {
            std::lock_guard lock(context_->mutex);
            --context_->pendingControlState;
        }
    }
}

QString MqttDataSource::submitLocalHeavyControl(int sessionRobotId, const QByteArray &data)
{
    Q_ASSERT(QThread::currentThread() == thread());
    if (!controlWrites_ || host_ != QStringLiteral("127.0.0.1") || port_ < 1 || port_ > 65535
        || !domain::isHeavySeat(seat_, robotId_) || sessionRobotId != robotId_) {
        return QStringLiteral("仅允许本机隔离联测的匹配重装席位。");
    }
    if (!active_ || !ready_ || !client_ || !context_) {
        return QStringLiteral("当前 MQTT 连接尚未就绪。");
    }

    const auto packet = protocol::encodeCustomControl(data);
    if (!packet.error.isEmpty()) {
        return packet.error;
    }
    const auto reason = context_->reserveControl();
    if (!reason.isEmpty()) {
        return reason;
    }

    // Paho 提交时复制字节。调用库前必须释放回调锁，不保留离线样本，也不重试旧控制。
    MQTTAsync_responseOptions options = MQTTAsync_responseOptions_initializer;
    options.context = context_.get();
    options.onSuccess = &Context::controlSent;
    options.onFailure = &Context::controlFailed;
    const auto topic = packet.topic.toUtf8();
    constexpr int qos = 0;
    constexpr int retain = 0;
    const int result = MQTTAsync_send(client_, topic.constData(), static_cast<int>(packet.payload.size()),
                                      packet.payload.constData(), qos, retain, &options);
    if (result != MQTTASYNC_SUCCESS) {
        context_->releaseControl();
        return QStringLiteral("无法提交自定义控制数据：%1").arg(codeText(result));
    }
    return {};
}

void MqttDataSource::releaseAttempt()
{
    ready_ = false;
    subscribing_ = false;
    ++generation_;
    poll_.stop();
    if (lookupId_ >= 0) {
        QHostInfo::abortHostLookup(lookupId_);
        lookupId_ = -1;
    }
    if (context_) {
        std::lock_guard lock(context_->mutex);
        context_->accepting = false;
        context_->mailbox = {};
    }
    // Paho 销毁会等待回调结束。先解锁，等库完成回收后再释放本轮上下文。
    if (client_)
        MQTTAsync_destroy(&client_);
    context_.reset();
    phaseClock_.invalidate();
}

void MqttDataSource::fail(const QString &detail)
{
    releaseAttempt();
    const int delayMs = nextRetryMs_;
    nextRetryMs_ = qMin(MaxRetryMs, delayMs * 2);
    // 先启动重试计时器，状态通知中同步停止时才能一并取消。
    retryTimer_.start(delayMs);
    emit connectionChanged(domain::ConnectionState::RetryWaiting,
        QStringLiteral("%1 %2 毫秒后自动重连，可点击“停止”取消。").arg(detail).arg(delayMs));
}

void MqttDataSource::stop()
{
    Q_ASSERT(QThread::currentThread() == thread());
    if (!active_)
        return;
    active_ = false;
    retryTimer_.stop();
    releaseAttempt();
    emit connectionChanged(domain::ConnectionState::Disconnected, QStringLiteral("MQTT 已停止，连接与接收数据已清理。"));
}

} // namespace rm27::transport
