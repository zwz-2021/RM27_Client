#pragma once

#include "BasicData.h"
#include <array>
#include <cstdint>
#include <optional>

namespace rm27::domain {

enum class AssemblyPrerequisite { Unknown, NotRequired, Met, NotMet };
enum class AssemblyLevelFourCompletion { Unknown, NotCompleted, Completed };

// Communication §2.2.5 reports the highest successful assembly. Zero has
// no defined meaning. A correction can lower the reported difficulty.
constexpr std::optional<std::uint32_t> highestCompletedAssemblyDifficulty(const LogisticsData *freshLogistics)
{
    if (!freshLogistics) return std::nullopt;
    const auto level = freshLogistics->tech_level;
    if (!level || *level < 1 || *level > 4) return std::nullopt;
    return level;
}

// Rules §5.4.3, before table 5-11. This checks prior success only, not
// the time limit, reported selectable difficulty or permission to act.
constexpr AssemblyPrerequisite assemblyPrerequisite(std::uint32_t targetDifficulty,
                                                    const LogisticsData *freshLogistics)
{
    if (targetDifficulty == 1) return AssemblyPrerequisite::NotRequired;
    if (targetDifficulty < 2 || targetDifficulty > 4) return AssemblyPrerequisite::Unknown;

    const auto completed = highestCompletedAssemblyDifficulty(freshLogistics);
    if (!completed) return AssemblyPrerequisite::Unknown;
    return *completed >= targetDifficulty - 1 ? AssemblyPrerequisite::Met : AssemblyPrerequisite::NotMet;
}

// Rules §5.4.3, table 5-12. Level four can be completed only once per
// round. A lower record alone does not give permission to attempt it.
constexpr AssemblyLevelFourCompletion assemblyLevelFourCompletion(const LogisticsData *freshLogistics)
{
    const auto completed = highestCompletedAssemblyDifficulty(freshLogistics);
    if (!completed) return AssemblyLevelFourCompletion::Unknown;
    return *completed == 4 ? AssemblyLevelFourCompletion::Completed : AssemblyLevelFourCompletion::NotCompleted;
}

// Rules §5.4.3, tables 5-11 and 5-12. Keep every known restriction even
// when another input is missing. None of these checks grants permission.
struct AssemblyRestrictions {
    bool tooEarly;
    bool needsPrevious;
    bool alreadyCompleted;
    bool timeUnknown;
    bool historyUnknown;
};

// Communication §2.2.22 does not carry the selected difficulty. An inserted
// unit prevents changes to an existing selection (rules §5.4.3, p.89).
struct AssemblyChangeLimits {
    enum class Lock { Unknown, NoUnit, Locked };
    std::optional<unsigned> maximum;
    Lock lock = Lock::Unknown;
};

constexpr AssemblyChangeLimits assemblyChangeLimits(const TechCoreMotionStateSync &core)
{
    AssemblyChangeLimits limits{};
    const auto maximum = core.maximum_difficulty_level;
    if (maximum && *maximum >= 1 && *maximum <= 4) limits.maximum = *maximum;
    if (core.putin_state == 1u) limits.lock = AssemblyChangeLimits::Lock::Locked;
    if (core.putin_state == 0u) limits.lock = AssemblyChangeLimits::Lock::NoUnit;
    return limits;
}

// Rules §5.7.1. Completing level three is one route to the permission.
// Neither the speed monitor nor an unaddressed Event 16 proves installation.
struct LauncherCheck {
    std::optional<bool> levelThree;
    std::optional<bool> permission;
    std::optional<std::uint32_t> speedMonitor;
    bool moduleStale = false;
    bool installationNotice = false;

    bool permissionMismatch() const
    {
        return levelThree == true && permission == false;
    }
};

inline LauncherCheck launcherCheck(const LogisticsData *logistics, const RobotModuleData *modules,
                                   bool moduleStale, bool notice)
{
    LauncherCheck result;
    if (const auto highest = highestCompletedAssemblyDifficulty(logistics))
        result.levelThree = *highest >= 3;
    result.moduleStale = moduleStale;
    if (modules && !moduleStale) {
        if (modules->modular_42mm && *modules->modular_42mm <= 1)
            result.permission = *modules->modular_42mm == 1;
        result.speedMonitor = modules->big_shooter;
    }
    result.installationNotice = notice;
    return result;
}

// Rules §5.5.1 and table 5-12. Level four does not undo the level-three
// upgrade. The observed robot level always comes from a separate report.
struct AssemblyUpgrade {
    unsigned completed;
    unsigned heavyLevel;
    unsigned teamLevelCap;
    std::optional<std::uint32_t> reportedLevel;
};

constexpr std::optional<AssemblyUpgrade> assemblyUpgrade(const LogisticsData *logistics,
                                                       std::optional<std::uint32_t> reportedLevel)
{
    const auto completed = highestCompletedAssemblyDifficulty(logistics);
    if (!completed) return std::nullopt;
    const unsigned level = *completed == 1 ? 5u : *completed == 2 ? 7u : 10u;
    return AssemblyUpgrade{*completed, level, level, reportedLevel};
}

struct AssemblyProgress {
    using Prerequisites = std::array<AssemblyPrerequisite, 4>;
    Prerequisites prerequisites{};
    AssemblyLevelFourCompletion levelFourCompletion = AssemblyLevelFourCompletion::Unknown;
    std::optional<unsigned> timeLimit;
    std::optional<AssemblyChangeLimits> change;
    LauncherCheck launcher;
    std::optional<AssemblyUpgrade> upgrade;

    constexpr std::optional<AssemblyRestrictions> restrictionsFor(unsigned target) const
    {
        if (target < 1 || target > prerequisites.size()) return std::nullopt;
        const auto previous = prerequisites[target - 1];
        return AssemblyRestrictions{
            timeLimit && target > *timeLimit,
            previous == AssemblyPrerequisite::NotMet,
            target == 4 && levelFourCompletion == AssemblyLevelFourCompletion::Completed,
            !timeLimit,
            previous == AssemblyPrerequisite::Unknown
                || (target == 4 && levelFourCompletion == AssemblyLevelFourCompletion::Unknown)
        };
    }
};

} // namespace rm27::domain
