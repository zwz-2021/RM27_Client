#pragma once

#include "BasicData.h"

namespace rm27::domain {

// Rules table 5-28. These modifiers describe one posture, not a robot's
// final attributes after other buffs. The two wire flags are independent.
struct SentryEffect {
    enum class Heat { NoHeat, TripleGain, DoubleGain, OneThird };
    enum class Power { Half, Limit200W, Gain150, Gain120 };
    int defensePercent; // Negative for vulnerability.
    Heat heat;
    Power power;
};

inline std::optional<SentryEffect> sentryEffect(const SentryStatusSync &report)
{
    using Heat = SentryEffect::Heat;
    using Power = SentryEffect::Power;
    const auto posture = report.posture();
    if (!posture || !report.is_powered || !report.is_weakened) return std::nullopt;
    const bool boosted = *report.is_powered;
    const bool weakened = *report.is_weakened;
    if (boosted && weakened) return std::nullopt;

    switch (*posture) {
    case SentryPosture::Attack:
        return SentryEffect{-25, boosted ? Heat::NoHeat : weakened ? Heat::DoubleGain : Heat::TripleGain,
                            Power::Half};
    case SentryPosture::Defense:
        return SentryEffect{boosted ? 99 : weakened ? 25 : 50, Heat::OneThird, Power::Half};
    case SentryPosture::Movement:
        return SentryEffect{-25, Heat::OneThird, boosted ? Power::Limit200W
                                                   : weakened ? Power::Gain120 : Power::Gain150};
    }
    return std::nullopt;
}

} // namespace rm27::domain
