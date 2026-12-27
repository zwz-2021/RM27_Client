#pragma once

#include "MqttDataSource.h"
#include "application/ClientSession.h"

#include <chrono>
#include <functional>
#include <optional>

namespace rm27::transport {

// 隔离检查使用同一条 MQTT 连接接收比赛状态和交付样本。仅会话线程操作。
class LocalHeavyControlSession final {
public:
    // 同步回调，参数只在本次调用期间有效。错误为空只表示 Paho 接受提交。
    using OnSubmit = std::function<void(const QString &, const QByteArray &)>;
    LocalHeavyControlSession(int port, int robotId, domain::OperatorSeat seat, OnSubmit onSubmit);

    application::ClientSession &session()
    {
        return session_;
    }

    // 单调时钟，尚未写出时返回空。连接状态直接取自传输层，可能早于 Qt 断开通知。
    std::optional<std::chrono::steady_clock::time_point> lastWrite() const;
    bool transportConnected() const;

private:
    QString submit(const QByteArray &data);

    MqttDataSource source_;
    application::ClientSession session_{source_};
};

} // namespace rm27::transport
