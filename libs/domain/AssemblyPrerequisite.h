#pragma once

#include "AssemblyRewards.h"
#include "BasicData.h"
#include "MatchClock.h"

#include <array>
#include <cstdint>
#include <optional>

namespace rm27::domain {

enum class AssemblyPrerequisite { Unknown, NotRequired, Met, NotMet };
enum class AssemblyLevelFourCompletion { Unknown, NotCompleted, Completed };

// §2.2.5 后勤下发的是最高成功难度。零没有已知含义，允许裁判更正后降级。
constexpr std::optional<std::uint32_t> highestCompletedAssemblyDifficulty(const LogisticsData *freshLogistics)
{
    if (!freshLogistics || !freshLogistics->tech_level) {
        return std::nullopt;
    }
    const auto level = *freshLogistics->tech_level;
    return validAssemblyDifficulty(level) ? std::optional<std::uint32_t>(level) : std::nullopt;
}

// 规则 §5.4.3 一级不需要完成记录，其余难度至少成功完成前一级。
constexpr AssemblyPrerequisite assemblyPrerequisite(std::uint32_t targetDifficulty,
                                                    const LogisticsData *freshLogistics)
{
    using Status = AssemblyPrerequisite;
    if (targetDifficulty == 1) {
        return Status::NotRequired;
    }
    const auto completed = highestCompletedAssemblyDifficulty(freshLogistics);
    if (!validAssemblyDifficulty(targetDifficulty) || !completed) {
        return Status::Unknown;
    }
    return *completed >= targetDifficulty - 1 ? Status::Met : Status::NotMet;
}

// 表 5-12 四级每局仅限完成一次。尚未完成并不自动取得操作许可。
constexpr AssemblyLevelFourCompletion assemblyLevelFourCompletion(const LogisticsData *freshLogistics)
{
    using Completion = AssemblyLevelFourCompletion;
    const auto completed = highestCompletedAssemblyDifficulty(freshLogistics);
    if (!completed) {
        return Completion::Unknown;
    }
    return *completed == maxAssemblyDifficulty ? Completion::Completed : Completion::NotCompleted;
}

struct AssemblyRestrictions {
    bool tooEarly;
    bool needsPrevious;
    bool alreadyCompleted;
    bool timeUnknown;
    bool historyUnknown;
};

// §2.2.22 只报告当前可选上限。放入能量单元后不能换档，不能据此反推已选难度。
struct AssemblyChangeLimits {
    enum class Lock { Unknown, NoUnit, Locked };
    std::optional<unsigned> maximum;
    Lock lock = Lock::Unknown;
};

constexpr AssemblyChangeLimits assemblyChangeLimits(const TechCoreMotionStateSync &core)
{
    AssemblyChangeLimits limits{};
    const auto maximum = core.maximum_difficulty_level;
    if (maximum && validAssemblyDifficulty(*maximum)) {
        limits.maximum = *maximum;
    }
    if (core.putin_state == 1u) {
        limits.lock = AssemblyChangeLimits::Lock::Locked;
    } else if (core.putin_state == 0u) {
        limits.lock = AssemblyChangeLimits::Lock::NoUnit;
    }
    return limits;
}

// §5.7.1 完成三级是获得权限的一种途径。测速模块和未指明机器人的事件 16 均不能证明已装好。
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
    constexpr unsigned launcherDifficulty = 3;
    LauncherCheck result;
    result.moduleStale = moduleStale;
    result.installationNotice = notice;
    if (const auto highest = highestCompletedAssemblyDifficulty(logistics)) {
        result.levelThree = *highest >= launcherDifficulty;
    }
    if (!modules || moduleStale) {
        return result;
    }
    if (modules->modular_42mm && *modules->modular_42mm <= 1) {
        result.permission = *modules->modular_42mm == 1;
    }
    result.speedMonitor = modules->big_shooter;
    return result;
}

struct AssemblyUpgrade {
    unsigned completed;
    unsigned heavyLevel;
    unsigned teamLevelCap;
    std::optional<std::uint32_t> reportedLevel;
};

// 等级推算只供对照。reportedLevel 始终取实收的本局重装等级。
constexpr std::optional<AssemblyUpgrade> assemblyUpgrade(const LogisticsData *logistics,
                                                        std::optional<std::uint32_t> reportedLevel)
{
    const auto completed = highestCompletedAssemblyDifficulty(logistics);
    if (!completed) {
        return std::nullopt;
    }
    const auto level = heavyLevelByDifficulty[*completed];
    return AssemblyUpgrade{*completed, level, level, reportedLevel};
}

struct AssemblyProgress {
    using Prerequisites = std::array<AssemblyPrerequisite, maxAssemblyDifficulty>;
    Prerequisites prerequisites{};
    AssemblyLevelFourCompletion levelFourCompletion = AssemblyLevelFourCompletion::Unknown;
    std::optional<unsigned> timeLimit;
    std::optional<AssemblyChangeLimits> change;
    LauncherCheck launcher;
    std::optional<AssemblyUpgrade> upgrade;

    constexpr NextAssemblyReward rewardFor(unsigned target) const
    {
        return nextAssemblyReward(target, upgrade ? std::optional<unsigned>{upgrade->completed} : std::nullopt);
    }

    // 一项输入缺失时仍保留其他明确限制。放入锁定和下发的可选上限由 change 单列。
    constexpr std::optional<AssemblyRestrictions> restrictionsFor(unsigned target) const
    {
        if (!validAssemblyDifficulty(target)) {
            return std::nullopt;
        }
        const auto previous = prerequisites[target - 1];
        const bool finalDifficulty = target == maxAssemblyDifficulty;
        return AssemblyRestrictions{
            timeLimit && target > *timeLimit,
            previous == AssemblyPrerequisite::NotMet,
            finalDifficulty && levelFourCompletion == AssemblyLevelFourCompletion::Completed,
            !timeLimit,
            previous == AssemblyPrerequisite::Unknown
                || (finalDifficulty && levelFourCompletion == AssemblyLevelFourCompletion::Unknown)
        };
    }
};

// 同一会话时刻的有效样本，缺失或过期传空指针。仅在同步调用内借用。
struct AssemblyInputs {
    const GameData *game = nullptr;
    const LogisticsData *logistics = nullptr;
    const TechCoreMotionStateSync *core = nullptr;
    const RobotModuleData *modules = nullptr;
    std::optional<std::uint32_t> reportedLevel;
    bool moduleStale = false;
    bool installationNotice = false;
};

inline AssemblyProgress readAssemblyProgress(const AssemblyInputs &inputs)
{
    AssemblyProgress result;
    result.timeLimit = assemblyDifficultyTimeLimit(inputs.game);
    if (inputs.core) {
        result.change = assemblyChangeLimits(*inputs.core);
    }
    for (unsigned target = 1; target <= maxAssemblyDifficulty; ++target) {
        result.prerequisites[target - 1] = assemblyPrerequisite(target, inputs.logistics);
    }
    result.levelFourCompletion = assemblyLevelFourCompletion(inputs.logistics);
    result.upgrade = assemblyUpgrade(inputs.logistics, inputs.reportedLevel);
    result.launcher = launcherCheck(inputs.logistics, inputs.modules, inputs.moduleStale, inputs.installationNotice);
    return result;
}

} // namespace rm27::domain
