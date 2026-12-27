#pragma once

#include <chrono>
#include <optional>

namespace rm27::application {

enum class MapClickSource { Unknown, Gunner, SemiAutomaticOperator };
enum class MapClickTiming { Started, UnknownSource, Busy, TooSoon, ClockRollback };

// §1.3.1 每个来源在会话线程持有一个实例，切目标、改广播或重连均不清空间隔。
// 只判断时间。调用方另验权限，未开始的点击直接丢弃，不排队补发。
class MapClickInterval final {
public:
    using Clock = std::chrono::steady_clock;

    explicit MapClickInterval(MapClickSource source)
        : interval_(minimumInterval(source))
    {
    }

    MapClickInterval(const MapClickInterval &) = delete;
    MapClickInterval &operator=(const MapClickInterval &) = delete;

    // 只有 Started 才开始本次发送。开始和完成时间使用同一单调时钟。
    [[nodiscard]] MapClickTiming tryStart(Clock::time_point now)
    {
        if (!interval_) {
            return MapClickTiming::UnknownSource;
        }
        if (lastBusyAt_) {
            // 慢交接期间有新点击，就能确定该时刻仍忙。更早的完成时间不能解除占用。
            if (now > *lastBusyAt_) {
                lastBusyAt_ = now;
            }
            return MapClickTiming::Busy;
        }
        if (completedAt_ && now < *completedAt_) {
            return MapClickTiming::ClockRollback;
        }
        if (completedAt_ && !intervalElapsed(now)) {
            return MapClickTiming::TooSoon;
        }
        lastBusyAt_ = now;
        return MapClickTiming::Started;
    }

    // 每次 Started 仅在本地交接结束后配对一次，即便结果未知也从完成时起算。
    // 没有交接或时间倒退返回 false，保留原状态。
    [[nodiscard]] bool finish(Clock::time_point now)
    {
        if (!lastBusyAt_ || now < *lastBusyAt_) {
            return false;
        }
        lastBusyAt_.reset();
        completedAt_ = now;
        return true;
    }

private:
    static std::optional<Clock::duration> minimumInterval(MapClickSource source)
    {
        using namespace std::chrono_literals;
        constexpr auto gunnerInterval = 500ms;
        constexpr auto operatorInterval = 3s;
        switch (source) {
        case MapClickSource::Gunner: return std::chrono::ceil<Clock::duration>(gunnerInterval);
        case MapClickSource::SemiAutomaticOperator: return std::chrono::ceil<Clock::duration>(operatorInterval);
        case MapClickSource::Unknown: return std::nullopt;
        }
        return std::nullopt;
    }

    bool intervalElapsed(Clock::time_point now) const
    {
        // 先检查相加能否表示，避免极端时间点相减或截止时间相加溢出。
        return *completedAt_ <= Clock::time_point::max() - *interval_ && now >= *completedAt_ + *interval_;
    }

    const std::optional<Clock::duration> interval_;
    std::optional<Clock::time_point> lastBusyAt_;
    std::optional<Clock::time_point> completedAt_;
};

} // namespace rm27::application
