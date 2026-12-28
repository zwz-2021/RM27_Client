#pragma once

#include "MqttTopics.h"
#include "application/SubscriptionReply.h"
#include "domain/BasicData.h"

#include <QByteArray>
#include <QString>

#include <chrono>
#include <memory>
#include <optional>
#include <variant>
#include <vector>

namespace rm27::application {
class HeavyControlWriteClock;
}

namespace rm27::transport {

struct MqttPacket {
    std::size_t topicIndex;
    std::variant<QByteArray, domain::BasicMessage> payload;
    quint64 arrival;
    std::chrono::steady_clock::time_point receivedAt;

    qint64 ageMs() const;
};

struct CommandReceipt {
    quint64 requestId;
    QString error;
};

// 批次移交给 Qt 后独立于 Paho 的回调缓冲区。等全部 SUBACK 返回后，只携带获准主题的数据。
struct MqttBatch {
    using Mailbox = std::array<std::vector<MqttPacket>, mqtt::topics.size()>;

    QString failure;
    QString diagnostic;
    bool connected = false;
    bool subscriptionsSettled = false;
    application::SubscriptionReplies subscriptions; // 仅在确认结果发生变化时携带
    Mailbox mailbox;
    std::optional<CommandReceipt> receipt;

    // 移出本批全部数据，按回调到达顺序合并，保证身份和换局先后关系。
    std::vector<MqttPacket> inArrivalOrder();
};

// 每次连接独占 Paho 句柄和回调上下文。由 Qt 线程创建、调用和释放，回调不触碰 Qt 会话。
// open、subscribe 和两类提交 返回空串只表示本地提交成功。连接及订阅结果由 takeBatch 获取。
class MqttConnection final {
public:
    MqttConnection(domain::OperatorSeat seat, int robotId,
                   std::shared_ptr<application::HeavyControlWriteClock> controlWrites);
    ~MqttConnection();

    QString open(const QByteArray &uri, int timeoutMs);
    QString subscribe();
    std::size_t topicCount() const;

    MqttBatch takeBatch();
    void stateDelivered(std::size_t topicIndex);

    QString submitControl(const QByteArray &topic, const QByteArray &payload);
    // 当前连接仅保留一个等待 PUBACK 的离散请求。立即拒绝时不另发回调。
    QString submitCommand(quint64 requestId, const QByteArray &topic, const QByteArray &payload);
    bool transportConnected() const;

private:
    struct Context;
    std::unique_ptr<Context> context_;
    void *client_ = nullptr;
    int robotId_;
};

} // namespace rm27::transport
