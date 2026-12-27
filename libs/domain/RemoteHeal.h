#pragma once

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

    // §5.3.1 and table 5-19. This ratio uses current base health only.
    // At settlement the cap and the logistics coefficient may have changed.
    std::optional<double> percent() const
    {
        if (!baseHealth || *baseHealth > 10000) return std::nullopt;
        const auto loss = 10000u - *baseHealth;
        return nominalPercent * (20000u - loss) / 20000.0;
    }
};

} // namespace rm27::domain
