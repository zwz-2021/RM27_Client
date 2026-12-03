#pragma once

#include "BasicData.h"
#include <deque>

namespace rm27::domain {

// Local receive time is diagnostic metadata, not an official timestamp.
template<class T> struct BasicSample {
    std::optional<T> value;
    bool stale = false;
    std::int64_t receivedAtMs = -1;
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
    BasicSample<EventData> event;
    std::optional<Team> lastDestroyedOutpost;
    bool receivedOpponentOutpostStop = false;
    std::deque<EventData> outpostHistory;
    std::optional<EventData> lastOutpostEvent;
    std::optional<EventData> lastBaseEvent;
    std::optional<RuneSize> lastActivatedRune;
    std::optional<LargeRuneResult> lastLargeRuneResult;

    void appendOutpostEvent(const EventData &notification)
    {
        constexpr std::size_t limit = 5;
        if (outpostHistory.size() == limit) outpostHistory.pop_front();
        outpostHistory.push_back(notification);
    }

    void clearEvents()
    {
        event = {};
        lastDestroyedOutpost.reset();
        receivedOpponentOutpostStop = false;
        outpostHistory.clear();
        lastOutpostEvent.reset();
        lastBaseEvent.reset();
        lastActivatedRune.reset();
        lastLargeRuneResult.reset();
    }
};

} // namespace rm27::domain
