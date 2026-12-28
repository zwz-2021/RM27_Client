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

    static std::optional<std::uint32_t> roundsFor(int calibreMm)
    {
        switch (calibreMm) {
        case 17: return smallRounds;
        case 42: return largeRounds;
        default: return std::nullopt;
        }
    }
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

// 操作手本次核对的场地和本局全队剩余额度，只在本地检查，不进入 CommonCommand。
// 额度单位是对应口径的发数。实收单机剩余量及增益等级都不能替代全队账目。
struct AmmoOrder {
    enum class Method { Field, Remote };

    int calibreMm = 0;
    std::uint32_t rounds = 0;
    std::optional<std::uint32_t> teamRoundsLeft;
    bool fieldConfirmed = false;
    Method method = Method::Field;

    // 远程补弹走 P-006 固定发数，不把同一参数当普通兑换计费。
    std::optional<std::uint32_t> price() const
    {
        if (method == Method::Remote && RemoteAmmo::roundsFor(calibreMm) == rounds) {
            return RemoteAmmo::price;
        }
        const auto rule = ordinaryAmmo(calibreMm);
        return method == Method::Field && rule ? rule->price(rounds) : std::nullopt;
    }

    bool withinQuota() const
    {
        const auto rule = ordinaryAmmo(calibreMm);
        return rule && teamRoundsLeft && *teamRoundsLeft <= rule->teamCap && rounds <= *teamRoundsLeft;
    }
};

} // namespace rm27::domain
