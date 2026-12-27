#pragma once

#include "BasicData.h"
#include "RuneReading.h"
#include <deque>

namespace rm27::domain {

// Local receive time is diagnostic metadata, not an official timestamp.
template<class T> struct BasicSample {
    std::optional<T> value;
    bool stale = false;
    std::int64_t receivedAtMs = -1;

    bool clear()
    {
        if (!value) return false;
        *this = {};
        return true;
    }
};

struct BuffReading {
    BasicSample<Buff> sample;
    std::optional<std::uint32_t> remainingSeconds;
};

// §2.2.14. Bound storage even when senders use arbitrary type codes.
struct BuffReadings {
    std::array<BuffReading, 7> byType{};
    BuffReading other;

    BuffReading &select(std::uint32_t code)
    {
        return code >= 1 && code <= byType.size() ? byType[code - 1] : other;
    }
};

struct PositionReading {
    enum class Rejection { None, MissingOwner, UnknownOwner, OtherRobot, NonFinite };
    BasicSample<RobotPosition> sample;
    Rejection rejection = Rejection::None;
    std::optional<std::uint32_t> rejectedOwner;

    bool clear()
    {
        const bool populated = sample.value || rejection != Rejection::None;
        *this = {};
        return populated;
    }
};

// Triggered §2.2.32 reports in arrival order. A command kind is not a
// request ID. Count local observations, including duplicates, not actions.
struct SentryResultReadings {
    BasicSample<SentryCtrlResult> latest;
    std::deque<SentryCtrlResult> history;
    std::uint64_t count = 0;

    void append(const SentryCtrlResult &report, std::int64_t receivedAtMs)
    {
        constexpr std::size_t limit = 5;
        if (history.size() == limit) history.pop_front();
        history.push_back(report);
        latest = {report, false, receivedAtMs};
        ++count;
    }

    bool clear()
    {
        if (!latest.clear()) return false;
        history.clear();
        count = 0;
        return true;
    }
};

struct BasicState {
    BasicSample<GameData> game;
    BasicSample<GlobalUnitData> units;
    BasicSample<LogisticsData> logistics;
    BasicSample<RobotStaticData> robotStatic;
    BasicSample<RobotDynamicData> robotDynamic;
    BasicSample<RobotModuleData> robotModule;
    BasicSample<RobotInjuryData> robotInjury;
    BasicSample<RobotRespawnData> robotRespawn;
    BasicSample<GlobalSpecialMechanismData> globalSpecialMechanism;
    BasicSample<TechCoreMotionStateSync> techCoreMotionState;
    BasicSample<RobotPerformanceSelectionSync> performanceSelection;
    BasicSample<Buff> lastBuff;
    BuffReadings buffs;
    const BuffReading &exchangeBuff() const { return buffs.byType[5]; }

    PositionReading robotPosition;
    PositionReading sentryPosition;
    BasicSample<SentryStatusSync> sentryStatus;
    SentryResultReadings sentryResults;
    BasicSample<DartSelectTargetStatusSync> dartStatus;
    BasicSample<RuneReading> rune;
    BasicSample<EventData> event;
    BasicSample<PenaltyInfo> penaltyInfo;
    BasicSample<CustomByteBlock> customByteBlock;
    std::optional<Elimination> lastElimination;
    std::optional<AssemblyResult> lastAssemblyResult;
    bool receivedHeavyBufferEntry = false;
    bool receivedModularLauncherInstalled = false;
    std::optional<Team> lastDestroyedOutpost;
    std::optional<DartHit> lastDartHit;
    bool receivedOpponentDartGateOpened = false;
    bool receivedOwnBaseAttacked = false;
    bool receivedOpponentOutpostStop = false;
    bool receivedOpponentBaseArmorOpen = false;
    std::deque<EventData> eventHistory;
    std::optional<EventData> lastOutpostEvent;
    std::optional<EventData> lastBaseEvent;
    std::optional<RuneSize> lastActivatedRune;
    std::optional<LargeRuneResult> lastLargeRuneResult;

    // Seat-specific readings must not survive the identity or round that provided them.
    bool clearSeatReadings()
    {
        bool changed = techCoreMotionState.clear();
        changed |= performanceSelection.clear();
        changed |= rune.clear();
        changed |= lastBuff.clear();
        buffs = {};
        changed |= robotPosition.clear();
        changed |= sentryPosition.clear();
        changed |= sentryStatus.clear();
        changed |= sentryResults.clear();
        changed |= dartStatus.clear();
        changed |= customByteBlock.clear();
        return changed;
    }

    void appendEvent(const EventData &notification)
    {
        constexpr std::size_t limit = 5;
        if (eventHistory.size() == limit) eventHistory.pop_front();
        eventHistory.push_back(notification);
    }

    void clearEvents()
    {
        event = {};
        penaltyInfo = {};
        lastElimination.reset();
        lastAssemblyResult.reset();
        receivedHeavyBufferEntry = false;
        receivedModularLauncherInstalled = false;
        lastDestroyedOutpost.reset();
        lastDartHit.reset();
        receivedOpponentDartGateOpened = false;
        receivedOwnBaseAttacked = false;
        receivedOpponentOutpostStop = false;
        receivedOpponentBaseArmorOpen = false;
        eventHistory.clear();
        lastOutpostEvent.reset();
        lastBaseEvent.reset();
        lastActivatedRune.reset();
        lastLargeRuneResult.reset();
    }
};

} // namespace rm27::domain
