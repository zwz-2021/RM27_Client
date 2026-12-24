#pragma once

#include "BasicData.h"

namespace rm27::domain {

// Communication §2.2.3 and rules §6.6. Supply a fresh GameStatus or nullptr.
// A pause leaves the reported time intact. Never extrapolate it or derive
// elapsed time from the independently reported countdown.
inline std::optional<std::int32_t> matchElapsedSeconds(const GameData *freshGame)
{
    constexpr int matchDuration = 7 * 60;
    if (!freshGame || freshGame->current_stage != 4u) return std::nullopt;
    const auto elapsed = freshGame->stage_elapsed_sec;
    if (!elapsed || *elapsed < 0 || *elapsed >= matchDuration) return std::nullopt;
    return elapsed;
}

// Rules table 5-11. Time alone sets this upper bound. Prior completions,
// the reported maximum and other assembly restrictions are separate.
inline std::optional<unsigned> assemblyDifficultyTimeLimit(const GameData *freshGame)
{
    const auto elapsed = matchElapsedSeconds(freshGame);
    if (!elapsed) return std::nullopt;
    if (*elapsed >= 3 * 60) return 4u;
    return 1u + static_cast<unsigned>(*elapsed) / 60u;
}

// Rules §5.7.3. The match clock tells us which grants have occurred.
// It cannot tell us how many have been spent or whether the gate may open.
inline std::optional<unsigned> dartOpportunitiesGenerated(const GameData *freshGame)
{
    const auto elapsed = matchElapsedSeconds(freshGame);
    if (!elapsed) return std::nullopt;
    if (*elapsed < 30) return 0u;
    return *elapsed < 4 * 60 ? 1u : 2u;
}

} // namespace rm27::domain
