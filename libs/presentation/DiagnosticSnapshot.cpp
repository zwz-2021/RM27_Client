#include "ClientViewModel.h"

#include <utility>

namespace rm27::presentation {

void ClientViewModel::setDiagnosticSnapshotSaver(std::function<void()> save)
{
    saveSnapshot_ = std::move(save);
}

void ClientViewModel::setLinkSeriesSaver(std::function<void()> save)
{
    saveSeries_ = std::move(save);
}

void ClientViewModel::saveDiagnosticSnapshot()
{
    beginDiagnosticSave(false);
}

void ClientViewModel::saveLinkSeries()
{
    beginDiagnosticSave(true);
}

void ClientViewModel::beginDiagnosticSave(bool series)
{
    if (snapshotSaving_) {
        return;
    }
    const auto save = series ? saveSeries_ : saveSnapshot_;
    if (!save) {
        finishDiagnosticSnapshotSave(false, QStringLiteral("诊断保存入口不可用。"));
        return;
    }

    // 写入和短段采样共用一个入口，一次只接受一个请求。回调可能同步返回。
    snapshotSaving_ = true;
    snapshotSaveFailed_ = false;
    savingSeries_ = series;
    snapshotSaveFeedback_ = series ? QStringLiteral("正在采样，请保持数据源运行……")
                                   : QStringLiteral("正在保存本次采样……");
    emit snapshotSaveChanged();
    save();
}

void ClientViewModel::finishDiagnosticSnapshotSave(bool success, const QString &detail)
{
    snapshotSaving_ = false;
    snapshotSaveFailed_ = !success;
    const auto title = savingSeries_ ? QStringLiteral("已保存链路记录：\n")
                                     : QStringLiteral("已保存诊断快照：\n");
    savingSeries_ = false;
    snapshotSaveFeedback_ = (success ? title : QStringLiteral("保存失败：\n")) + detail;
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
