#pragma once

#include "AssemblyLevels.h"
#include "SeatStatusData.h"

namespace rm27::domain {

enum class AssemblyStepState { NotRequired, Unknown, Pending, Reported };

enum class OpponentAssemblyLimit { Unknown, None, LevelFourOnly, AllLevels };

// §2.2.22 字段 6 仅在己方四级装配可用时有效。这里仅解释该前提下的限制，不签发许可。
inline OpponentAssemblyLimit opponentLimitIfApplicable(const TechCoreMotionStateSync *core)
{
    if (!core || !core->enemy_core_status) {
        return OpponentAssemblyLimit::Unknown;
    }
    switch (*core->enemy_core_status) {
    case 0: return OpponentAssemblyLimit::None;
    case 1: return OpponentAssemblyLimit::LevelFourOnly;
    case 2: return OpponentAssemblyLimit::AllLevels;
    default: return OpponentAssemblyLimit::Unknown;
    }
}

struct AssemblySteps {
    AssemblyStepState pose;
    AssemblyStepState insertion;
    AssemblyStepState translation;
    AssemblyStepState rotation;
    bool dualCore;
};

inline constexpr unsigned dualCoreWindowSeconds = 45;
inline constexpr unsigned pairedStepWindowSeconds = 5;

// §5.4.3 逐项检查目标难度所需动作。§2.2.22 仅报告一个旋转位，无法分别确认步骤 4、5。
// 传入本局新鲜报文，空指针表示未知。即使全部已报告，也不能据此确认所选难度或装配成功。
inline std::optional<AssemblySteps> assemblySteps(unsigned difficulty, const TechCoreMotionStateSync *core)
{
    if (!validAssemblyDifficulty(difficulty)) {
        return std::nullopt;
    }
    using State = AssemblyStepState;
    const auto flag = [core](auto field) {
        const auto value = core ? TechCoreMotionStateSync::stepReported(core->*field) : std::nullopt;
        if (!value) {
            return State::Unknown;
        }
        return *value ? State::Reported : State::Pending;
    };

    State pose = State::Unknown;
    const auto position = core ? core->position() : std::nullopt;
    if (position) {
        pose = *position == TechCorePosition::InPosition ? State::Reported : State::Pending;
    }
    return AssemblySteps{
        pose,
        flag(&TechCoreMotionStateSync::putin_state),
        difficulty >= 2 ? flag(&TechCoreMotionStateSync::move_state) : State::NotRequired,
        difficulty >= 3 ? flag(&TechCoreMotionStateSync::rotate_state) : State::NotRequired,
        difficulty == 4
    };
}

} // namespace rm27::domain
