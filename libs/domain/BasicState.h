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
    BasicSample<RobotPerformanceSelectionSync> performanceSelection;
    BasicSample<SentryStatusSync> sentryStatus;
    BasicSample<RuneReading> rune;
    BasicSample<EventData> event;
    std::optional<Elimination> lastElimination;
    std::optional<AssemblyResult> lastAssemblyResult;
    bool receivedHeavyBufferEntry = false;
    bool receivedModularLauncherInstalled = false;
    std::optional<Team> lastDestroyedOutpost;
    bool receivedOpponentOutpostStop = false;
    bool receivedOpponentBaseArmorOpen = false;
    std::deque<EventData> eventHistory;
    std::optional<EventData> lastOutpostEvent;
    std::optional<EventData> lastBaseEvent;
    std::optional<RuneSize> lastActivatedRune;
    std::optional<LargeRuneResult> lastLargeRuneResult;

    void appendEvent(const EventData &notification)
    {
        constexpr std::size_t limit = 5;
        if (eventHistory.size() == limit) eventHistory.pop_front();
        eventHistory.push_back(notification);
    }

    void clearEvents()
    {
        event = {};
        lastElimination.reset();
        lastAssemblyResult.reset();
        receivedHeavyBufferEntry = false;
        receivedModularLauncherInstalled = false;
        lastDestroyedOutpost.reset();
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
