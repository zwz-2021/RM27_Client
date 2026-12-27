#pragma once

#include <QChronoTimer>
#ifdef Q_OS_WIN
#include <QWinEventNotifier>
#endif

#include <chrono>

namespace rm27::application {

class HeavyControlScheduler;

// 由调度器独占，始终在会话事件循环内唤醒。计时器只通知复核，不能直接取样或发送。
class HeavyControlWake final : public QChronoTimer {
public:
    explicit HeavyControlWake(HeavyControlScheduler &owner);
    ~HeavyControlWake() override;

    void cancel();
    void arm(std::chrono::nanoseconds remaining);

private:
#ifdef Q_OS_WIN
    bool armWindowsTimer(std::chrono::nanoseconds remaining);
    QWinEventNotifier event_;
#endif
};

} // namespace rm27::application
