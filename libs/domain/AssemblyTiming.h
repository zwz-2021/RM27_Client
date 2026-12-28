#pragma once

#include "AssemblySteps.h"
#include "MatchClock.h"

#include <algorithm>
#include <cstdint>
#include <optional>

namespace rm27::domain {

enum class AssemblyInterval { Retry, MissingCard, Withdrawal, DualCore, PairedStep };
enum class AssemblyTimingState { Waiting, RetryDelayOver, BeforeDeadline, DeadlineReached, InTime, Late, Exempt };

struct AssemblyTiming {
    AssemblyTimingState state;
    std::uint32_t intervalMs;
    std::optional<std::uint32_t> limitMs;

    constexpr std::uint32_t remainingMs() const
    {
        return limitMs && intervalMs < *limitMs ? *limitMs - intervalMs : 0;
    }
};

// §5.4.3。须用同一次装配在比赛时钟上的已核实时刻，暂停不计。连续缺卡遇到重新检出要另起一段。
// 四级同一步传两个核心分别完成的时刻，先后不限。其他规则均传起点、终点。非法区间不作判定。
constexpr std::optional<AssemblyTiming> assemblyTiming(AssemblyInterval rule, std::uint32_t firstMs,
                                                       std::uint32_t secondMs, int step = 0)
{
    using Rule = AssemblyInterval;
    using State = AssemblyTimingState;
    constexpr std::uint32_t retryMs = 1000;
    constexpr std::uint32_t missingCardMs = 15'000;
    constexpr std::uint32_t withdrawalMs = 15'000;
    constexpr std::uint32_t matchMs = matchDurationSeconds * millisecondsPerSecond;
    if (firstMs > matchMs || secondMs > matchMs || (rule != Rule::PairedStep && firstMs > secondMs)) {
        return std::nullopt;
    }
    const auto elapsedMs = std::max(firstMs, secondMs) - std::min(firstMs, secondMs);
    switch (rule) {
    case Rule::Retry:
        return AssemblyTiming{elapsedMs < retryMs ? State::Waiting : State::RetryDelayOver, elapsedMs, retryMs};
    case Rule::MissingCard:
    case Rule::Withdrawal: {
        const auto limitMs = rule == Rule::MissingCard ? missingCardMs : withdrawalMs;
        return AssemblyTiming{elapsedMs < limitMs ? State::BeforeDeadline : State::DeadlineReached,
                              elapsedMs, limitMs};
    }
    case Rule::DualCore:
    case Rule::PairedStep: {
        if (rule == Rule::PairedStep) {
            if (step < 1 || step > 6) {
                return std::nullopt;
            }
            if (step == 1 || step == 4) {
                return AssemblyTiming{State::Exempt, elapsedMs, std::nullopt};
            }
        }
        // 双核心各步骤单独比较，恰好 5 秒仍满足间隔要求。总窗从核心到位起计算。
        const auto limitMs = (rule == Rule::PairedStep ? pairedStepWindowSeconds : dualCoreWindowSeconds)
            * millisecondsPerSecond;
        return AssemblyTiming{elapsedMs <= limitMs ? State::InTime : State::Late, elapsedMs, limitMs};
    }
    }
    return std::nullopt;
}

} // namespace rm27::domain
