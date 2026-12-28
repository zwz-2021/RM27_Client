#pragma once

#include "AssemblyLevels.h"
#include "BasicData.h"

#include <cstdint>
#include <optional>

namespace rm27::domain {

inline constexpr std::uint32_t beforeMatchStage = 0;
inline constexpr std::uint32_t preparationStage = 1;
inline constexpr std::uint32_t selfCheckStage = 2;
inline constexpr std::uint32_t countdownStage = 3;
inline constexpr std::uint32_t competitionStage = 4;
inline constexpr std::uint32_t finalStage = 5;
inline constexpr std::int32_t secondsPerMinute = 60;
inline constexpr std::uint32_t millisecondsPerSecond = 1000;
inline constexpr std::int32_t matchDurationSeconds = 7 * secondsPerMinute;

// §2.2.3、规则 §6.6。传入新鲜比赛报文或空指针。暂停时保留实收时钟，不按本机时间外推。
inline std::optional<std::int32_t> matchElapsedSeconds(const GameData *freshGame)
{
    if (!freshGame || freshGame->current_stage != competitionStage) {
        return std::nullopt;
    }
    const auto elapsed = freshGame->stage_elapsed_sec;
    if (!elapsed || *elapsed < 0 || *elapsed >= matchDurationSeconds) {
        return std::nullopt;
    }
    return elapsed;
}

// 装配的核实时刻以毫秒输入。秒级比赛时钟只换单位，不在两包之间推算进度。
inline std::optional<std::uint32_t> matchElapsedMs(const GameData *freshGame)
{
    const auto seconds = matchElapsedSeconds(freshGame);
    if (!seconds) {
        return std::nullopt;
    }
    return *seconds * millisecondsPerSecond;
}

// 表 5-7 的价格公式明确使用比赛剩余秒数。允许倒计时为零，不能用阶段已用时间补缺。
inline std::optional<std::uint32_t> pricingElapsedSeconds(std::optional<std::int32_t> remainingSeconds)
{
    if (!remainingSeconds || *remainingSeconds < 0 || *remainingSeconds > matchDurationSeconds) {
        return std::nullopt;
    }
    return static_cast<std::uint32_t>(matchDurationSeconds - *remainingSeconds);
}

// 表 5-11 这里只给出按时间解锁的上限，仍须核对完成记录和实收难度。
inline std::optional<unsigned> assemblyDifficultyTimeLimit(const GameData *freshGame)
{
    const auto elapsed = matchElapsedSeconds(freshGame);
    if (!elapsed) {
        return std::nullopt;
    }
    const auto minutes = static_cast<unsigned>(*elapsed / secondsPerMinute);
    return minutes >= maxAssemblyDifficulty - 1 ? maxAssemblyDifficulty : minutes + 1;
}

// §5.4.2 仅计算己方补给区自开局累积的理论总量，无法据此推断已经领取的发数。
inline std::optional<unsigned> sentrySupplyIfUnclaimed(const GameData *freshGame)
{
    constexpr unsigned roundsPerMinute = 100;
    const auto elapsed = matchElapsedSeconds(freshGame);
    if (!elapsed || !freshGame->current_round.value_or(0)) {
        return std::nullopt;
    }
    return static_cast<unsigned>(*elapsed / secondsPerMinute) * roundsPerMinute;
}

enum class SentrySelectionWindow { Unknown, NotStarted, Preparation, Closed };

// §5.7.2 阶段只决定选择窗口，控制方式和操作授权另行核对。
inline SentrySelectionWindow sentrySelectionWindow(const GameData *freshGame)
{
    using Window = SentrySelectionWindow;
    if (!freshGame || !freshGame->current_stage || *freshGame->current_stage > finalStage) {
        return Window::Unknown;
    }
    switch (*freshGame->current_stage) {
    case beforeMatchStage: return Window::NotStarted;
    case preparationStage: return Window::Preparation;
    default: return Window::Closed;
    }
}

inline constexpr int firstDartGrantSeconds = 30;

// §5.7.3 到时产生的机会数包含已消费的机会，不能据此判断当前能否开闸。
inline std::optional<unsigned> dartOpportunitiesGenerated(const GameData *freshGame)
{
    constexpr int secondGrantSeconds = 4 * secondsPerMinute;
    const auto elapsed = matchElapsedSeconds(freshGame);
    if (!elapsed) {
        return std::nullopt;
    }
    if (*elapsed < firstDartGrantSeconds) {
        return 0u;
    }
    return *elapsed < secondGrantSeconds ? 1u : 2u;
}

} // namespace rm27::domain
