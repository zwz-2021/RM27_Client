#pragma once

#include "AssemblyPrerequisite.h"
#include "AssemblySteps.h"
#include "AssemblyTiming.h"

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

struct AssemblyConfirmation {
    unsigned difficulty = 0; // 操作手核对的本次难度，不能使用可选上限。
    bool verified = false;   // 核实同次装配、所需动作、未连续缺卡 15 秒且可以确认。
    bool cooperationVerified = false; // 四级双核心总窗和步骤 2、3、5、6 的协同要求。
    std::optional<std::uint32_t> failedAtMs; // 仅重试填写上次确认失败的比赛已用毫秒。
};

struct AssemblyCancellation {
    unsigned difficulty = 0;
    bool verified = false; // 已核实同次装配仍需取消，现场已确认可以执行回收。
    std::optional<std::uint32_t> deathAtMs; // 只在战亡时填写当次战亡的比赛已用毫秒。
};

enum class AssemblyCancelBlock {
    None, NoActiveCore, NotVerified, CheckLife, NeedDeathTime, WithdrawalExpired
};

inline AssemblyCancelBlock assemblyCancelBlock(const AssemblyCancellation &order, bool dead,
                                               const TechCoreMotionStateSync *core, const GameData *game)
{
    using Block = AssemblyCancelBlock;
    if (!core || !core->movingOrInPosition()) {
        return Block::NoActiveCore;
    }
    if (!order.verified) {
        return Block::NotVerified;
    }
    if (!dead) {
        return order.deathAtMs ? Block::CheckLife : Block::None;
    }

    // §5.4.3 截止时核心执行回收。事件 14 只有通知，事件 15 也没有战亡时刻。
    const auto elapsedMs = matchElapsedMs(game);
    if (!order.deathAtMs || !elapsedMs) {
        return Block::NeedDeathTime;
    }
    const auto window = assemblyTiming(AssemblyInterval::Withdrawal, *order.deathAtMs, *elapsedMs);
    if (!window) {
        return Block::NeedDeathTime;
    }
    return window->state == AssemblyTimingState::BeforeDeadline ? Block::None : Block::WithdrawalExpired;
}

enum class AssemblyConfirmBlock {
    None, InvalidDifficulty, NotInPosition, NoUnit, NoTranslation, NoRotation, VerifyConditions,
    TotalWindow, StepWindow, VerifyCooperation, VerifyFailure, RetryTooSoon
};

inline AssemblyConfirmBlock assemblyRetryBlock(const AssemblyConfirmation &order, std::uint32_t elapsedMs,
                                               std::optional<std::uint32_t> previousConfirmMs)
{
    using Block = AssemblyConfirmBlock;
    // §5.4.3 仅有选手端核实的失败才可重试。不能把事件到达、PUBACK 或本地超时当作失败时刻。
    if (previousConfirmMs && (!order.failedAtMs || *order.failedAtMs < *previousConfirmMs)) {
        return Block::VerifyFailure;
    }
    if (order.failedAtMs) {
        const auto retry = assemblyTiming(AssemblyInterval::Retry, *order.failedAtMs, elapsedMs);
        if (!retry) {
            return Block::VerifyFailure;
        }
        if (retry->state == AssemblyTimingState::Waiting) {
            return Block::RetryTooSoon;
        }
    }
    return Block::None;
}

inline AssemblyConfirmBlock assemblyCooperationBlock(const TechCoreMotionStateSync &core, bool verified)
{
    using Block = AssemblyConfirmBlock;
    // §2.2.22 未下发的时间不能按本地秒表倒推。四级总窗与双核心同一步间隔分别核实。
    if (core.remain_time_all && (!*core.remain_time_all || *core.remain_time_all > dualCoreWindowSeconds)) {
        return Block::TotalWindow;
    }
    if (core.remain_time_step && *core.remain_time_step > pairedStepWindowSeconds) {
        return Block::StepWindow;
    }
    return verified ? Block::None : Block::VerifyCooperation;
}

inline AssemblyConfirmBlock assemblyConfirmBlock(const AssemblyConfirmation &order,
                                                 const TechCoreMotionStateSync &core,
                                                 std::uint32_t elapsedMs,
                                                 std::optional<std::uint32_t> previousConfirmMs)
{
    using Block = AssemblyConfirmBlock;
    using Step = AssemblyStepState;
    const auto steps = assemblySteps(order.difficulty, &core);
    if (!steps) {
        return Block::InvalidDifficulty;
    }
    if (steps->pose != Step::Reported) {
        return Block::NotInPosition;
    }
    if (steps->insertion != Step::Reported) {
        return Block::NoUnit;
    }
    if (steps->translation != Step::NotRequired && steps->translation != Step::Reported) {
        return Block::NoTranslation;
    }
    if (steps->rotation != Step::NotRequired && steps->rotation != Step::Reported) {
        return Block::NoRotation;
    }
    if (!order.verified) {
        return Block::VerifyConditions;
    }

    const auto retry = assemblyRetryBlock(order, elapsedMs, previousConfirmMs);
    if (retry != Block::None || !steps->dualCore) {
        return retry;
    }
    return assemblyCooperationBlock(core, order.cooperationVerified);
}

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
    if (!limits) {
        return Block::InvalidDifficulty;
    }
    if (limits->timeUnknown) {
        return Block::NoClock;
    }
    if (limits->tooEarly) {
        return Block::TooEarly;
    }
    if (limits->historyUnknown) {
        return Block::MissingHistory;
    }
    if (limits->needsPrevious) {
        return Block::NeedsPrevious;
    }
    if (limits->alreadyCompleted) {
        return Block::AlreadyCompleted;
    }

    using Lock = AssemblyChangeLimits::Lock;
    const auto &change = progress.change;
    if (!core || !change || !change->maximum || change->lock == Lock::Unknown) {
        return Block::MissingCore;
    }
    if (change->lock == Lock::Locked) {
        return Block::UnitInserted;
    }
    if (order.difficulty > *change->maximum) {
        return Block::AboveMaximum;
    }
    const auto position = core->position();
    if (!position) {
        return Block::MissingCore;
    }
    if (*position == TechCorePosition::Moving) {
        return Block::Moving;
    }

    // §2.2.22 字段 6 仅在己方四级可用时有效。其他时候不能把沿用的 0 当作对方空闲。
    using Limit = OpponentAssemblyLimit;
    const auto opponent = *change->maximum == maxAssemblyDifficulty
        ? opponentLimitIfApplicable(core) : Limit::Unknown;
    if (opponent == Limit::AllLevels) {
        return Block::OpponentLevelFour;
    }
    if (opponent == Limit::LevelFourOnly && order.difficulty == maxAssemblyDifficulty) {
        return Block::OpponentBusy;
    }
    if (opponent == Limit::Unknown && !order.opponentChecked) {
        return Block::VerifyOpponent;
    }
    return order.zoneActive ? Block::None : Block::VerifyZone;
}

} // namespace rm27::domain
