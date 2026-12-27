#pragma once

#include "ClientSession.h"

namespace rm27::application {

enum class TopicScope { Common, ForSeat };

// 在会话线程按工作台顺序访问主题和只读样本。回调只在本次调用内借用引用。
// 预览快照仅保留公共主题。分席项使用会话接收条件，不依据有无样本改变列表。
template<class Visitor>
void visitSessionTopics(const ClientSession &session, TopicScope scope, Visitor visit)
{
    const auto &state = session.basicState();
    visit(QStringLiteral("GameStatus"), state.game);
    visit(QStringLiteral("GlobalUnitStatus"), state.units);
    visit(QStringLiteral("GlobalLogisticsStatus"), state.logistics);
    visit(QStringLiteral("GlobalSpecialMechanism"), state.globalSpecialMechanism);
    visit(QStringLiteral("Event"), state.event);
    visit(QStringLiteral("RobotStaticStatus"), state.robotStatic);
    visit(QStringLiteral("RobotDynamicStatus"), state.robotDynamic);
    visit(QStringLiteral("RobotModuleStatus"), state.robotModule);
    visit(QStringLiteral("RobotInjuryStat"), state.robotInjury);
    visit(QStringLiteral("RobotRespawnStatus"), state.robotRespawn);

    if (scope == TopicScope::Common) {
        return;
    }
    if (session.receivesOwnPosition()) {
        visit(QStringLiteral("RobotPosition"), state.robotPosition.sample);
    }
    if (session.receivesPathPlan()) {
        visit(QStringLiteral("RobotPathPlanInfo"), state.robotPath);
    }
    if (session.receivesMapClick()) {
        visit(QStringLiteral("MapClickInfo"), state.mapClick);
    }
    if (session.receivesRadar()) {
        visit(QStringLiteral("RadarInfoToClient"), state.radar);
    }
    if (session.receivesRuneStatus()) {
        visit(QStringLiteral("RuneStatusSync"), state.rune);
    }
    if (session.receivesPerformanceSelection()) {
        visit(QStringLiteral("RobotPerformanceSelectionSync"), state.performanceSelection);
    }
    if (domain::isHeavySeat(session.seat(), session.robotId())) {
        visit(QStringLiteral("Buff"), state.lastBuff);
    }
    if (session.receivesTechCoreMotionState()) {
        visit(QStringLiteral("TechCoreMotionStateSync"), state.techCoreMotionState);
    }
    if (domain::isOperatorSeat(session.seat(), session.robotId())) {
        visit(QStringLiteral("PenaltyInfo"), state.penaltyInfo);
        visit(QStringLiteral("CustomByteBlock"), state.customByteBlock);
    }
    if (session.receivesSentryPosition()) {
        visit(QStringLiteral("RobotPosition"), state.sentryPosition.sample);
    }
    if (session.receivesSentryStatus()) {
        visit(QStringLiteral("SentryStatusSync"), state.sentryStatus);
    }
    if (session.receivesSentryCtrlResult()) {
        visit(QStringLiteral("SentryCtrlResult"), state.sentryResults.latest);
    }
    if (session.receivesDartStatus()) {
        visit(QStringLiteral("DartSelectTargetStatusSync"), state.dartStatus);
    }
}

} // namespace rm27::application
