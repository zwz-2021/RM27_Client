#include "MqttDataSource.h"

#include "application/HeavyControlScheduler.h"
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
struct ReceiveTopic {
    const char *name;
    std::size_t orderedCapacity = 0; // zero keeps only the latest packet
    const char *queueLabel = nullptr;
    bool (*fieldAccess)(domain::OperatorSeat, int) = nullptr;
};
constexpr auto dynamicTopic = "RobotDynamicStatus";
constexpr auto logisticsTopic = "GlobalLogisticsStatus";
// Preserve ordered game and static packets so an intervening round, identity
// or life transition cannot disappear. Keep events and the following reports ordered:
// an invalid report immediately after a valid one must leave that value usable.
constexpr std::array<ReceiveTopic, 20> topics{{
    {"GameStatus", 32, "比赛状态"}, {"GlobalUnitStatus"}, {logisticsTopic},
    {"RobotStaticStatus", 8, "静态身份"}, {dynamicTopic}, {"RobotModuleStatus"},
    {"RobotInjuryStat", 8, "受伤统计"}, {"RobotRespawnStatus", 8, "复活状态"},
    {"GlobalSpecialMechanism", 8, "全局特殊机制"}, {"Event", 32, "比赛事件"},
    {"RuneStatusSync", 8, "能量机关", domain::receivesRuneStatus},
    {"RobotPerformanceSelectionSync", 8, "性能选择", domain::receivesPerformanceSelection},
    {"Buff", 32, "增益", domain::isHeavySeat},
    {"PenaltyInfo", 32, "判罚", domain::isOperatorSeat},
    {"CustomByteBlock", 16, "自定义下行", domain::isOperatorSeat},
    {"TechCoreMotionStateSync", 8, "科技核心运动状态", domain::receivesTechCoreMotionState},
    {"RobotPosition", 8, "位置", domain::receivesPosition},
    {"SentryStatusSync", 8, "哨兵姿态", domain::receivesSentryStatus},
    {"SentryCtrlResult", 32, "哨兵干预结果", domain::receivesSentryCtrlResult},
    {"DartSelectTargetStatusSync", 8, "飞镖状态", domain::receivesDartStatus},
}};
constexpr int maximumPayload = 1024 * 1024;
// Local retry policy, measured from the end of each failed attempt.
constexpr int initialRetryMs = 500;
constexpr int maximumRetryMs = 4000;

QString codeText(int code)
{
    const char *text = MQTTAsync_strerror(code);
    return QStringLiteral("%1 (%2)").arg(code).arg(QString::fromUtf8(text ? text : "unknown"));
}
}

