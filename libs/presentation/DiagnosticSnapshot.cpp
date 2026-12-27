#include "ClientViewModel.h"

#include <utility>

namespace rm27::presentation {

void ClientViewModel::setDiagnosticSnapshotSaver(std::function<void()> save)
{
    saveSnapshot_ = std::move(save);
}

void ClientViewModel::saveDiagnosticSnapshot()
{
    if (snapshotSaving_) {
        return;
    }
    if (!saveSnapshot_) {
        finishDiagnosticSnapshotSave(false, QStringLiteral("诊断保存入口不可用。"));
        return;
    }

    // 回调可能同步返回结果。先标记写入中，再通知界面并调用保存入口。
    snapshotSaving_ = true;
    snapshotSaveFeedback_ = QStringLiteral("正在保存本次采样……");
    emit snapshotSaveChanged();
    saveSnapshot_();
}

void ClientViewModel::finishDiagnosticSnapshotSave(bool success, const QString &detail)
{
    snapshotSaving_ = false;
    const auto title = success ? QStringLiteral("已保存诊断快照：\n") : QStringLiteral("保存失败：\n");
    snapshotSaveFeedback_ = title + detail;
    emit snapshotSaveChanged();
}

QVariantMap ClientViewModel::basicEvidence() const
{
    // 复用界面已判读的字段，保持联调工具依赖的键名。链路文件另由客户端入口采集。
    QVariantMap evidence{
        {QStringLiteral("mode"), modeText()},
        {QStringLiteral("source"), sourceText()},
        {QStringLiteral("connection"), connectionText()},
        {QStringLiteral("active"), active()},
        {QStringLiteral("health"), healthText()},
        {QStringLiteral("dynamic"), dynamicSummary()},
        {QStringLiteral("identity"), robotIdentityText()},
        {QStringLiteral("static"), staticSummary()},

        // 比赛、经济和全局单位
        {QStringLiteral("game"), gameText()},
        {QStringLiteral("gameSummary"), gameSummary()},
        {QStringLiteral("economy"), economyText()},
        {QStringLiteral("logistics"), logisticsSummary()},
        {QStringLiteral("units"), unitsSummary()},
        {QStringLiteral("topics"), topicStates()},
        {QStringLiteral("customByteSummary"), customByteSummary()},
        {QStringLiteral("mechanismStatus"), mechanismStatusText()},
        {QStringLiteral("mechanismSummary"), mechanismSummary()},
        {QStringLiteral("penaltyStatus"), penaltyStatusText()},
        {QStringLiteral("penaltySummary"), penaltySummary()},

        // 伤害、复活、模块和自检
        {QStringLiteral("diagnostic"), diagnosticText()},
        {QStringLiteral("injuryStatus"), injuryStatusText()},
        {QStringLiteral("injurySummary"), injurySummary()},
        {QStringLiteral("respawnStatus"), respawnStatusText()},
        {QStringLiteral("respawnSummary"), respawnSummary()},
        {QStringLiteral("respawnLife"), respawnLife()},
        {QStringLiteral("moduleStatus"), moduleStatusText()},
        {QStringLiteral("modulesSummary"), moduleSummary()},
        {QStringLiteral("moduleRows"), moduleRows()},
        {QStringLiteral("selfCheck"), selfCheckRows()},
        {QStringLiteral("selfCheckSummary"), selfCheckSummary()}
    };
    appendEventEvidence(evidence);
    return evidence;
}

void ClientViewModel::appendEventEvidence(QVariantMap &evidence) const
{
    const auto append = [&evidence](const QString &key, const QString &state, const QString &summary) {
        evidence.insert(key + QStringLiteral("Status"), state);
        evidence.insert(key + QStringLiteral("Summary"), summary);
    };
    append(QStringLiteral("eliminationEvent"), eliminationEventStatus(), eliminationEventSummary());
    append(QStringLiteral("assemblyResultEvent"), assemblyResultEventStatus(), assemblyResultEventSummary());
    append(QStringLiteral("heavyBufferEvent"), heavyBufferEventStatus(), heavyBufferEventSummary());
    append(QStringLiteral("moduleInstalledEvent"), moduleInstalledEventStatus(), moduleInstalledEventSummary());
    append(QStringLiteral("destroyedOutpostEvent"), destroyedOutpostEventStatus(), destroyedOutpostEventSummary());
    append(QStringLiteral("stoppedOutpostEvent"), stoppedOutpostEventStatus(), stoppedOutpostEventSummary());
    append(QStringLiteral("dartHitEvent"), dartHitEventStatus(), dartHitEventSummary());
    append(QStringLiteral("dartGateEvent"), dartGateEventStatus(), dartGateEventSummary());
    append(QStringLiteral("baseAttackedEvent"), baseAttackedEventStatus(), baseAttackedEventSummary());
    append(QStringLiteral("baseArmorEvent"), baseArmorEventStatus(), baseArmorEventSummary());
    evidence.insert(QStringLiteral("eventHistorySummary"), eventHistorySummary());
    append(QStringLiteral("outpostEvent"), outpostEventStatus(), outpostEventSummary());
    append(QStringLiteral("baseEvent"), baseEventStatus(), baseEventSummary());
    append(QStringLiteral("runeEvent"), runeEventStatus(), runeEventSummary());
    append(QStringLiteral("runeResultEvent"), runeResultEventStatus(), runeResultEventSummary());
}

} // namespace rm27::presentation
