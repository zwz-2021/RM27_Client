#pragma once

#include "DartHitTarget.h"
#include "MatchClock.h"

namespace rm27::domain {

enum class DartTargetChange {
    Unknown, Unchanged, BeforeOpening, Opening, OutpostHitRequired, Locked
};

// §5.7.3 时钟只能排除尚未到点的机会。1 Hz 状态不能证明剩余次数、冷却起点或发射窗口。
struct DartLimits {
    enum class Phase { Unknown, OutsideMatch, Paused, BeforeFirstGrant, GrantReached };
    enum class Gate { Unknown, Closed, Opening, Open };
    enum class Movement { UnknownTarget, NotRequired, MustStop };

    Phase phase = Phase::Unknown;
    Gate gate = Gate::Unknown;
    Movement movement = Movement::UnknownTarget;

    // 公开接口沿用原名，三个时长均为秒。首次关闸后冷却，完全开闸后分别计发射和检测窗口。
    static constexpr unsigned firstCloseCooldown = 15;
    static constexpr unsigned launchWindow = 30;
    static constexpr unsigned detectionWindow = 40;
};

// §2.2.30 不含机会余额与冷却。仅接收本次从官方端核实的条件，不能存成下一次的默认值。
struct DartGateOrder {
    std::uint32_t expectedTarget = 0;
    std::optional<unsigned> verifiedRemaining;
    bool verifiedCooldownClear = false;
};

enum class DartGateBlock { None, UnknownGate, NotClosed, TargetChanged, UnknownClock, NoGrant,
                           MissingBalance, Exhausted, ExcessBalance, CooldownUnverified };

inline DartLimits::Gate dartGate(const DartSelectTargetStatusSync *status)
{
    using Gate = DartLimits::Gate;
    if (!status || !status->open) {
        return Gate::Unknown;
    }
    switch (*status->open) {
    case 0: return Gate::Closed;
    case 1: return Gate::Opening;
    case 2: return Gate::Open;
    default: return Gate::Unknown;
    }
}

// 调用方另核对席位、身份、比赛阶段和暂停。产生次数仅用作上界，不按本地发送次数扣减。
inline DartGateBlock checkDartOpening(const DartGateOrder &order, const DartSelectTargetStatusSync *status,
                                      std::optional<unsigned> generated)
{
    using Block = DartGateBlock;
    const auto gate = dartGate(status);
    if (gate == DartLimits::Gate::Unknown) {
        return Block::UnknownGate;
    }
    if (gate != DartLimits::Gate::Closed) {
        return Block::NotClosed;
    }
    if (!dartTarget(order.expectedTarget) || status->target_id != order.expectedTarget) {
        return Block::TargetChanged;
    }
    if (!generated) {
        return Block::UnknownClock;
    }
    if (!*generated) {
        return Block::NoGrant;
    }
    if (!order.verifiedRemaining) {
        return Block::MissingBalance;
    }
    if (!*order.verifiedRemaining) {
        return Block::Exhausted;
    }
    if (*order.verifiedRemaining > *generated) {
        return Block::ExcessBalance;
    }
    return order.verifiedCooldownClear ? Block::None : Block::CooldownUnverified;
}

inline constexpr unsigned maxDartsPerRound = 4;

struct DartLaunchOrder {
    std::uint32_t expectedTarget = 0;
    std::optional<std::int32_t> fullyOpenedAtSeconds; // 官方核实的本次完全开启时刻，按比赛已过秒数
    std::optional<unsigned> verifiedRemainingDarts;
    bool confirmed = false;
};

enum class DartLaunchBlock { None, Unconfirmed, NotOpen, TargetChanged, UnknownWindow, Expired, Stock };

inline bool plausibleDartOpening(std::optional<std::int32_t> opened, std::optional<std::int32_t> elapsed)
{
    return opened && elapsed && *opened >= firstDartGrantSeconds && *opened <= *elapsed;
}

struct DartRetargetOrder {
    std::uint32_t target = 0;
    std::optional<std::int32_t> fullyOpenedAtSeconds;
    bool verifiedOutpostHit = false; // 现场核实本次开闸期间己方确已命中前哨站
    bool verifiedUnused = false;     // 同一次开闸尚未改选
};

// §5.7.3 门态 2 本身不能证明还在发射窗。移动目标的静止条件约束命中判定，不代替发射窗。
inline DartLaunchBlock checkDartLaunch(const DartLaunchOrder &order, const DartSelectTargetStatusSync *status,
                                       std::optional<std::int32_t> elapsedSeconds)
{
    using Block = DartLaunchBlock;
    if (!order.confirmed) {
        return Block::Unconfirmed;
    }
    if (dartGate(status) != DartLimits::Gate::Open) {
        return Block::NotOpen;
    }
    if (!dartTarget(order.expectedTarget) || status->target_id != order.expectedTarget) {
        return Block::TargetChanged;
    }
    const auto opened = order.fullyOpenedAtSeconds;
    if (!plausibleDartOpening(opened, elapsedSeconds)) {
        return Block::UnknownWindow;
    }
    if (*elapsedSeconds - *opened >= static_cast<int>(DartLimits::launchWindow)) {
        return Block::Expired;
    }
    const auto darts = order.verifiedRemainingDarts.value_or(0);
    return darts && darts <= maxDartsPerRound ? Block::None : Block::Stock;
}

// 同一次开闸期间只有命中前哨后才可改选一次基地。事件 9 缺开闸序号，不能仅凭最近命中放行。
inline DartTargetChange dartTargetChange(const DartSelectTargetStatusSync *freshStatus, std::uint32_t target)
{
    using Change = DartTargetChange;
    const auto current = freshStatus ? dartTarget(freshStatus->target_id) : std::nullopt;
    const auto requested = dartTarget(target);
    if (!current || !requested) {
        return Change::Unknown;
    }
    if (current == requested) {
        return Change::Unchanged;
    }

    switch (dartGate(freshStatus)) {
    case DartLimits::Gate::Closed: return Change::BeforeOpening;
    case DartLimits::Gate::Opening: return Change::Opening;
    case DartLimits::Gate::Open:
        return *current == DartHitTarget::Outpost ? Change::OutpostHitRequired : Change::Locked;
    case DartLimits::Gate::Unknown: return Change::Unknown;
    }
    return Change::Unknown;
}

inline DartLimits::Phase dartPhase(const GameData *game)
{
    using Phase = DartLimits::Phase;
    if (!game || !game->current_stage || *game->current_stage > finalStage) {
        return Phase::Unknown;
    }
    if (*game->current_stage != competitionStage) {
        return Phase::OutsideMatch;
    }
    if (game->is_paused == true) {
        return Phase::Paused;
    }
    if (!game->is_paused || !game->current_round.value_or(0)) {
        return Phase::Unknown;
    }
    const auto generated = dartOpportunitiesGenerated(game);
    if (!generated) {
        return Phase::Unknown;
    }
    return *generated == 0 ? Phase::BeforeFirstGrant : Phase::GrantReached;
}

// 三种需要移动的目标仅在检测模块静止后才能有效命中。是否已停由官方选手端显示。
inline DartLimits::Movement dartMovement(const DartSelectTargetStatusSync *status)
{
    using Movement = DartLimits::Movement;
    const auto target = status ? dartTarget(status->target_id) : std::nullopt;
    if (!target) {
        return Movement::UnknownTarget;
    }
    switch (*target) {
    case DartHitTarget::Outpost:
    case DartHitTarget::BaseFixed:
        return Movement::NotRequired;
    case DartHitTarget::BaseRandomFixed:
    case DartHitTarget::BaseRandomMoving:
    case DartHitTarget::BaseEndMoving:
        return Movement::MustStop;
    }
    return Movement::UnknownTarget;
}

// 各输入独立传入新鲜值或空指针。比赛时间缺失时仍能解释本包闸门和目标。
inline DartLimits dartLimits(const GameData *game, const DartSelectTargetStatusSync *status)
{
    return {dartPhase(game), dartGate(status), dartMovement(status)};
}

} // namespace rm27::domain
