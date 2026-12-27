#pragma once

#include "RobotIdentity.h"

#include <cstdint>
#include <optional>
#include <string>

namespace rm27::domain {

// 通信 §2.2.7 的事件号。只用于解释 param，不代替对应的周期状态。
enum class EventKind : std::int32_t {
    Elimination = 1,
    OutpostDestroyed = 2,
    LargeRuneResult = 3,
    RuneActivated = 4,
    RedOutpostControl = 5,
    BlueOutpostControl = 6,
    RedBaseControl = 7,
    BlueBaseControl = 8,
    DartHit = 9,
    OpponentDartGateOpened = 10,
    OwnBaseAttacked = 11,
    OpponentOutpostStop = 12,
    OpponentBaseArmorOpen = 13,
    HeavyBufferEntry = 14,
    AssemblyResult = 15,
    ModularLauncherInstalled = 16,
};

enum class PositionControl { RedTemporary, RedFull, BlueTemporary, BlueFull };
enum class RuneSize { Small, Large };
enum class AssemblyResult {
    Success, PulledOut, Timeout, AwayFromAssemblyArea, HeavyRobotDefeated,
    LevelFourCooperationTimeout, VoluntaryExit, EnergyUnitMissing, BufferExpired
};

struct LargeRuneResult {
    // §5.6.3 共五组，每组成功至少命中一臂，最多两臂。下限只适用于成功事件。
    static constexpr unsigned armGroups = 5;
    static constexpr unsigned maxActivatedArms = armGroups * 2;

    unsigned activatedArms;
    std::string averageRings;
};

struct Elimination {
    RobotIdentity victim;
    RobotIdentity winner;
};

enum class DartHitTarget { Outpost = 1, BaseFixed, BaseRandomFixed, BaseRandomMoving, BaseEndMoving };

struct DartHit {
    Team team;
    DartHitTarget target;
};

// 始终保留线上编号和参数。解释方法返回独立结果，编号不适用或参数无效时返回空值。
// 没有参数的通知兼容字段缺失和显式空串，不接受非空字符串。
struct EventData {
    std::optional<std::int32_t> event_id;
    std::optional<std::string> param;

    std::optional<EventKind> kind() const;
    std::optional<Elimination> elimination() const;
    std::optional<Team> destroyedOutpostTeam() const;
    std::optional<LargeRuneResult> largeRuneResult() const;
    std::optional<RuneSize> activatedRune() const;
    bool isOutpostChange() const;
    bool isBaseChange() const;
    std::optional<PositionControl> positionControl() const;
    std::optional<DartHit> dartHit() const;
    bool isOpponentDartGateOpened() const;
    bool isOwnBaseAttacked() const;
    bool isOpponentOutpostStop() const;
    bool isOpponentBaseArmorOpen() const;
    bool isHeavyBufferEntry() const;
    std::optional<AssemblyResult> assemblyResult() const;
    bool isModularLauncherInstalled() const;

private:
    bool isNotification(EventKind expected) const;
};

} // namespace rm27::domain
