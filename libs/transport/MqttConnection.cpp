#include "MqttConnection.h"

#include "application/HeavyControlWriteClock.h"
#include "protocol/BasicCodec.h"

#include <MQTTAsync.h>

#include <algorithm>
#include <cstring>
#include <mutex>
#include <optional>
#include <utility>

namespace rm27::transport {
namespace {

using Clock = std::chrono::steady_clock;
constexpr int maxPayloadBytes = 1024 * 1024;
constexpr int maxQos = 1; // P-009 表 2-1
constexpr int keepAliveSeconds = 10;

QString codeText(int code)
{
    const char *text = MQTTAsync_strerror(code);
    return QStringLiteral("%1 (%2)").arg(code).arg(QString::fromUtf8(text ? text : "unknown"));
}

} // namespace

using mqtt::ReceiveTopic;
using mqtt::Storage;
using mqtt::topics;

qint64 MqttPacket::ageMs() const
{
    return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - receivedAt).count();
}

std::vector<MqttPacket> MqttBatch::inArrivalOrder()
{
    std::vector<MqttPacket> packets;
    for (auto &queue : mailbox) {
        for (auto &packet : queue) {
            packets.push_back(std::move(packet));
        }
        queue.clear();
    }
    std::sort(packets.begin(), packets.end(), [](const auto &left, const auto &right) {
        return left.arrival < right.arrival;
    });
    return packets;
}

// 一个 Context 只服务一次连接。订阅上下文存放在固定数组中，Paho 持有的地址始终有效。
struct MqttConnection::Context {
    struct Subscription {
        Context *owner;
        std::size_t index;
    };

    std::mutex mutex;
    bool accepting = true;
    bool connected = false;
    std::vector<std::size_t> topicIndices;
    using Reply = application::SubscriptionReply;
    std::array<Reply, topics.size()> replies{};
    bool repliesChanged = false;
    MqttBatch::Mailbox mailbox;
    quint64 arrival = 0;
    std::size_t pendingControlState = 0;
    std::size_t pendingCommandState = 0;
    quint64 commandInFlight = 0;
    std::optional<CommandReceipt> receipt;
    bool controlInFlight = false;
    std::shared_ptr<application::HeavyControlWriteClock> controlWrites;
    std::array<Subscription, topics.size()> subscriptions{};
    QString failure;
    QString diagnostic;

    Context(domain::OperatorSeat seat, int robotId)
    {
        for (std::size_t i = 0; i < topics.size(); ++i) {
            const auto allowed = topics[i].fieldAccess;
            if (allowed && !allowed(seat, robotId)) {
                continue;
            }
            topicIndices.push_back(i);
            subscriptions[i] = {this, i};
        }
    }

    MqttBatch takeBatch()
    {
        std::lock_guard lock(mutex);
        MqttBatch batch;
        batch.failure.swap(failure);
        batch.diagnostic.swap(diagnostic);
        batch.connected = connected;
        batch.subscriptionsSettled = std::all_of(topicIndices.begin(), topicIndices.end(),
            [this](std::size_t index) {
                const auto state = replies[index].state;
                return state == Reply::State::Granted || state == Reply::State::Denied;
            });
        // 与失败、就绪在同一把锁内取样。正常收流时不反复复制订阅表。
        if (repliesChanged) {
            for (const auto index : topicIndices) {
                batch.subscriptions.insert(QString::fromLatin1(topics[index].name), replies[index]);
            }
            repliesChanged = false;
        }
        // 先到的数据仍须等本轮订阅结果齐全，避免打乱静态身份和业务报文的顺序。
        if (batch.subscriptionsSettled) {
            batch.mailbox.swap(mailbox);
            batch.receipt.swap(receipt);
            if (batch.receipt) {
                commandInFlight = 0;
            }
        }
        return batch;
    }

    // 以下条件在持有回调锁时检查。状态正在交付给 Qt 时不接受依据旧读数作出的操作。
    QString connectionError() const
    {
        if (!accepting || !connected || !failure.isEmpty()) {
            return QStringLiteral("当前 MQTT 连接已失效。");
        }
        if (pendingControlState != 0) {
            return QStringLiteral("请等待本次身份或比赛状态处理完成。");
        }
        return {};
    }

