#pragma once

#include "SeatStatusData.h"

namespace rm27::domain {

// 表 5-28 只说明单项姿态效果，不含其他增益叠加后的最终属性。
struct SentryEffect {
    enum class Heat { NoHeat, TripleGain, DoubleGain, OneThird };
    enum class Power { Half, Limit200W, Gain150, Gain120 };

    int defensePercent; // 负值为易伤百分比
    Heat heat;
    Power power;
};

inline std::optional<SentryEffect> sentryEffect(const SentryStatusSync &report)
{
    using Heat = SentryEffect::Heat;
    using Power = SentryEffect::Power;
    struct Effects {
        SentryEffect powered;
        SentryEffect normal;
        SentryEffect weakened;
    };

    // 列顺序与表 5-28 一致。只有一种属性随同一姿态的强化、弱化发生变化。
    constexpr Effects attack{
        {-25, Heat::NoHeat, Power::Half},
        {-25, Heat::TripleGain, Power::Half},
        {-25, Heat::DoubleGain, Power::Half}
    };
    constexpr Effects defense{
        {99, Heat::OneThird, Power::Half},
        {50, Heat::OneThird, Power::Half},
        {25, Heat::OneThird, Power::Half}
    };
    constexpr Effects movement{
        {-25, Heat::OneThird, Power::Limit200W},
        {-25, Heat::OneThird, Power::Gain150},
        {-25, Heat::OneThird, Power::Gain120}
    };

    const auto posture = report.posture();
    const auto strength = report.strength();
    if (!posture || !strength) {
        return std::nullopt;
    }

    const auto select = [strength](const Effects &effects) {
        if (*strength == SentryStrength::Powered) {
            return effects.powered;
        }
        return *strength == SentryStrength::Weakened ? effects.weakened : effects.normal;
    };
    switch (*posture) {
    case SentryPosture::Attack: return select(attack);
    case SentryPosture::Defense: return select(defense);
    case SentryPosture::Movement: return select(movement);
    }
    return std::nullopt;
}

} // namespace rm27::domain