struct MqttDataSource::Context {
    struct Subscription { Context *owner; std::size_t index; };
    struct Pending {
        std::variant<QByteArray, domain::BasicMessage> payload;
        quint64 arrival;
        std::chrono::steady_clock::time_point receivedAt;
    };
    std::mutex mutex;
    bool accepting = true;
    bool connected = false;
    std::vector<std::size_t> topicIndices;
    std::array<bool, topics.size()> accepted{};
    using Mailbox = std::array<std::vector<Pending>, topics.size()>;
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
            if (const auto allowed = topics[i].fieldAccess; allowed && !allowed(seat, robotId)) continue;
            topicIndices.push_back(i);
            subscriptions[i] = {this, i};
        }
    }

    static bool affectsControl(std::size_t index)
    {
        const auto *name = topics[index].name;
        return std::strcmp(name, "GameStatus") == 0 || std::strcmp(name, "RobotStaticStatus") == 0;
    }

    static void controlSent(void *data, MQTTAsync_successData *)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        // QoS 0 success means Paho completed its local write, not a broker ACK.
        self.controlWrites->record(std::chrono::steady_clock::now());
        self.controlInFlight = false;
    }

    static void controlFailed(void *data, MQTTAsync_failureData *response)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        self.controlInFlight = false;
        if (self.accepting)
            self.diagnostic = QStringLiteral("自定义控制数据发送失败：%1")
                .arg(codeText(response ? response->code : MQTTASYNC_FAILURE));
    }

    static void connectedCallback(void *data, MQTTAsync_successData *)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        if (self.accepting) self.connected = true;
    }
    static void connectFailed(void *data, MQTTAsync_failureData *response)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        if (self.accepting && self.failure.isEmpty()) self.failure = QStringLiteral("MQTT 连接失败：%1")
            .arg(codeText(response ? response->code : MQTTASYNC_FAILURE));
    }
    static void connectionLost(void *data, char *)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        if (self.accepting && self.failure.isEmpty()) self.failure = QStringLiteral("MQTT 连接已断开。");
    }
    static void subscribed(void *data, MQTTAsync_successData *response)
    {
        auto &subscription = *static_cast<Subscription *>(data);
        auto &self = *subscription.owner;
        std::lock_guard lock(self.mutex);
        if (!self.accepting || !self.failure.isEmpty()) return;
        const int qos = response ? response->alt.qos : 128;
        if (qos >= 0 && qos <= 1) {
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
        if (!self.accepting || !self.failure.isEmpty()) return;
        const QString topic = QString::fromLatin1(topics[subscription.index].name);
        const int code = response ? response->code : MQTTASYNC_FAILURE;
        // Paho 1.3.15 reports a refused MQTT 3.1.1 SUBACK via onFailure.
        if (code == MQTT_BAD_SUBSCRIBE) {
            self.failure = QStringLiteral("Broker 拒绝订阅 %1（SUBACK 0x80）。").arg(topic);
        } else {
            self.failure = QStringLiteral("订阅失败：%1，%2").arg(topic, codeText(code));
        }
    }
    // Called under the per-attempt mutex after the common MQTT checks.
    void enqueue(std::size_t index, const MQTTAsync_message &message)
    {
        const auto &topic = topics[index];
        auto &queue = mailbox[index];
        Pending pending{{}, ++arrival, std::chrono::steady_clock::now()};
        const auto *data = static_cast<const char *>(message.payload);
        const bool keepLatestValid = std::strcmp(topic.name, dynamicTopic) == 0
            || std::strcmp(topic.name, logisticsTopic) == 0;
        const bool decodeBeforeQueue = topic.fieldAccess || keepLatestValid;
        if (decodeBeforeQueue) {
            // Store only validated fields, not unknown data in the original envelope.
            // A corrupt frame cannot displace a valid pending sample.
            const auto name = QString::fromLatin1(topic.name);
            auto decoded = protocol::decode(name, QByteArray::fromRawData(data, message.payloadlen));
            if (!decoded.message) {
                diagnostic = QStringLiteral("已丢弃 %1 坏包：%2").arg(name, decoded.error);
                return;
            }
            pending.payload = std::move(*decoded.message);
            // Single-slot topics replace the pending sample only after successful decoding.
            if (keepLatestValid) queue.clear();
        }
        if (topic.orderedCapacity && queue.size() >= topic.orderedCapacity) {
            if (std::strcmp(topic.name, "CustomByteBlock") == 0) {
                // A slow optional consumer must never tear down the match subscriptions.
                queue.erase(queue.begin());
                diagnostic = QStringLiteral("自定义下行积压，已丢弃最早的待处理样本。");
            } else {
                failure = QStringLiteral("%1报文积压超过接收上限，已丢弃本次连接的数据。")
                    .arg(QString::fromUtf8(topic.queueLabel));
                return;
            }
        }
        if (!decodeBeforeQueue) {
            if (!topic.orderedCapacity) queue.clear();
            pending.payload = QByteArray(data, message.payloadlen);
        }
        queue.push_back(std::move(pending));
        if (affectsControl(index)) ++pendingControlState;
    }

    static int messageArrived(void *data, char *name, int nameLength, MQTTAsync_message *message)
    {
        auto &self = *static_cast<Context *>(data);
        {
            std::lock_guard lock(self.mutex);
            if (self.accepting && self.failure.isEmpty()) {
                // Respect an explicit topic length (embedded NULs must not match).
                const int length = nameLength > 0 ? nameLength : static_cast<int>(std::strlen(name));
                std::optional<std::size_t> index;
                for (const auto i : self.topicIndices) {
                    if (length == static_cast<int>(std::strlen(topics[i].name))
                        && std::memcmp(name, topics[i].name, length) == 0) index = i;
                }
                if (!index) {
                    self.diagnostic = QStringLiteral("已丢弃未经订阅的 Topic。");
                } else if (message->retained) {
                    self.diagnostic = QStringLiteral("已忽略 %1 的保留报文，等待本次连接后的实时数据。")
                        .arg(QString::fromLatin1(topics[*index].name));
                } else if (message->qos < 0 || message->qos > 1
                           || message->payloadlen < 0 || message->payloadlen > maximumPayload) {
                    self.diagnostic = QStringLiteral("已丢弃 %1：QoS 或负载长度超出接收边界。")
                        .arg(QString::fromLatin1(topics[*index].name));
                } else {
                    self.enqueue(*index, *message);
                }
            }
        }
        // Returning success consumes even rejected packets, avoiding retry loops.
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
    poll_.setInterval(20);
    connect(&poll_, &QTimer::timeout, this, &MqttDataSource::drain);
    retryTimer_.setSingleShot(true);
    retryTimer_.setTimerType(Qt::PreciseTimer);
    connect(&retryTimer_, &QTimer::timeout, this, &MqttDataSource::beginAttempt);
}

MqttDataSource::~MqttDataSource() { releaseAttempt(); }

void MqttDataSource::setIdentityWhileStopped(int robotId, domain::OperatorSeat seat)
{
    Q_ASSERT(QThread::currentThread() == thread() && !active_);
    if (active_) return;
    robotId_ = robotId;
    seat_ = seat;
}

void MqttDataSource::start()
{
    Q_ASSERT(QThread::currentThread() == thread());
    if (active_) return;
    active_ = true;
    nextRetryMs_ = initialRetryMs;
    beginAttempt();
}

void MqttDataSource::beginAttempt()
{
    if (!active_ || context_) return;
    const auto generation = generation_;
    context_ = std::make_unique<Context>(seat_, robotId_);
    context_->controlWrites = controlWrites_;
    phaseClock_.start();
    poll_.start();
    emit connectionChanged(domain::ConnectionState::Connecting,
        QStringLiteral("正在连接 MQTT %1:%2，clientID=%3……").arg(host_).arg(port_).arg(robotId_));
    if (!active_ || generation != generation_) return;
    QHostAddress address(host_);
    if (!address.isNull()) {
        connectAddress(address.toString());
    } else {
        // Paho's DNS lookup may block its own global lock. Resolve asynchronously
        // first so cancelling this phase never waits for OS DNS in destroy().
        lookupId_ = QHostInfo::lookupHost(host_, this, [this, generation](const QHostInfo &info) {
            if (!active_ || generation_ != generation) return;
            lookupId_ = -1;
            if (info.error() != QHostInfo::NoError || info.addresses().isEmpty()) {
                fail(QStringLiteral("MQTT 地址解析失败：%1").arg(info.errorString()));
                return;
            }
            QHostAddress address = info.addresses().first();
            for (const auto &candidate : info.addresses()) {
                if (candidate.protocol() == QAbstractSocket::IPv4Protocol) { address = candidate; break; }
            }
            connectAddress(address.toString());
        });
    }
}

void MqttDataSource::connectAddress(const QString &address)
{
    const QString host = address.contains(':') ? QStringLiteral("[%1]").arg(address) : address;
    const QByteArray uri = QStringLiteral("tcp://%1:%2").arg(host).arg(port_).toUtf8();
    const QByteArray id = QByteArray::number(robotId_);
    int result = MQTTAsync_create(&client_, uri.constData(), id.constData(), MQTTCLIENT_PERSISTENCE_NONE, nullptr);
    if (result == MQTTASYNC_SUCCESS) result = MQTTAsync_setCallbacks(client_, context_.get(),
        &Context::connectionLost, &Context::messageArrived, nullptr);
    if (result != MQTTASYNC_SUCCESS) {
        fail(QStringLiteral("无法创建 MQTT 接收器：%1").arg(codeText(result)));
        return;
    }
    MQTTAsync_connectOptions options = MQTTAsync_connectOptions_initializer;
    options.MQTTVersion = MQTTVERSION_3_1_1;
    options.cleansession = 1;
    options.keepAliveInterval = 10;
    options.connectTimeout = qMax(1, (timeoutMs_ + 999) / 1000);
    options.automaticReconnect = 0;
    options.onSuccess = &Context::connectedCallback;
    options.onFailure = &Context::connectFailed;
    options.context = context_.get();
    result = MQTTAsync_connect(client_, &options);
    if (result != MQTTASYNC_SUCCESS) fail(QStringLiteral("无法发起 MQTT 连接：%1").arg(codeText(result)));
}

void MqttDataSource::subscribe()
{
    const auto generation = generation_;
    subscribing_ = true;
    phaseClock_.restart();
    emit connectionChanged(domain::ConnectionState::Subscribing,
        QStringLiteral("MQTT 已连接，正在确认 %1 类消息的订阅……").arg(context_->topicIndices.size()));
    if (!active_ || generation != generation_) return;
    for (const auto i : context_->topicIndices) {
        MQTTAsync_responseOptions options = MQTTAsync_responseOptions_initializer;
        options.context = &context_->subscriptions[i];
        options.onSuccess = &Context::subscribed;
        options.onFailure = &Context::subscribeFailed;
        const int result = MQTTAsync_subscribe(client_, topics[i].name, 1, &options);
        if (result != MQTTASYNC_SUCCESS) {
            fail(QStringLiteral("无法发起订阅 %1：%2")
                .arg(QString::fromLatin1(topics[i].name), codeText(result)));
            return;
        }
    }
}

void MqttDataSource::drain()
{
    if (!active_ || !context_) return;
    const QPointer<MqttDataSource> alive(this);
    const auto generation = generation_;
    QString failure, diagnostic;
    bool connected = false, allAccepted = true;
    Context::Mailbox mailbox;
    {
        std::lock_guard lock(context_->mutex);
        failure.swap(context_->failure);
        diagnostic.swap(context_->diagnostic);
        connected = context_->connected;
        for (const auto i : context_->topicIndices) allAccepted = allAccepted && context_->accepted[i];
        // Leave early arrivals in the bounded slots until every SUBACK succeeds.
        if (allAccepted) mailbox.swap(context_->mailbox);
    }
    if (!failure.isEmpty()) { fail(failure); return; }
    if (!diagnostic.isEmpty()) emit diagnosticReceived(diagnostic);
    if (!alive || !active_ || generation != generation_) return;
    if (connected && !subscribing_) { subscribe(); return; }
    if (!ready_ && allAccepted) {
        ready_ = true;
        nextRetryMs_ = initialRetryMs;
        emit connectionChanged(domain::ConnectionState::Connected,
            QStringLiteral("%1 类消息订阅就绪（QoS≤1）；收到报文后显示数据。").arg(context_->topicIndices.size()));
        if (!alive || !active_ || generation != generation_) return;
    }
    if (!ready_ && phaseClock_.elapsed() >= timeoutMs_) {
        fail(subscribing_ ? QStringLiteral("MQTT 订阅确认超时，请检查 Broker 权限。")
                          : QStringLiteral("MQTT 连接超时，请检查地址、端口及 Broker。"));
        return;
    }
    if (!ready_) return;
    // Replay lifecycle signals and latest-value samples in arrival order.
    std::vector<std::pair<std::size_t, Context::Pending>> packets;
    for (std::size_t i = 0; i < mailbox.size(); ++i) {
        for (auto &pending : mailbox[i]) packets.emplace_back(i, std::move(pending));
    }
    std::sort(packets.begin(), packets.end(), [](const auto &left, const auto &right) {
        return left.second.arrival < right.second.arrival;
    });
    for (const auto &[i, pending] : packets) {
        if (!alive || !active_ || generation != generation_) return;
        const auto age = [&pending] {
            return std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::steady_clock::now() - pending.receivedAt).count();
        };
        if (const auto *message = std::get_if<domain::BasicMessage>(&pending.payload)) {
            emit basicMessageReceived(*message, age());
        } else {
            const auto decoded = protocol::decode(QString::fromLatin1(topics[i].name),
                                                  std::get<QByteArray>(pending.payload));
            if (decoded.message) emit basicMessageReceived(*decoded.message, age());
            else emit diagnosticReceived(QStringLiteral("已丢弃 %1 坏包：%2")
                .arg(QString::fromLatin1(topics[i].name), decoded.error));
        }
        // Count through synchronous observers, including packets already moved
        // out of the mailbox. A callback may stop and replace this connection.
        if (Context::affectsControl(i)) {
            if (!alive || !active_ || generation != generation_) return;
            std::lock_guard lock(context_->mutex);
            --context_->pendingControlState;
        }
    }
}

