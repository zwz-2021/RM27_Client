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

// Rules §5.4.2. Total potential supply from the allied supply zone only.
// No report tells us which batches have already been picked up.
inline std::optional<unsigned> sentrySupplyIfUnclaimed(const GameData *freshGame)
{
    const auto elapsed = matchElapsedSeconds(freshGame);
    if (!elapsed || !freshGame->current_round.value_or(0)) return std::nullopt;
    return static_cast<unsigned>(*elapsed / 60) * 100u;
}

enum class SentrySelectionWindow { Unknown, NotStarted, Preparation, Closed };

// Rules §5.7.2. The stage alone describes the window, never the effective
// control mode or whether this terminal has permission to select it.
inline SentrySelectionWindow sentrySelectionWindow(const GameData *freshGame)
{
    using Window = SentrySelectionWindow;
    if (!freshGame || !freshGame->current_stage) return Window::Unknown;
    switch (*freshGame->current_stage) {
    case 0: return Window::NotStarted;
    case 1: return Window::Preparation;
    case 2: case 3: case 4: case 5: return Window::Closed;
    default: return Window::Unknown;
    }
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
