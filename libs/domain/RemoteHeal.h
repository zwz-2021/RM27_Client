#pragma once

#include "BaseLogistics.h"
#include <cstdint>
#include <optional>

namespace rm27::domain {

struct RemoteHeal {
    static constexpr unsigned delaySeconds = 6;
    static constexpr unsigned nominalPercent = 60;
    std::optional<std::int32_t> remainingSeconds;
    std::optional<std::uint32_t> baseHealth;

    // Table 5-7: 50 + ceil((420 - seconds remaining) * 20 / 60).
    std::optional<std::uint32_t> price() const
    {
        if (!remainingSeconds || *remainingSeconds < 0 || *remainingSeconds > 420) return std::nullopt;
        return 50u + ((420u - *remainingSeconds) * 20u + 59u) / 60u;
    }

    // §5.3.1 and table 5-19. Keep the coefficient exact until settlement.
    static constexpr std::uint32_t logisticsScale = BaseLogistics::scale;
    std::optional<std::uint32_t> scaledPercent() const
    {
        const auto logistics = BaseLogistics::fromHealth(baseHealth);
        if (!logistics) return std::nullopt;
        return nominalPercent * logistics->weight();
    }

    std::optional<double> percent() const
    {
        const auto scaled = scaledPercent();
        if (!scaled) return std::nullopt;
        return static_cast<double>(*scaled) / logisticsScale;
    }

    struct Estimate {
        std::uint32_t nominal;
        std::uint32_t gain;
        std::uint32_t after;
    };

    // The rules glossary rounds settled HP to the nearest point, halves up.
    // This is only a quote at the current readings. The cap can change in six seconds.
    std::optional<Estimate> estimate(std::uint32_t current, std::uint32_t limit) const
    {
        const auto scaled = scaledPercent();
        if (!scaled || !limit || current > limit) return std::nullopt;
        constexpr auto divisor = 100u * logisticsScale;
        const auto numerator = static_cast<std::uint64_t>(limit) * *scaled;
        const auto nominal = static_cast<std::uint32_t>((numerator + divisor / 2) / divisor);
        const auto room = limit - current;
        const auto gain = nominal > room ? room : nominal;
        return Estimate{nominal, gain, current + gain};
    }
};

} // namespace rm27::domain