    QString reserveControl()
    {
        std::lock_guard lock(mutex);
        if (const auto error = connectionError(); !error.isEmpty()) {
            return error;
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

    QString reserveCommand(quint64 requestId)
    {
        std::lock_guard lock(mutex);
        if (const auto error = connectionError(); !error.isEmpty()) {
            return error;
        }
        if (pendingCommandState) {
            return QStringLiteral("正在接收新的操作状态，请核对后再提交。");
        }
        if (commandInFlight || !requestId) {
            return QStringLiteral("上一条操作仍在等待 MQTT 回执。");
        }
        commandInFlight = requestId;
        return {};
    }

    void finishCommand(const QString &error)
    {
        std::lock_guard lock(mutex);
        if (accepting && commandInFlight) {
            receipt = CommandReceipt{commandInFlight, error};
        }
    }

    static void commandSent(void *data, MQTTAsync_successData *)
    {
        static_cast<Context *>(data)->finishCommand({});
    }

    static void commandFailed(void *data, MQTTAsync_failureData *response)
    {
        const int code = response ? response->code : MQTTASYNC_FAILURE;
        static_cast<Context *>(data)->finishCommand(
            QStringLiteral("MQTT 传输失败：%1").arg(codeText(code)));
    }

    static void connectedCallback(void *data, MQTTAsync_successData *)
    {
        auto &self = *static_cast<Context *>(data);
        std::lock_guard lock(self.mutex);
        if (self.accepting) {
            self.connected = true;
        }
    }

    void failOnce(const QString &detail)
    {
        std::lock_guard lock(mutex);
        if (accepting && failure.isEmpty()) {
            failure = detail;
        }
    }

    static void connectFailed(void *data, MQTTAsync_failureData *response)
    {
        auto &self = *static_cast<Context *>(data);
        const int code = response ? response->code : MQTTASYNC_FAILURE;
        self.failOnce(QStringLiteral("MQTT 连接失败：%1").arg(codeText(code)));
    }

    static void connectionLost(void *data, char *)
    {
        auto &self = *static_cast<Context *>(data);
        self.failOnce(QStringLiteral("MQTT 连接已断开。"));
    }

    // 回执可能晚于首包。丢弃暂存数据时，一并撤销它们对发送的阻挡。
    void discardQueued(const ReceiveTopic &topic, std::vector<MqttPacket> &queue)
    {
        if (topic.affectsControl) {
            pendingControlState -= queue.size();
        }
        if (topic.affectsCommand) {
            pendingCommandState -= queue.size();
        }
        queue.clear();
    }

    void recordSubscription(std::size_t index, Reply reply, const QString &error = {})
    {
        std::lock_guard lock(mutex);
        if (!accepting || !failure.isEmpty()) {
            return;
        }
        replies[index] = reply;
        repliesChanged = true;
        if (reply.state == Reply::State::Denied) {
            discardQueued(topics[index], mailbox[index]);
        } else if (reply.state == Reply::State::Failed) {
            failure = error;
        }
    }

    static void subscribed(void *data, MQTTAsync_successData *response)
    {
        const auto &subscription = *static_cast<Subscription *>(data);
        const int qos = response ? response->alt.qos : -1;
        if (qos >= 0 && qos <= maxQos) {
            subscription.owner->recordSubscription(subscription.index, {Reply::State::Granted, qos});
            return;
        }
        if (qos == MQTT_BAD_SUBSCRIBE) {
            subscription.owner->recordSubscription(subscription.index, {Reply::State::Denied});
            return;
        }
        const auto topic = QString::fromLatin1(topics[subscription.index].name);
        subscription.owner->recordSubscription(subscription.index, {Reply::State::Failed},
            QStringLiteral("订阅回执无效或 QoS 超过 1：%1（返回 %2）").arg(topic).arg(qos));
    }

    static void subscribeFailed(void *data, MQTTAsync_failureData *response)
    {
        const auto &subscription = *static_cast<Subscription *>(data);
        const int code = response ? response->code : MQTTASYNC_FAILURE;
        // Paho 1.3.15 把单个 Topic 的 SUBACK 0x80 放在失败回调，连接仍然可用。
        if (code == MQTT_BAD_SUBSCRIBE) {
            subscription.owner->recordSubscription(subscription.index, {Reply::State::Denied});
            return;
        }
        const auto topic = QString::fromLatin1(topics[subscription.index].name);
        subscription.owner->recordSubscription(subscription.index, {Reply::State::Failed},
            QStringLiteral("订阅失败：%1，%2").arg(topic, codeText(code)));
    }

    // 以下收包步骤在单次连接的锁内执行。Paho 释放原消息后，只能保留副本或解码结果。
    std::optional<std::size_t> findTopic(const char *name, int nameLength) const
    {
        // 显式长度可能包含中间的零字节，不能用截断后的前缀匹配。
        const auto bytes = nameLength > 0 ? std::size_t(nameLength) : std::strlen(name);
        for (const auto index : topicIndices) {
            const char *expected = topics[index].name;
            if (bytes == std::strlen(expected) && std::memcmp(name, expected, bytes) == 0) {
                return index;
            }
        }
        return std::nullopt;
    }

    bool makeRoom(const ReceiveTopic &topic, std::vector<MqttPacket> &queue)
    {
        if (queue.size() < topic.capacity) {
            return true;
        }
        switch (topic.storage) {
        case Storage::Latest:
        case Storage::LatestValid:
            discardQueued(topic, queue);
            return true;
        case Storage::RecentBlocks:
            queue.erase(queue.begin());
            diagnostic = QStringLiteral("CustomByteBlock 接收积压，已丢弃最早的待处理样本。");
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
        MqttPacket packet{index, {}, ++arrival, Clock::now()};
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
        if (!makeRoom(topic, queue)) {
            return;
        }
        if (!topic.decodeBeforeQueue()) {
            packet.payload = QByteArray(data, message.payloadlen);
        }
        queue.push_back(std::move(packet));
        if (topic.affectsControl) {
            ++pendingControlState;
        }
        if (topic.affectsCommand) {
            ++pendingCommandState;
        }
    }

    void receive(const char *name, int nameLength, const MQTTAsync_message &message)
    {
        if (!accepting || !failure.isEmpty()) {
            return;
        }
        const auto index = findTopic(name, nameLength);
        if (!index) {
            diagnostic = QStringLiteral("已丢弃未经订阅的 Topic。");
            return;
        }
        if (replies[*index].state == Reply::State::Denied) {
            return;
        }
        if (message.retained) {
            diagnostic = QStringLiteral("已忽略 %1 的保留报文，等待本次连接后的实时数据。")
                .arg(QString::fromLatin1(topics[*index].name));
            return;
        }
        if (message.qos < 0 || message.qos > maxQos
            || message.payloadlen < 0 || message.payloadlen > maxPayloadBytes) {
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

MqttConnection::MqttConnection(domain::OperatorSeat seat, int robotId,
                               std::shared_ptr<application::HeavyControlWriteClock> controlWrites)
    : context_(std::make_unique<Context>(seat, robotId)), robotId_(robotId)
{
    context_->controlWrites = std::move(controlWrites);
}

MqttConnection::~MqttConnection()
{
    {
        std::lock_guard lock(context_->mutex);
        context_->accepting = false;
        context_->mailbox = {};
    }
    // Paho 销毁时会等待回调，必须先释放锁。回调上下文在句柄之后销毁。
    if (client_) {
        MQTTAsync_destroy(&client_);
    }
}

QString MqttConnection::open(const QByteArray &uri, int timeoutMs)
{
    const QByteArray id = QByteArray::number(robotId_);
    int result = MQTTAsync_create(&client_, uri.constData(), id.constData(), MQTTCLIENT_PERSISTENCE_NONE, nullptr);
    if (result == MQTTASYNC_SUCCESS) {
        result = MQTTAsync_setCallbacks(client_, context_.get(), &Context::connectionLost,
                                        &Context::messageArrived, nullptr);
    }
    if (result != MQTTASYNC_SUCCESS) {
        return QStringLiteral("无法创建 MQTT 接收器：%1").arg(codeText(result));
    }

    MQTTAsync_connectOptions options = MQTTAsync_connectOptions_initializer;
    options.MQTTVersion = MQTTVERSION_3_1_1;
    options.cleansession = 1;
    options.keepAliveInterval = keepAliveSeconds;
    // Paho 按整秒计时，向上取整。Qt 仍按毫秒分别约束连接和订阅。
    const auto seconds = std::chrono::ceil<std::chrono::seconds>(std::chrono::milliseconds{timeoutMs});
    options.connectTimeout = qMax(1, static_cast<int>(seconds.count()));
    options.automaticReconnect = 0;
    options.onSuccess = &Context::connectedCallback;
    options.onFailure = &Context::connectFailed;
    options.context = context_.get();
    result = MQTTAsync_connect(client_, &options);
    if (result != MQTTASYNC_SUCCESS) {
        return QStringLiteral("无法发起 MQTT 连接：%1").arg(codeText(result));
    }
    return {};
}

std::size_t MqttConnection::topicCount() const
{
    return context_->topicIndices.size();
}

QString MqttConnection::subscribe()
{
    for (const auto index : context_->topicIndices) {
        MQTTAsync_responseOptions options = MQTTAsync_responseOptions_initializer;
        options.context = &context_->subscriptions[index];
        options.onSuccess = &Context::subscribed;
        options.onFailure = &Context::subscribeFailed;
        const auto *name = topics[index].name;
        const int result = MQTTAsync_subscribe(client_, name, maxQos, &options);
        if (result != MQTTASYNC_SUCCESS) {
            return QStringLiteral("无法发起订阅 %1：%2").arg(QString::fromLatin1(name), codeText(result));
        }
    }
    return {};
}

MqttBatch MqttConnection::takeBatch()
{
    return context_->takeBatch();
}

void MqttConnection::stateDelivered(std::size_t topicIndex)
{
    std::lock_guard lock(context_->mutex);
    if (topics[topicIndex].affectsControl) {
        --context_->pendingControlState;
    }
    if (topics[topicIndex].affectsCommand) {
        --context_->pendingCommandState;
    }
}

bool MqttConnection::transportConnected() const
{
    return client_ && MQTTAsync_isConnected(client_);
}

QString MqttConnection::submitControl(const QByteArray &topic, const QByteArray &payload)
{
    if (!client_ || !context_->controlWrites) {
        return QStringLiteral("当前 MQTT 连接尚未就绪。");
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
    constexpr int qos = 0;
    constexpr int retain = 0;
    const int result = MQTTAsync_send(client_, topic.constData(), static_cast<int>(payload.size()),
                                      payload.constData(), qos, retain, &options);
    if (result != MQTTASYNC_SUCCESS) {
        context_->releaseControl();
        return QStringLiteral("无法提交自定义控制数据：%1").arg(codeText(result));
    }
    return {};
}

QString MqttConnection::submitCommand(quint64 requestId, const QByteArray &topic, const QByteArray &payload)
{
    if (!transportConnected()) {
        return QStringLiteral("当前 MQTT 连接已断开。");
    }
    if (const auto error = context_->reserveCommand(requestId); !error.isEmpty()) {
        return error;
    }

    // P-009。离散操作用 QoS 1 等待 PUBACK，不保留、不离线缓存，不在应用层重发。
    MQTTAsync_responseOptions options = MQTTAsync_responseOptions_initializer;
    options.context = context_.get();
    options.onSuccess = &Context::commandSent;
    options.onFailure = &Context::commandFailed;
    constexpr int qos = 1;
    constexpr int retain = 0;
    const int result = MQTTAsync_send(client_, topic.constData(), static_cast<int>(payload.size()),
                                      payload.constData(), qos, retain, &options);
    if (result != MQTTASYNC_SUCCESS) {
        std::lock_guard lock(context_->mutex);
        context_->commandInFlight = 0;
        return QStringLiteral("无法提交操作：%1").arg(codeText(result));
    }
    return {};
}

} // namespace rm27::transport