QString MqttDataSource::submitLocalHeavyControl(int sessionRobotId, const QByteArray &data)
{
    Q_ASSERT(QThread::currentThread() == thread());
    const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(robotId_));
    if (!controlWrites_ || host_ != QStringLiteral("127.0.0.1") || port_ < 1 || port_ > 65535
        || seat_ != domain::OperatorSeat::Heavy || sessionRobotId != robotId_
        || !identity || identity->role != domain::RobotRole::Heavy)
        return QStringLiteral("仅允许本机隔离联测的匹配重装席位。");
    if (!active_ || !ready_ || !client_ || !context_)
        return QStringLiteral("当前 MQTT 连接尚未就绪。");

    const auto packet = protocol::encodeCustomControl(data);
    if (!packet.error.isEmpty()) return packet.error;
    {
        std::lock_guard lock(context_->mutex);
        if (!context_->accepting || !context_->connected || !context_->failure.isEmpty())
            return QStringLiteral("当前 MQTT 连接已失效。");
        if (context_->pendingControlState)
            return QStringLiteral("请等待本次身份或比赛状态处理完成。");
        if (context_->controlInFlight)
            return QStringLiteral("上一份自定义控制数据仍在传输中。");
        // A pending write can finish between the scheduler check and this lock.
        if (!context_->controlWrites->ready(std::chrono::steady_clock::now()))
            return QStringLiteral("距离上次写出不足 1/75 秒，已丢弃本次样本。");
        context_->controlInFlight = true;
    }

    // Paho copies the bytes on submission. No offline queue or retained value.
    // Never hold the callback mutex while entering the Paho API.
    MQTTAsync_responseOptions options = MQTTAsync_responseOptions_initializer;
    options.context = context_.get();
    options.onSuccess = &Context::controlSent;
    options.onFailure = &Context::controlFailed;
    const auto topic = packet.topic.toUtf8();
    const int result = MQTTAsync_send(client_, topic.constData(), static_cast<int>(packet.payload.size()),
                                      packet.payload.constData(), 0, 0, &options);
    if (result == MQTTASYNC_SUCCESS) return {};
    std::lock_guard lock(context_->mutex);
    context_->controlInFlight = false;
    return QStringLiteral("无法提交自定义控制数据：%1").arg(codeText(result));
}

