#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// Rule §5.6.1, table 5-19. The ratio applies to the original picture
// area before upstream enlargement. It cannot describe received frame rate.
struct BaseLogistics {
    static constexpr std::uint32_t fullHealth = 10000;
    static constexpr std::uint32_t scale = 20000;
    std::uint32_t health;

    static std::optional<BaseLogistics> fromHealth(std::optional<std::uint32_t> hp)
    {
        if (!hp || *hp > fullHealth) return std::nullopt;
        return BaseLogistics{*hp};
    }

    // §5.3.2 changes the rate separately from table 5-19's total.
    constexpr bool acceleratesRespawn() const { return health < 4000; }
    constexpr std::uint32_t weight() const { return scale - (fullHealth - health); }
    constexpr double coefficient() const { return static_cast<double>(weight()) / scale; }
    constexpr double pictureAreaPercent() const { return 100.0 * coefficient() * coefficient(); }
};

} // namespace rm27::domain
