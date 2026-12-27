#pragma once

#include "MqttTopics.h"
#include "domain/BasicData.h"

#include <QByteArray>
#include <QString>

#include <chrono>
#include <memory>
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

// 批次移交给 Qt 后独立于 Paho 的回调缓冲区。仅在全部订阅就绪时携带数据。
struct MqttBatch {
    using Mailbox = std::array<std::vector<MqttPacket>, mqtt::topics.size()>;

    QString failure;
    QString diagnostic;
    bool connected = false;
    bool allAccepted = false;
    Mailbox mailbox;

    // 移出本批全部数据，按回调到达顺序合并，保证身份和换局先后关系。
    std::vector<MqttPacket> inArrivalOrder();
};

// 每次连接独占 Paho 句柄和回调上下文。由 Qt 线程创建、调用和释放，回调不触碰 Qt 会话。
// open、subscribe、submitControl 返回空串只表示本地提交成功。连接及订阅结果由 takeBatch 获取。
class MqttConnection final {
public:
    MqttConnection(domain::OperatorSeat seat, int robotId,
                   std::shared_ptr<application::HeavyControlWriteClock> controlWrites);
    ~MqttConnection();

    QString open(const QByteArray &uri, int timeoutMs);
    QString subscribe();
    std::size_t topicCount() const;

    MqttBatch takeBatch();
    void controlStateDelivered();

    QString submitControl(const QByteArray &topic, const QByteArray &payload);
    bool transportConnected() const;

private:
    struct Context;
    std::unique_ptr<Context> context_;
    void *client_ = nullptr;
    int robotId_;
};

} // namespace rm27::transport
