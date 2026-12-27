#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// 表 5-7、5-9 和 P-006。命令 5 只约定这两种发数，成功后 6 秒生效。
struct RemoteAmmo {
    static constexpr unsigned smallRounds = 100;
    static constexpr unsigned largeRounds = 10;
    static constexpr unsigned price = 150;
    static constexpr unsigned delaySeconds = 6;
};

// 表 5-7、5-8。全队上限包含此前的兑换量，不能用当前余弹或射击计数推算剩余额度。
struct AmmoExchange {
    std::uint32_t unit;      // 单次步长，发
    std::uint32_t teamCap;   // 全队累计上限，发
    std::uint32_t unitPrice; // 每个步长的金币数

    // 编码只验步长。业务报价另查全队上限。
    bool matchesStep(std::uint32_t rounds) const
    {
        return unit != 0 && rounds != 0 && rounds % unit == 0;
    }

    // rounds 是请求的发数。空结果表示不满足步长或上限，不代表官方审批结果。
    std::optional<std::uint32_t> price(std::uint32_t rounds) const
    {
        if (!matchesStep(rounds) || rounds > teamCap) {
            return std::nullopt;
        }
        return rounds / unit * unitPrice;
    }
};

inline constexpr AmmoExchange ordinary17mm{10, 1000, 10};
inline constexpr AmmoExchange ordinary42mm{1, 100, 10};

inline std::optional<AmmoExchange> ordinaryAmmo(int calibreMm)
{
    switch (calibreMm) {
    case 17: return ordinary17mm;
    case 42: return ordinary42mm;
    default: return std::nullopt;
    }
}

} // namespace rm27::domain
