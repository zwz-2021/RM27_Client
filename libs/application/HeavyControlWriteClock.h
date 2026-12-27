#pragma once

#include <chrono>
#include <mutex>
#include <optional>

namespace rm27::application {

// 同步交接返回时，传输层可能尚未写出。跨线程只共享最后写出时间，不共享 Qt 对象或字节。
class HeavyControlWriteClock final {
public:
    using Clock = std::chrono::steady_clock;

    // 通信表 2-1 的 CustomControl 最高 75 Hz，向上取整至纳秒，边界处也不能超频。
    static constexpr auto minimumInterval = std::chrono::ceil<std::chrono::nanoseconds>(
        std::chrono::duration<int, std::ratio<1, 75>>{1});

    void record(Clock::time_point at)
    {
        std::lock_guard lock(mutex_);
        if (!last_ || *last_ < at) {
            last_ = at;
        }
    }

    std::optional<Clock::time_point> last() const
    {
        std::lock_guard lock(mutex_);
        return last_;
    }

    // 传输层写入前复核。若时钟回退，至少等上次写出时刻过去后再判间隔。
    bool ready(Clock::time_point now) const
    {
        const auto previous = last();
        return !previous || remaining(*previous, now) == std::chrono::nanoseconds::zero();
    }

    static std::chrono::nanoseconds remaining(Clock::time_point previous, Clock::time_point now)
    {
        if (now <= previous) {
            return minimumInterval;
        }
        const auto elapsed = now - previous;
        if (elapsed >= minimumInterval) {
            return std::chrono::nanoseconds::zero();
        }
        return std::chrono::ceil<std::chrono::nanoseconds>(minimumInterval - elapsed);
    }

private:
    mutable std::mutex mutex_;
    std::optional<Clock::time_point> last_;
};

} // namespace rm27::application
