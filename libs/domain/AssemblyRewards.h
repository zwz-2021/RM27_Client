#pragma once

#include "AssemblyLevels.h"

#include <array>
#include <optional>

namespace rm27::domain {

// 表 5-12。每次成功增加的是此后每 10 秒的收入，不是一次性发放的金币。
struct AssemblyReward {
    unsigned firstCoinsPer10s;
    std::optional<unsigned> repeatCoinsPer10s;
    unsigned defensePercent; // 首次完成后本方地面机器人、前哨站和基地至局末的防御增益
    bool unlocksLauncher;
};

inline constexpr std::array<AssemblyReward, maxAssemblyDifficulty> assemblyRewards{{
    {40, 4, 0, false},
    {20, 8, 0, false},
    {20, 12, 25, true},
    {40, std::nullopt, 50, false}
}};

enum class NextAssemblyReward { Unknown, First, Repeat, Exhausted };

// 最高成功难度只用于区分下一次的收益分支。它不包含重复次数，也不授予装配资格。
constexpr NextAssemblyReward nextAssemblyReward(unsigned target, std::optional<unsigned> highest)
{
    using Next = NextAssemblyReward;
    if (!validAssemblyDifficulty(target) || !highest || !validAssemblyDifficulty(*highest)) {
        return Next::Unknown;
    }
    if (*highest < target) {
        return Next::First;
    }
    return assemblyRewards[target - 1].repeatCoinsPer10s ? Next::Repeat : Next::Exhausted;
}

} // namespace rm27::domain