void MqttDataSource::releaseAttempt()
{
    ready_ = false;
    subscribing_ = false;
    ++generation_;
    poll_.stop();
    if (lookupId_ >= 0) { QHostInfo::abortHostLookup(lookupId_); lookupId_ = -1; }
    if (context_) {
        std::lock_guard lock(context_->mutex);
        context_->accepting = false;
        context_->mailbox = {};
    }
    // No application mutex is held while joining Paho callbacks. destroy closes
    // the clean session, cancels outstanding operations and releases its socket.
    // Context remains alive until the library has finished all callbacks.
    if (client_) MQTTAsync_destroy(&client_);
    context_.reset();
    phaseClock_.invalidate();
}

void MqttDataSource::fail(const QString &detail)
{
    releaseAttempt();
    const int delay = nextRetryMs_;
    nextRetryMs_ = qMin(maximumRetryMs, delay * 2);
    // Arm first so a synchronous stop from a state observer can cancel it.
    retryTimer_.start(delay);
    emit connectionChanged(domain::ConnectionState::RetryWaiting,
        QStringLiteral("%1 %2 毫秒后自动重连，可点击“停止”取消。").arg(detail).arg(delay));
}

void MqttDataSource::stop()
{
    Q_ASSERT(QThread::currentThread() == thread());
    if (!active_) return;
    active_ = false;
    retryTimer_.stop();
    releaseAttempt();
    emit connectionChanged(domain::ConnectionState::Disconnected, QStringLiteral("MQTT 已停止，连接与接收数据已清理。"));
}

} // namespace rm27::transport
