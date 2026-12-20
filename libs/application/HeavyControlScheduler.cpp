#include "HeavyControlScheduler.h"

#include <QChronoTimer>
#include <QPointer>
#ifdef Q_OS_WIN
#include <QWinEventNotifier>
#include <qt_windows.h>
#endif
#include <algorithm>
#include <utility>

namespace rm27::application {

namespace {
using namespace std::chrono;
// Communication table 2-1, CustomControl. Round the interval up so even
// calls exactly on a nanosecond boundary cannot exceed 75 in a second.
constexpr auto interval = ceil<nanoseconds>(duration<int, std::ratio<1, 75>>{1});
} // namespace

void HeavyControlWriteClock::record(Clock::time_point at)
{
    std::lock_guard lock(mutex_);
    if (!last_ || *last_ < at) last_ = at;
}

std::optional<HeavyControlWriteClock::Clock::time_point> HeavyControlWriteClock::last() const
{
    std::lock_guard lock(mutex_);
    return last_;
}

bool HeavyControlWriteClock::ready(Clock::time_point now) const
{
    const auto previous = last();
    return !previous || (now >= *previous && now - *previous >= interval);
}

// Windows can round an ordinary timer up by most of a millisecond. Use
// a one-shot waitable timer when available, still on Qt's event loop.
// The timer is only a wake-up. The monotonic check is always authoritative.
class HeavyControlScheduler::Wake final : public QChronoTimer {
public:
    explicit Wake(HeavyControlScheduler &owner)
    {
        setSingleShot(true);
        setTimerType(Qt::PreciseTimer);
        connect(this, &QChronoTimer::timeout, this, [&owner] { owner.request(); });
#ifdef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
        if (auto timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                                TIMER_MODIFY_STATE | SYNCHRONIZE)) {
            event_.setHandle(timer);
            connect(&event_, &QWinEventNotifier::activated, this, [this, &owner] {
                event_.setEnabled(false);
                owner.request();
            });
        }
#endif
    }

    ~Wake() override
    {
        cancel();
#ifdef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
        if (event_.handle()) CloseHandle(event_.handle());
#endif
    }

    void cancel()
    {
#ifdef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
        if (event_.isEnabled()) {
            event_.setEnabled(false);
            CancelWaitableTimer(event_.handle());
        }
#endif
        stop();
    }

    void arm(std::chrono::nanoseconds remaining)
    {
        // New samples must not postpone a wake already in progress.
        if (isActive()) return;
        using namespace std::chrono;
#ifdef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
        if (event_.handle()) {
            if (event_.isEnabled()) return;
            // A negative count of 100 ns ticks selects a relative deadline.
            using Unit = duration<LONGLONG, std::ratio<1, 10'000'000>>;
            LARGE_INTEGER due;
            due.QuadPart = -std::max<LONGLONG>(1, ceil<Unit>(remaining).count());
            if (SetWaitableTimer(event_.handle(), &due, 0, nullptr, nullptr, FALSE)) {
                event_.setEnabled(true);
                if (event_.isEnabled()) return;
                CancelWaitableTimer(event_.handle());
            }
        }
#endif
        setInterval(std::max(remaining, nanoseconds{milliseconds{1}}));
        start();
    }

private:
#ifdef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
    QWinEventNotifier event_;
#endif
};

HeavyControlScheduler::HeavyControlScheduler(Take take, Now now)
    : take_(std::make_shared<Take>(std::move(take))), now_(std::move(now)),
      wake_(std::make_unique<Wake>(*this))
{
}

HeavyControlScheduler::~HeavyControlScheduler() = default;

void HeavyControlScheduler::setReceiver(Receiver receiver, std::shared_ptr<const HeavyControlWriteClock> writes)
{
    cancel();
    if (writes_) lastCompletion_ = std::max(lastCompletion_, writes_->last());
    writes_ = receiver ? std::move(writes) : nullptr;
    receiver_ = receiver ? std::make_shared<Receiver>(std::move(receiver)) : nullptr;
}

void HeavyControlScheduler::cancel()
{
    wake_->cancel();
    cancelled_ = true;
    requestedAgain_ = false;
}

void HeavyControlScheduler::request()
{
    if (!receiver_) return;
    if (delivering_) {
        requestedAgain_ = true;
        return;
    }
    // A delayed QoS 0 write moves the earliest next delivery forward.
    // Leave the latest sample in the input until both clocks allow a pull.
    if (writes_) lastCompletion_ = std::max(lastCompletion_, writes_->last());
    if (lastCompletion_) {
        const auto now = now_();
        const auto elapsed = now < *lastCompletion_ ? Clock::duration::zero() : now - *lastCompletion_;
        if (elapsed < interval) {
            wake_->arm(std::chrono::ceil<std::chrono::nanoseconds>(interval - elapsed));
            return;
        }
    }

    wake_->cancel();
    // Either callback can synchronously cancel, rebind the receiver, release
    // the session or request another sample. Keep each active call alive.
    const QPointer<Wake> alive(wake_.get());
    delivering_ = true;
    cancelled_ = false;
    const auto take = take_;
    auto sample = (*take)();
    if (!alive) return;
    const bool deliver = sample && !cancelled_;
    // A detached receiver may own the last reference to this scheduler.
    // Release it only after finishing all bookkeeping for this delivery.
    const auto receiver = receiver_;
    if (deliver) {
        (*receiver)(std::move(*sample));
        if (!alive) return;
        lastCompletion_ = now_();
    }
    delivering_ = false;
    if (std::exchange(requestedAgain_, false))
        wake_->arm(deliver ? interval : std::chrono::nanoseconds::zero());
}

} // namespace rm27::application
