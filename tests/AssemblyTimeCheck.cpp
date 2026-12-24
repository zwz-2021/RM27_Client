// AT-014/015/016/046. Rules table 5-11 and §6.6, communication §2.2.3.
#include "domain/MatchClock.h"
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string>

namespace {
using namespace rm27::domain;

void expect(const GameData *game, std::optional<unsigned> expected, const char *scenario)
{
    const auto actual = assemblyDifficultyTimeLimit(game);
    if (actual == expected) return;
    const auto value = [](auto v) { return v ? std::to_string(*v) : "missing"; };
    const auto elapsed = game ? value(game->stage_elapsed_sec) : "no sample";
    throw std::runtime_error(std::string(scenario) + ", elapsed seconds " + elapsed + ", expected "
                             + value(expected) + ", received " + value(actual));
}

void matchSeconds()
{
    // Inclusive ranges transcribed from the four rows of the unlock table.
    struct Range { int first, last; unsigned limit; };
    constexpr Range ranges[] = {{0, 59, 1}, {60, 119, 2}, {120, 179, 3}, {180, 419, 4}};
    for (const auto &range : ranges) {
        for (int second = range.first; second <= range.last; ++second) {
            GameData game;
            game.current_stage = 4;
            game.stage_elapsed_sec = second;
            expect(&game, range.limit, "elapsed only");
            game.is_paused = false;
            game.stage_countdown_sec = 0;
            expect(&game, range.limit, "running with conflicting countdown");
            game.is_paused = true;
            game.stage_countdown_sec = 420;
            expect(&game, range.limit, "paused with independent countdown");
        }
    }
}

void correctionsAndGaps()
{
    GameData game;
    game.current_stage = 4;
    game.is_paused = true;
    game.stage_countdown_sec = 240;
    game.stage_elapsed_sec = 180;
    expect(&game, 4, "paused");
    game.stage_elapsed_sec = 59;
    expect(&game, 1, "backward correction");
    expect(nullptr, std::nullopt, "expired");
    game.stage_elapsed_sec.reset();
    expect(&game, std::nullopt, "countdown alone");
    using Seconds = std::numeric_limits<std::int32_t>;
    for (const auto second : {Seconds::min(), -1, 420, 421, Seconds::max()}) {
        game.stage_elapsed_sec = second;
        expect(&game, std::nullopt, "outside match");
    }
    game.stage_elapsed_sec = 120;
    game.current_stage.reset();
    expect(&game, std::nullopt, "missing stage");
    for (const auto stage : {0u, 1u, 2u, 3u, 5u, 6u, 255u, UINT32_MAX}) {
        game.current_stage = stage;
        expect(&game, std::nullopt, "wrong stage");
    }
    game.current_stage = 4;
    expect(&game, 3, "restored match");
}
} // namespace

int main()
{
    try {
        matchSeconds();
        correctionsAndGaps();
        std::cout << "PASS: assembly time limits for all 420 seconds, pauses, corrections and gaps.\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
