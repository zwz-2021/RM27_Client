#pragma once

#include "AssemblyProtection.h"
#include "BasicData.h"
#include "BasicSample.h"
#include "MapClickReading.h"
#include "RadarReading.h"
#include "RuneReading.h"
#include "SeatReadings.h"

#include <deque>
#include <map>

namespace rm27::domain {

// 接收顺序是本地编号，换局归零。接收时间不能当作裁判系统的效果起点。
struct EventReceipt {
    EventData report;
    std::int64_t receivedAtMs;
    std::uint32_t sequence;
};

// 由 ClientSession 在所属线程写入。UI 仅借用当前状态，需要跨线程或跨更新保存时复制读数。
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
    // 当前重装席的本局人工核对记录，独立于裁判系统的增益与科技核心读数。
    std::optional<AssemblyProtection> assemblyProtection;
    BasicSample<RobotPerformanceSelectionSync> performanceSelection;
    std::optional<std::uint32_t> performanceSelectionRound; // 到达时可核实的局号，报文本身不含局号。
    PositionReading sentryPosition;
    BasicSample<SentryStatusSync> sentryStatus;
    SentryResultReadings sentryResults;
    BasicSample<DartSelectTargetStatusSync> dartStatus;
    BasicSample<RuneReading> rune;
    BasicSample<PathReading> robotPath;
    BasicSample<MapClickReading> mapClick;
    BasicSample<RadarReading> radar;
    PositionReading robotPosition;
    BuffReadings buffs;
    BasicSample<CustomByteBlock> customByteBlock;
    BasicSample<EventData> event;
    BasicSample<PenaltyInfo> penaltyInfo;
    // 只标识本地到达先后，不代替 total_penalty_num，也不据此累加效果时长。
    std::uint32_t penaltySequence = 0;

    // 每类最近一次的解释结果独立保存，不因退出五条历史而丢失。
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
    std::map<EventKind, EventReceipt> latestEvents;
    std::uint32_t eventCount = 0;
    std::optional<EventData> lastOutpostEvent;
    std::optional<EventData> lastBaseEvent;
    std::optional<RuneSize> lastActivatedRune;
    std::optional<LargeRuneResult> lastLargeRuneResult;

    const BuffReading &exchangeBuff() const
    {
        return buffs.byType[BuffReadings::exchangeType - 1];
    }

    // 身份失效或换局时按所属范围清除。逐项执行，不用逻辑或短路跳过后续读数。
    bool clearSeatReadings()
    {
        bool changed = techCoreMotionState.clear();
        changed |= assemblyProtection.has_value();
        assemblyProtection.reset();
        changed |= performanceSelection.clear();
        performanceSelectionRound.reset();
        changed |= rune.clear();
        changed |= sentryPosition.clear();
        changed |= sentryStatus.clear();
        changed |= sentryResults.clear();
        changed |= dartStatus.clear();
        changed |= buffs.clear();
        changed |= robotPosition.clear();
        changed |= clearTriggeredFieldReports();
        // 字节块用独立信号报告清空，不触发整页更新。
        customByteBlock.clear();
        return changed;
    }

    // 原样保存最近的实收事件。仅当编号和参数均可解释时更新分类结果与历史，并返回 true。
    bool recordEvent(const EventData &report, std::int64_t receivedAtMs);

    void appendEvent(const EventData &notification)
    {
        detail::appendRecent(eventHistory, notification);
        ++eventCount;
    }

    // 地图触发报文可以因身份过期提前失效，不能一并删掉此前的事件历史。
    bool clearTriggeredFieldReports()
    {
        bool changed = robotPath.clear();
        changed |= mapClick.clear();
        changed |= radar.clear();
        return changed;
    }

    // 换局或身份明确错配时清除事件与判罚，保留独立更新的周期报文。
    void clearEvents()
    {
        event = {};
        penaltyInfo = {};
        penaltySequence = 0;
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
        latestEvents.clear();
        eventCount = 0;
        lastOutpostEvent.reset();
        lastBaseEvent.reset();
        lastActivatedRune.reset();
        lastLargeRuneResult.reset();
    }
};

} // namespace rm27::domain
