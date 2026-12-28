#pragma once

#include "application/IDataSource.h"
#include "domain/OperatorSeat.h"

#include <QElapsedTimer>
#include <QTimer>
#include <memory>

namespace rm27::application {
class HeavyControlWriteClock;
}

namespace rm27::transport {

class MqttConnection;
struct MqttBatch;

// MQTT 3.1.1。Qt 所属线程管理启停、订阅和交付，Paho 回调只写本次连接的队列。
// 每次重连独占上下文。停止后旧消息失效，新连接重新逐项确认，只交付获准主题。
class MqttDataSource final : public application::IDataSource {
    Q_OBJECT
public:
    // robotId 转成十进制 clientID，connectTimeoutMs 分别约束连接与订阅阶段。
    MqttDataSource(QString host, int port, int robotId, int connectTimeoutMs,
                   domain::OperatorSeat seat, QObject *parent = nullptr);
    ~MqttDataSource() override;
    // 仅在停止后切换身份，运行中调用不改变当前连接。
    void setIdentityWhileStopped(int robotId, domain::OperatorSeat seat);
    void start() override;
    void stop() override;

private:
    // 会话线程同步提交。返回空串表示已交给 Paho，非空为本地拒绝原因。
    // 调用结束即可释放原数据。写出回调只释放在途位置和更新诊断，不确认业务完成。
    friend class LocalHeavyControlSession;
    std::shared_ptr<const application::HeavyControlWriteClock> controlWriteClock() const override;
    QString submitUplink(const application::UplinkSubmission &request) override;

    void beginAttempt();
    void connectAddress(const QString &address);
    void drain();
    void deliverBatch(MqttBatch &batch);
    void subscribe();
    void finishSubscriptions(const application::SubscriptionReplies &replies);
    void fail(const QString &detail);
    void releaseAttempt();

    QString host_;
    int port_;
    int robotId_;
    domain::OperatorSeat seat_;
    int timeoutMs_;
    QTimer poll_;
    QTimer retryTimer_;
    int nextRetryMs_ = 0;
    QElapsedTimer phaseClock_;
    QElapsedTimer commandClock_;
    std::shared_ptr<application::HeavyControlWriteClock> controlWrites_;
    std::unique_ptr<MqttConnection> connection_;
    int lookupId_ = -1;
    quint64 generation_ = 0;
    bool active_ = false;
    bool subscribing_ = false;
    bool ready_ = false;
};

} // namespace rm27::transport
