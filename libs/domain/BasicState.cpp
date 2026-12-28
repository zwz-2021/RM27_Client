#include "BasicState.h"

#include <utility>

namespace rm27::domain {
namespace {

template<class T>
bool remember(std::optional<T> &last, std::optional<T> result)
{
    if (!result) {
        return false;
    }
    last = std::move(result);
    return true;
}

bool remember(bool &received, bool valid)
{
    if (valid) {
        received = true;
    }
    return valid;
}

// 事件只记录发生过的事实。例如基地受击没有伤害数值，不能改写周期血量。
bool updateLastEvent(BasicState &state, EventKind kind, const EventData &report)
{
    switch (kind) {
    case EventKind::Elimination:
        return remember(state.lastElimination, report.elimination());
    case EventKind::OutpostDestroyed:
        return remember(state.lastDestroyedOutpost, report.destroyedOutpostTeam());
    case EventKind::LargeRuneResult:
        return remember(state.lastLargeRuneResult, report.largeRuneResult());
    case EventKind::RuneActivated:
        return remember(state.lastActivatedRune, report.activatedRune());
    case EventKind::RedOutpostControl:
    case EventKind::BlueOutpostControl:
    case EventKind::RedBaseControl:
    case EventKind::BlueBaseControl:
        if (!report.positionControl()) {
            return false;
        }
        if (report.isOutpostChange()) {
            state.lastOutpostEvent = report;
        } else {
            state.lastBaseEvent = report;
        }
        return true;
    case EventKind::DartHit:
        return remember(state.lastDartHit, report.dartHit());
    case EventKind::OpponentDartGateOpened:
        return remember(state.receivedOpponentDartGateOpened, report.isOpponentDartGateOpened());
    case EventKind::OwnBaseAttacked:
        return remember(state.receivedOwnBaseAttacked, report.isOwnBaseAttacked());
    case EventKind::OpponentOutpostStop:
        return remember(state.receivedOpponentOutpostStop, report.isOpponentOutpostStop());
    case EventKind::OpponentBaseArmorOpen:
        return remember(state.receivedOpponentBaseArmorOpen, report.isOpponentBaseArmorOpen());
    case EventKind::HeavyBufferEntry:
        return remember(state.receivedHeavyBufferEntry, report.isHeavyBufferEntry());
    case EventKind::AssemblyResult:
        return remember(state.lastAssemblyResult, report.assemblyResult());
    case EventKind::ModularLauncherInstalled:
        return remember(state.receivedModularLauncherInstalled, report.isModularLauncherInstalled());
    }
    return false;
}

} // namespace

bool BasicState::recordEvent(const EventData &report, std::int64_t receivedAtMs)
{
    // §2.2.7 触发消息没有周期时效或唯一序号。相同的两个有效通知也按接收顺序分别入队。
    event = {report, false, receivedAtMs};
    const auto kind = report.kind();
    if (!kind || !updateLastEvent(*this, *kind, report)) {
        return false;
    }
    appendEvent(report);
    // 红蓝前哨与基地各有一条独立的最近通知。未知和无效报文只更新上面的诊断原值。
    latestEvents.insert_or_assign(*kind, EventReceipt{report, receivedAtMs, eventCount});
    return true;
}

} // namespace rm27::domain
