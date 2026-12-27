#pragma once

#include "BaseLogistics.h"
#include "MatchClock.h"

#include <algorithm>
#include <cstdint>
#include <optional>

namespace rm27::domain {

struct RemoteHeal {
    static constexpr unsigned delaySeconds = 6;
    static constexpr unsigned nominalPercent = 60;
    static constexpr std::uint32_t logisticsScale = BaseLogistics::scale;

    std::optional<std::int32_t> remainingSeconds;
    std::optional<std::uint32_t> baseHealth;

    // 表 5-7 回血先乘费率，再对金币数向上取整。倒计时无效时不报价。
    std::optional<std::uint32_t> price() const
    {
        constexpr unsigned fixedCoins = 50;
        constexpr unsigned coinsPerMinute = 20;
        const auto elapsed = pricingElapsedSeconds(remainingSeconds);
        if (!elapsed) {
            return std::nullopt;
        }
        return fixedCoins + (*elapsed * coinsPerMinute + secondsPerMinute - 1) / secondsPerMinute;
    }

    // §5.3.1 与表 5-19。计算过程保留整数权重，显示百分比时再除以比例尺。
    std::optional<std::uint32_t> scaledPercent() const
    {
        const auto logistics = BaseLogistics::fromHealth(baseHealth);
        if (!logistics) {
            return std::nullopt;
        }
        return nominalPercent * logistics->weight();
    }

    std::optional<double> percent() const
    {
        const auto scaled = scaledPercent();
        if (!scaled) {
            return std::nullopt;
        }
        return static_cast<double>(*scaled) / logisticsScale;
    }

    struct Estimate {
        std::uint32_t nominal; // 未扣除溢出的理论回血量
        std::uint32_t gain;    // 不超过当前剩余空间
        std::uint32_t after;   // 本次预估的恢复后血量
    };

    // 按规则术语表把血量四舍五入到整数点。成功后 6 秒才生效，期间上限可能变化。
    std::optional<Estimate> estimate(std::uint32_t currentHealth, std::uint32_t maxHealth) const
    {
        const auto scaled = scaledPercent();
        if (!scaled || maxHealth == 0 || currentHealth > maxHealth) {
            return std::nullopt;
        }
        constexpr auto divisor = 100u * logisticsScale;
        const auto numerator = static_cast<std::uint64_t>(maxHealth) * *scaled;
        const auto nominal = static_cast<std::uint32_t>((numerator + divisor / 2) / divisor);
        const auto gain = std::min(nominal, maxHealth - currentHealth);
        return Estimate{nominal, gain, currentHealth + gain};
    }
};

} // namespace rm27::domain
