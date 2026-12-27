#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// 规则 §5.6.1、表 5-19。整数权重用于结算前的精确计算，显示时才转为浮点系数。
struct BaseLogistics {
    static constexpr std::uint32_t fullHealth = 10000;
    static constexpr std::uint32_t scale = 2 * fullHealth;
    static constexpr std::uint32_t respawnBoostThreshold = 4000;
    static constexpr unsigned normalProgressPerSecond = 1;
    static constexpr unsigned boostedProgressPerSecond = 4;
    std::uint32_t health;

    static std::optional<BaseLogistics> fromHealth(std::optional<std::uint32_t> baseHealth)
    {
        if (!baseHealth || *baseHealth > fullHealth) {
            return std::nullopt;
        }
        return BaseLogistics{*baseHealth};
    }

    // §5.3.2 低于阈值时改变读条速度，复活总进度仍以裁判系统下发为准。
    constexpr bool acceleratesRespawn() const
    {
        return health < respawnBoostThreshold;
    }

    constexpr std::uint32_t weight() const
    {
        return scale - (fullHealth - health);
    }

    constexpr double coefficient() const
    {
        return static_cast<double>(weight()) / scale;
    }

    // 描述上游放大前的画面面积比例，不能用来估算接收帧率。
    constexpr double pictureAreaPercent() const
    {
        return 100.0 * coefficient() * coefficient();
    }
};

} // namespace rm27::domain
