#pragma once

#include "application/ControllerPort.h"

#include <QSemaphore>
#include <QThread>

#include <atomic>

namespace rm27::transport {

// 仅负责有线采集。串口句柄只在读取线程使用，所有界面通知排回对象所属线程。
class ControllerSerial final : public application::ControllerPort {
public:
    ~ControllerSerial() override;
    QStringList portNames() const override;
    QString start(application::SerialSettings settings) override;
    void stop() override;
    bool receiving() const override { return receiving_.load(); }
    void discardBufferedInput() override;

private:
    QString readPort(application::SerialSettings settings);
    bool deliver(QByteArray bytes, quint64 generation, Clock::time_point capturedAt);

    QThread *reader_ = nullptr;
    std::atomic<quint64> generation_{0};
    std::atomic<bool> receiving_{false};
    // 主线程长时间未消费时停止本次采集，避免无界缓存过时输入。
    static constexpr int maxPendingReads = 32;
    QSemaphore freeSlots_{maxPendingReads};
    bool closing_ = false;
};

} // namespace rm27::transport
