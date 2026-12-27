#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

struct HeavyResources {
    std::optional<std::uint32_t> balance;

    std::optional<std::uint32_t> shortfall(std::uint32_t cost) const
    {
        if (!balance) return std::nullopt;
        return cost > *balance ? cost - *balance : 0u;
    }
};

// Rules tables 5-7 and 5-8. The cap is for the entire team, including
// earlier purchases. Neither a robot's ammo nor its shots tell us the rest.
struct AmmoExchange {
    std::uint32_t unit;
    std::uint32_t teamCap;
    std::uint32_t unitPrice;

    std::optional<std::uint32_t> price(std::uint32_t rounds) const
    {
        if (!rounds || rounds > teamCap || rounds % unit) return std::nullopt;
        return rounds / unit * unitPrice;
    }
};

inline std::optional<AmmoExchange> ordinaryAmmo(int calibre)
{
    switch (calibre) {
    case 17: return AmmoExchange{10, 1000, 10};
    case 42: return AmmoExchange{1, 100, 10};
    default: return std::nullopt;
    }
}

} // namespace rm27::domain
