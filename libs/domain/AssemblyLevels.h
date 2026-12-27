#pragma once

#include <array>
#include <cstdint>

namespace rm27::domain {

// 规则 §5.5.1、表 5-12。索引 0 表示初始等级，四级装配保留三级已获得的提升。
inline constexpr std::array<unsigned, 5> heavyLevelByDifficulty{1, 5, 7, 10, 10};
inline constexpr unsigned maxAssemblyDifficulty = heavyLevelByDifficulty.size() - 1;

constexpr bool validAssemblyDifficulty(std::uint32_t difficulty)
{
    return difficulty >= 1 && difficulty <= maxAssemblyDifficulty;
}

constexpr bool validHeavyLevel(std::uint32_t level)
{
    for (const auto allowed : heavyLevelByDifficulty) {
        if (level == allowed) {
            return true;
        }
    }
    return false;
}

} // namespace rm27::domain
