#include "HeavyControlWake.h"

#include "HeavyControlScheduler.h"

#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif

#include <algorithm>

namespace rm27::application {

HeavyControlWake::HeavyControlWake(HeavyControlScheduler &owner)
{
    setSingleShot(true);
    setTimerType(Qt::PreciseTimer);
    connect(this, &QChronoTimer::timeout, this, [&owner] { owner.request(); });

#ifdef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
    const auto timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                              TIMER_MODIFY_STATE | SYNCHRONIZE);
    if (timer) {
        event_.setHandle(timer);
        connect(&event_, &QWinEventNotifier::activated, this, [this, &owner] {
            event_.setEnabled(false);
            owner.request();
        });
    }
#endif
}

HeavyControlWake::~HeavyControlWake()
{
    cancel();
#ifdef Q_OS_WIN
    if (event_.handle()) {
        CloseHandle(event_.handle());
    }
#endif
}

void HeavyControlWake::cancel()
{
#ifdef Q_OS_WIN
    if (event_.isEnabled()) {
        event_.setEnabled(false);
        CancelWaitableTimer(event_.handle());
    }
#endif
    stop();
}

#ifdef Q_OS_WIN
bool HeavyControlWake::armWindowsTimer(std::chrono::nanoseconds remaining)
{
    if (!event_.handle()) {
        return false;
    }
    if (event_.isEnabled()) {
        return true;
    }

    // Windows 负数表示相对时间，每刻度 100 纳秒。即使立即唤醒也至少等一个刻度。
    using Tick = std::chrono::duration<LONGLONG, std::ratio<1, 10'000'000>>;
    LARGE_INTEGER due;
    due.QuadPart = -std::max<LONGLONG>(1, std::chrono::ceil<Tick>(remaining).count());
    if (!SetWaitableTimer(event_.handle(), &due, 0, nullptr, nullptr, FALSE)) {
        return false;
    }
    event_.setEnabled(true);
    if (!event_.isEnabled()) {
        CancelWaitableTimer(event_.handle());
        return false;
    }
    return true;
}
#endif

void HeavyControlWake::arm(std::chrono::nanoseconds remaining)
{
    // 后到样本不能推迟原定唤醒。系统高精度计时器不可用时回退到 Qt 单次计时器。
    if (isActive()) {
        return;
    }
#ifdef Q_OS_WIN
    if (armWindowsTimer(remaining)) {
        return;
    }
#endif
    constexpr std::chrono::nanoseconds minimumQtDelay = std::chrono::milliseconds{1};
    setInterval(std::max(remaining, minimumQtDelay));
    start();
}

} // namespace rm27::application
