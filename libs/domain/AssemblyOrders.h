#pragma once

#include "AssemblyPrerequisite.h"
#include "AssemblySteps.h"

namespace rm27::domain {

// §2.2.21 沿用 RM26 选档后开始装配的填法。0 必须显式发送，现场核对服务器解释。
enum class AssemblyAction : std::uint32_t { Start = 0, Confirm = 1, Cancel = 2 };

struct AssemblyRequest {
    AssemblyAction action;
    unsigned difficulty;
};

struct AssemblyStart {
    unsigned difficulty = 0;
    bool zoneActive = false;       // 操作手核实本次装配区已激活，不能由图上位置代替。
    bool opponentChecked = false;  // 对方状态不适用或缺失时，须现场核实允许选择此档。
};

enum class AssemblyStartBlock {
    None, InvalidDifficulty, NoClock, TooEarly, MissingHistory, NeedsPrevious, AlreadyCompleted,
    MissingCore, AboveMaximum, UnitInserted, Moving, OpponentBusy, OpponentLevelFour,
    VerifyOpponent, VerifyZone
};

// §5.4.3。只借用同一时刻的有效读数。首级不需要后勤科技等级，不能把缺项当作 0 级。
inline AssemblyStartBlock assemblyStartBlock(const AssemblyStart &order, const AssemblyProgress &progress,
                                             const TechCoreMotionStateSync *core)
{
    using Block = AssemblyStartBlock;
    const auto limits = progress.restrictionsFor(order.difficulty);
    if (!limits) return Block::InvalidDifficulty;
    if (limits->timeUnknown) return Block::NoClock;
    if (limits->tooEarly) return Block::TooEarly;
    if (limits->historyUnknown) return Block::MissingHistory;
    if (limits->needsPrevious) return Block::NeedsPrevious;
    if (limits->alreadyCompleted) return Block::AlreadyCompleted;

    using Lock = AssemblyChangeLimits::Lock;
    const auto &change = progress.change;
    if (!core || !change || !change->maximum || change->lock == Lock::Unknown) {
        return Block::MissingCore;
    }
    if (change->lock == Lock::Locked) return Block::UnitInserted;
    if (order.difficulty > *change->maximum) return Block::AboveMaximum;
    if (core->basic_state == 2) return Block::Moving;
    if (core->basic_state != 1 && core->basic_state != 3) return Block::MissingCore;

    // §2.2.22 字段 6 仅在己方四级可用时有效。其他时候不能把沿用的 0 当作对方空闲。
    using Limit = OpponentAssemblyLimit;
    const auto opponent = *change->maximum == maxAssemblyDifficulty
        ? opponentLimitIfApplicable(core) : Limit::Unknown;
    if (opponent == Limit::AllLevels) return Block::OpponentLevelFour;
    if (opponent == Limit::LevelFourOnly && order.difficulty == maxAssemblyDifficulty) {
        return Block::OpponentBusy;
    }
    if (opponent == Limit::Unknown && !order.opponentChecked) return Block::VerifyOpponent;
    return order.zoneActive ? Block::None : Block::VerifyZone;
}

} // namespace rm27::domain
