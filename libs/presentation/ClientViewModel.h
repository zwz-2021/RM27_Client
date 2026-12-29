#pragma once

#include "application/ClientSession.h"
#include "domain/RunMode.h"
#include "video/UdpVideoStatus.h"
#include "video/VideoReceiveHealth.h"

#include <QList>
#include <QObject>
#include <QPointF>
#include <QRectF>
#include <QString>
#include <QTimer>
#include <QVariant>
#include <QVariantMap>
#include <QVariantList>
#include <functional>
#include <optional>

namespace rm27::presentation {

// 只把应用状态投影给 QML；不解析配置文件或协议，也不创建数据源。
class ClientViewModel : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList sessionNotices READ sessionNotices NOTIFY sessionNoticesChanged)
    Q_PROPERTY(QVariantMap sessionReading READ sessionReading NOTIFY sessionReadingChanged)
    Q_PROPERTY(QString modeText READ modeText CONSTANT)
    Q_PROPERTY(QString connectionText READ connectionText NOTIFY stateChanged)
    Q_PROPERTY(QString connectionDetail READ connectionDetail NOTIFY stateChanged)
    Q_PROPERTY(bool active READ active NOTIFY stateChanged)
    Q_PROPERTY(bool canStart READ canStart NOTIFY stateChanged)
    Q_PROPERTY(bool hasSnapshot READ hasSnapshot NOTIFY snapshotChanged)
    Q_PROPERTY(QString sequenceText READ sequenceText NOTIFY snapshotChanged)
    Q_PROPERTY(QString elapsedText READ elapsedText NOTIFY snapshotChanged)
    Q_PROPERTY(QString startupError READ startupError CONSTANT)
    Q_PROPERTY(QString logPath READ logPath CONSTANT)
    Q_PROPERTY(QString logWriteError READ logWriteError NOTIFY logWriteErrorChanged)
    Q_PROPERTY(bool snapshotSaving READ snapshotSaving NOTIFY snapshotSaveChanged)
    Q_PROPERTY(bool snapshotSaveFailed READ snapshotSaveFailed NOTIFY snapshotSaveChanged)
    Q_PROPERTY(QString snapshotSaveFeedback READ snapshotSaveFeedback NOTIFY snapshotSaveChanged)
    Q_PROPERTY(bool preview READ preview CONSTANT)
    Q_PROPERTY(QString sourceText READ sourceText NOTIFY identityChanged)
    Q_PROPERTY(QString seatText READ seatText NOTIFY identityChanged)
    Q_PROPERTY(bool infantrySeat READ infantrySeat NOTIFY identityChanged)
    Q_PROPERTY(bool videoReception READ videoReception NOTIFY identityChanged)
    Q_PROPERTY(QString videoLogisticsText READ videoLogisticsText NOTIFY videoLogisticsChanged)
    Q_PROPERTY(bool heavySeat READ heavySeat NOTIFY identityChanged)
    Q_PROPERTY(bool commanderSeat READ commanderSeat NOTIFY identityChanged)
    Q_PROPERTY(QString draftContext READ draftContext NOTIFY draftContextChanged)
    Q_PROPERTY(QVariantMap draftField READ draftField NOTIFY draftContextChanged)
    Q_PROPERTY(QVariantMap sentryMapMarker READ sentryMapMarker NOTIFY basicStateChanged)
    Q_PROPERTY(bool canSendHeavyControl READ canSendHeavyControl NOTIFY heavyControlChanged)
    Q_PROPERTY(QString heavyControlText READ heavyControlText NOTIFY heavyControlChanged)
    Q_PROPERTY(QString heavyBalance READ heavyBalance NOTIFY heavyBalanceChanged)
    Q_PROPERTY(QString exchangeBuffText READ exchangeBuffText NOTIFY basicStateChanged)
    Q_PROPERTY(QString heavyBuffText READ heavyBuffText NOTIFY basicStateChanged)
    Q_PROPERTY(QString launcherCondition READ launcherCondition NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap respawnOffer READ respawnOffer NOTIFY respawnOfferChanged)
    Q_PROPERTY(QString freeRespawnText READ freeRespawnText NOTIFY freeRespawnChanged)
    Q_PROPERTY(QString paidRespawnText READ paidRespawnText NOTIFY paidRespawnChanged)
    Q_PROPERTY(QString remoteAmmoText READ remoteAmmoText NOTIFY remoteAmmoChanged)
    Q_PROPERTY(QString remoteHealText READ remoteHealText NOTIFY remoteHealChanged)
    Q_PROPERTY(FieldView fieldView READ fieldView NOTIFY fieldViewChanged)
    Q_PROPERTY(bool fieldRadarEnabled READ fieldRadarEnabled NOTIFY identityChanged)
    Q_PROPERTY(QVariantList fieldRadar READ fieldRadar NOTIFY fieldRadarChanged)
    Q_PROPERTY(QVariantMap fieldMapClick READ fieldMapClick NOTIFY fieldMapClickChanged)
    Q_PROPERTY(QVariantMap fieldPath READ fieldPath NOTIFY fieldPathChanged)
    Q_PROPERTY(QList<QPointF> fieldPathPoints READ fieldPathPoints NOTIFY fieldPathPointsChanged)
    Q_PROPERTY(QVariantMap fieldPosition READ fieldPosition NOTIFY fieldPositionChanged)
    Q_PROPERTY(int configuredRobotId READ configuredRobotId NOTIFY identityChanged)
    Q_PROPERTY(QVariantList receiverChoices READ receiverChoices CONSTANT)
    Q_PROPERTY(QString personalConfigPath READ personalConfigPath NOTIFY personalConfigPathChanged)
    Q_PROPERTY(QString configFeedback READ configFeedback NOTIFY configFeedbackChanged)
    Q_PROPERTY(QVariantMap commandStates READ commandStates NOTIFY commandsChanged)
    Q_PROPERTY(QVariantList operationPermissions READ operationPermissions NOTIFY identityChanged)
    Q_PROPERTY(QString actionFeedback READ actionFeedback NOTIFY actionFeedbackChanged)
    Q_PROPERTY(QString diagnosticText READ diagnosticText NOTIFY diagnosticChanged)
    Q_PROPERTY(QString udpBindingText READ udpBindingText NOTIFY udpChanged)
    Q_PROPERTY(QString udpCountersText READ udpCountersText NOTIFY udpChanged)
    Q_PROPERTY(QString udpPacketRateText READ udpPacketRateText NOTIFY udpChanged)
    Q_PROPERTY(QString udpFrameRateText READ udpFrameRateText NOTIFY udpChanged)
    Q_PROPERTY(QString udpPacketAgeText READ udpPacketAgeText NOTIFY udpPacketAgeChanged)
    Q_PROPERTY(QString udpHeaderText READ udpHeaderText NOTIFY udpChanged)
    Q_PROPERTY(QString udpAssemblyText READ udpAssemblyText NOTIFY udpChanged)
    Q_PROPERTY(QString udpLastFrameText READ udpLastFrameText NOTIFY udpChanged)
    Q_PROPERTY(QString videoDecodeText READ videoDecodeText NOTIFY videoDecodeChanged)
    Q_PROPERTY(QString videoDecodeRateText READ videoDecodeRateText NOTIFY videoDecodeRateChanged)
    Q_PROPERTY(QString videoPresentationRateText READ videoPresentationRateText NOTIFY videoPresentationRateChanged)
    Q_PROPERTY(QVariantMap staticReading READ staticReading NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap dynamicReading READ dynamicReading NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap injuryReading READ injuryReading NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap respawnReading READ respawnReading NOTIFY basicStateChanged)
    Q_PROPERTY(QString healthText READ healthText NOTIFY basicStateChanged)
    Q_PROPERTY(QString dynamicStatusText READ dynamicStatusText NOTIFY basicStateChanged)
    Q_PROPERTY(QString dynamicSummary READ dynamicSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString robotIdentityText READ robotIdentityText NOTIFY basicStateChanged)
    Q_PROPERTY(QString staticSummary READ staticSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap gameReading READ gameReading NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap unitsReading READ unitsReading NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap logisticsReading READ logisticsReading NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap mechanismReading READ mechanismReading NOTIFY basicStateChanged)
    Q_PROPERTY(QString gameText READ gameText NOTIFY basicStateChanged)
    Q_PROPERTY(QString gameSummary READ gameSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString economyText READ economyText NOTIFY basicStateChanged)
    Q_PROPERTY(QString logisticsSummary READ logisticsSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString unitsSummary READ unitsSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString mechanismStatusText READ mechanismStatusText NOTIFY basicStateChanged)
    Q_PROPERTY(QString mechanismSummary READ mechanismSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap buffReadings READ buffReadings NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap penaltyReading READ penaltyReading NOTIFY penaltyReadingChanged)
    Q_PROPERTY(QString penaltyStatusText READ penaltyStatusText NOTIFY basicStateChanged)
    Q_PROPERTY(QString penaltySummary READ penaltySummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString eliminationEventStatus READ eliminationEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString eliminationEventSummary READ eliminationEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString assemblyResultEventStatus READ assemblyResultEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString assemblyResultEventSummary READ assemblyResultEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString moduleInstalledEventStatus READ moduleInstalledEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString moduleInstalledEventSummary READ moduleInstalledEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString heavyBufferEventStatus READ heavyBufferEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString heavyBufferEventSummary READ heavyBufferEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString destroyedOutpostEventStatus READ destroyedOutpostEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString destroyedOutpostEventSummary READ destroyedOutpostEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString stoppedOutpostEventStatus READ stoppedOutpostEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString stoppedOutpostEventSummary READ stoppedOutpostEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString dartHitEventStatus READ dartHitEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString dartHitEventSummary READ dartHitEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString dartGateEventStatus READ dartGateEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString dartGateEventSummary READ dartGateEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString baseAttackedEventStatus READ baseAttackedEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString baseAttackedEventSummary READ baseAttackedEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString baseArmorEventStatus READ baseArmorEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString baseArmorEventSummary READ baseArmorEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap eventReading READ eventReading NOTIFY eventReadingChanged)
    Q_PROPERTY(QString eventHistorySummary READ eventHistorySummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString operatorEventHistory READ operatorEventHistory NOTIFY basicStateChanged)
    Q_PROPERTY(QString outpostEventStatus READ outpostEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString outpostEventSummary READ outpostEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString baseEventStatus READ baseEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString baseEventSummary READ baseEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantMap performanceReading READ performanceReading NOTIFY performanceReadingChanged)
    Q_PROPERTY(QVariantMap techCoreReading READ techCoreReading NOTIFY techCoreReadingChanged)
    Q_PROPERTY(QVariantMap positionReading READ positionReading NOTIFY basicStateChanged)
    Q_PROPERTY(QString sentryPositionText READ sentryPositionText NOTIFY basicStateChanged)
    Q_PROPERTY(QString groundHeatText READ groundHeatText NOTIFY basicStateChanged)
    Q_PROPERTY(QString operatorPenaltyNotice READ operatorPenaltyNotice NOTIFY basicStateChanged)
    Q_PROPERTY(QString heavyPositionText READ heavyPositionText NOTIFY basicStateChanged)
    Q_PROPERTY(QString sentryEffectText READ sentryEffectText NOTIFY sentryReadingChanged)
    Q_PROPERTY(QVariantMap sentryPostureChecks READ sentryPostureChecks NOTIFY sentryReadingChanged)
    Q_PROPERTY(QVariantMap sentryReading READ sentryReading NOTIFY sentryReadingChanged)
    Q_PROPERTY(QVariantMap sentryCommandStates READ sentryCommandStates NOTIFY commandsChanged)
    Q_PROPERTY(QVariantList sentryCommands READ sentryCommands CONSTANT)
    Q_PROPERTY(QString sentryStockText READ sentryStockText NOTIFY basicStateChanged)
    Q_PROPERTY(QString baseDefenseText READ baseDefenseText NOTIFY basicStateChanged)
    Q_PROPERTY(QString sentrySurcharge READ sentrySurcharge NOTIFY sentrySurchargeChanged)
    Q_PROPERTY(QString sentryHealTotal READ sentryHealTotal NOTIFY sentrySurchargeChanged)
    Q_PROPERTY(QVariantMap sentryAmmoTotals READ sentryAmmoTotals NOTIFY sentrySurchargeChanged)
    Q_PROPERTY(QVariantMap dartReading READ dartReading NOTIFY dartReadingChanged)
    Q_PROPERTY(QStringList dartTargets READ dartTargets CONSTANT)
    Q_PROPERTY(QString dartNotices READ dartNotices NOTIFY basicStateChanged)
    Q_PROPERTY(QString dartLimitsText READ dartLimitsText NOTIFY dartLimitsChanged)
    Q_PROPERTY(QVariantMap sentryResultReading READ sentryResultReading NOTIFY sentryResultReadingChanged)
    Q_PROPERTY(QVariantMap runeReading READ runeReading NOTIFY runeReadingChanged)
    Q_PROPERTY(QString runeEventStatus READ runeEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString runeEventSummary READ runeEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString runeResultEventStatus READ runeResultEventStatus NOTIFY basicStateChanged)
    Q_PROPERTY(QString runeResultEventSummary READ runeResultEventSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString injuryStatusText READ injuryStatusText NOTIFY basicStateChanged)
    Q_PROPERTY(QString injurySummary READ injurySummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString respawnStatusText READ respawnStatusText NOTIFY basicStateChanged)
    Q_PROPERTY(QString respawnSummary READ respawnSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QString respawnLife READ respawnLife NOTIFY basicStateChanged)
    Q_PROPERTY(double respawnProgressRatio READ respawnProgressRatio NOTIFY basicStateChanged)
    Q_PROPERTY(QString moduleStatusText READ moduleStatusText NOTIFY basicStateChanged)
    Q_PROPERTY(QString moduleSummary READ moduleSummary NOTIFY basicStateChanged)
    Q_PROPERTY(QVariantList moduleRows READ moduleRows NOTIFY moduleRowsChanged)
    Q_PROPERTY(QVariantList visibleTopicRows READ visibleTopicRows NOTIFY visibleTopicRowsChanged)
    Q_PROPERTY(QVariantMap customByteReading READ customByteReading NOTIFY customByteReadingChanged)
    Q_PROPERTY(QString customByteSummary READ customByteSummary NOTIFY customByteSummaryChanged)
    Q_PROPERTY(QVariantList buffRows READ buffRows NOTIFY buffRowsChanged)
    Q_PROPERTY(QVariantList topicStates READ topicStates NOTIFY topicStatesChanged)
    Q_PROPERTY(QVariantList selfCheckRows READ selfCheckRows NOTIFY selfCheckChanged)
    Q_PROPERTY(QString selfCheckSummary READ selfCheckSummary NOTIFY selfCheckChanged)

public:
    // 费用面板使用协议定义的编号选择显示项。默认高亮进攻姿态不代表选中或执行。
    enum SentryChoice {
        SentryAttack = domain::sentryCommand::attack,
        SentryOrdinaryAmmo = domain::sentryCommand::ordinaryAmmo,
        SentryRemoteAmmo = domain::sentryCommand::remoteAmmo,
        SentryRemoteHeal = domain::sentryCommand::remoteHeal
    };
    Q_ENUM(SentryChoice)

    enum FieldView { FieldWaiting, FieldUnmatched, FieldExpired, FieldRed, FieldBlue };
    Q_ENUM(FieldView)
    FieldView fieldView() const
    {
        return fieldView_;
    }

    bool fieldRadarEnabled() const
    {
        return infantrySeat() && session_.receivesRadar();
    }

    QVariantList fieldRadar() const
    {
        return fieldRadar_;
    }

    QVariantMap fieldMapClick() const
    {
        return fieldMapClick_;
    }

    QVariantMap fieldPath() const
    {
        return fieldPath_;
    }

    QList<QPointF> fieldPathPoints() const
    {
        return fieldPathPoints_;
    }

    QVariantMap fieldPosition() const
    {
        return fieldPosition_;
    }

    // width 和 height 为可用逻辑像素。缺少身份或双轴坐标、点在场外时不提供标记。
    Q_INVOKABLE QVariantMap fieldMarker(double width, double height) const;
    // 同一 UI 线程。仅投影指挥席收到的本方哨兵，返回逻辑像素 centre 及可选角度 rotation，失效返回空。
    Q_INVOKABLE QVariantMap fieldSentryMarker(double width, double height) const;
    Q_INVOKABLE QRectF fieldRect(double width, double height) const;
    // 在逻辑像素与场地米值间转换。越界或无有效视角时返回无效值，原点仍是合法点。
    Q_INVOKABLE QVariant fieldMetresAt(double width, double height, QPointF pixel) const;
    Q_INVOKABLE QVariant fieldScreenPoint(double width, double height, QPointF metres) const;

    // 在 UI 线程使用。session 须比本对象存活更久，mode 缺失时只显示配置错误。
    ClientViewModel(application::ClientSession &session,
                    std::optional<domain::RunMode> mode,
                    QString startupError, QString logPath, QObject *parent = nullptr,
                    bool operatorVideoEnabled = false);

    // UI 线程读取跨页面提示，按 key、text、warning 展示。列表随状态整体替换，不能作为操作许可。
    QVariantList sessionNotices() const
    {
        return sessionNotices_;
    }

    // UI 线程取得本机连接和身份状态。subscriptionsReady 表示已有可接收的订阅，逐项结果见 topicStates。
    // 报文、时效和操作许可分别查对应的 Reading、topicStates 和 operationPermissions。
    QVariantMap sessionReading() const
    {
        return sessionReading_;
    }

    QString modeText() const;
    QString connectionText() const;
    QString connectionDetail() const;
    bool active() const;
    bool canStart() const;
    bool hasSnapshot() const;
    QString sequenceText() const;
    QString elapsedText() const;
    QString startupError() const;
    QString logPath() const;
    // 主线程记录本次运行的首次写入错误，停启数据源不清除。空串表示尚无运行中错误。
    QString logWriteError() const;
    void setLogWriteError(const QString &detail);
    bool snapshotSaving() const
    {
        return snapshotSaving_;
    }

    // UI 线程读取最近一次导出是否失败，新请求开始即复位。原因由 snapshotSaveFeedback 返回。
    bool snapshotSaveFailed() const
    {
        return snapshotSaveFailed_;
    }

    QString snapshotSaveFeedback() const
    {
        return snapshotSaveFeedback_;
    }

    // 在 UI 线程安装保存入口。回调发起后台写入，结束时须回到 UI 线程报告路径或失败原因。
    void setDiagnosticSnapshotSaver(std::function<void()> save);
    void setLinkSeriesSaver(std::function<void()> save);
    void finishDiagnosticSnapshotSave(bool success, const QString &detail);
    bool preview() const;
    QString sourceText() const;
    QString seatText() const;
    bool infantrySeat() const;
    bool videoReception() const;
    // 返回基地血量对应的规则降采样提示和控件交付状态，不测量实际画质。
    QString videoLogisticsText() const
    {
        return videoLogisticsText_;
    }

    bool heavySeat() const;
    bool commanderSeat() const;

    // QML 保存不透明的草稿代次。空串或代次变化时丢弃旧输入，非空不代表允许发送。
    QString draftContext() const
    {
        return draftContext_;
    }
    QVariantMap draftField() const;
    QVariantMap sentryMapMarker() const;
    // 地图局部坐标 u、v 均为 0～1。失效或越界返回空，x、y 为场地米值文本。
    Q_INVOKABLE QVariantMap pickMapTarget(const QString &context, double u, double v) const;
    // 在 QML 线程核对 x、y 米值。有效时返回场地米值 point 和图片局部 u、v，失效时返回空。
    Q_INVOKABLE QVariantMap mapTargetMarker(const QString &x, const QString &y) const;
    // QML 线程使用当前 draftContext。接收编号用逗号分隔，只返回核对说明，不触发发送。
    Q_INVOKABLE QString checkMapDraft(const QString &context, int scope, const QString &recipients,
                                      int style, const QString &icon, int type, const QString &x,
                                      const QString &y, const QString &opponent) const;
    // 同一输入的结构化结果。text 沿用格式说明，error 非空表示格式或实际投递对象不合规。
    // 场地坐标单位为米。另查 sessionReading.mapClickError 取得当前权限和阶段限制。
    Q_INVOKABLE QVariantMap reviewMapDraft(const QString &context, int scope, const QString &recipients,
                                          int style, const QString &icon, int type, const QString &x,
                                          const QString &y, const QString &opponent) const;

    // 参数同 checkMapDraft。操作手确认后调用一次，返回空串表示已提交，异步结果见 commandStates。
    Q_INVOKABLE QString sendMapClick(const QString &context, int scope, const QString &recipients,
                                     int style, const QString &icon, int type, const QString &x,
                                     const QString &y, const QString &opponent);

    // 仅重装席显示会话判读的控制条件，其他席位返回空串。
    QString heavyControlText() const
    {
        return heavyControlText_;
    }

    bool canSendHeavyControl() const
    {
        return canSendHeavyControl_;
    }
    // QML 线程。先核对十六进制输入，再凭当前 draftContext 确认一次。空串明确表示零字节。
    // 核对返回 ok、detail，发送返回提交结果文本。只有发送入口可能发布。
    Q_INVOKABLE QVariantMap inspectHeavyControl(const QString &hex) const;
    Q_INVOKABLE QString sendHeavyControlOnce(const QString &context, const QString &hex);

    QString heavyBalance() const
    {
        return heavyBalance_;
    }

    // 上报余时和本地估时分别展示，类型 6 单列在兑换报价旁。
    QString exchangeBuffText() const;
    QString heavyBuffText() const;
    // 同时展示许可、测速和本局通知。缺少有效重装身份时返回空串。
    QString launcherCondition() const;
    // 当前可核对的一项复活，包含许可键、报价文本和未授权原因。没有合格读条时为空。
    QVariantMap respawnOffer() const
    {
        return respawnOffer_;
    }
    Q_INVOKABLE QString requestRespawn(const QString &context, const QString &key, const QString &coins);
    QString freeRespawnText() const
    {
        return freeRespawnText_;
    }

    QString paidRespawnText() const
    {
        return paidRespawnText_;
    }

    // 核实本局全队剩余额度（十进制发数）。核对返回 error 或本次固定发数、费用和上下文。
    // 同一 UI 线程确认后提交原参数。空串表示已提交，结果见 commandStates。
    Q_INVOKABLE QVariantMap reviewRemoteAmmo(int calibreMm, const QString &teamRoundsLeft) const;
    Q_INVOKABLE QString requestRemoteAmmo(const QString &context, int calibreMm, const QString &teamRoundsLeft);
    QString remoteAmmoText() const
    {
        return remoteAmmoText_;
    }

    // UI 线程核对当前金币和许可。返回 error 或 context、coins。须由操作手再次确认再提交。
    Q_INVOKABLE QVariantMap reviewRemoteHeal() const;
    Q_INVOKABLE QString requestRemoteHeal(const QString &context, const QString &coins);
    QString remoteHealText() const
    {
        return remoteHealText_;
    }

    // calibre 为 17 或 42（毫米），rounds 为十进制发数。只返回报价或失败原因，不发布请求。
    Q_INVOKABLE QString checkAmmoExchange(int calibre, const QString &rounds) const;
    // UI 线程，仅在操作手已确认增益点后预检本次额度和实收条件。空串表示此刻可提交，不锁定资格。
    Q_INVOKABLE QString verifyAmmoExchange(int calibreMm, const QString &rounds,
                                          const QString &teamRoundsLeft) const;
    // 逐单核实场地与本口径的全队剩余额度（十进制发数），不沿用上一笔。
    // UI 线程，空串表示已提交。非空是拒绝原因，到账观察见 commandStates。
    Q_INVOKABLE QString requestAmmoExchange(const QString &context, int calibreMm, const QString &rounds,
                                            const QString &teamRoundsLeft, bool fieldConfirmed);
    // 当前连接配置的 MQTT 编号，和静态报文中收到的编号分开显示。
    int configuredRobotId() const
    {
        return session_.robotId();
    }

    // 旧版配置工具的协议编号列表。客户端选机用 ConnectionTarget 中的四个对象。
    QVariantList receiverChoices() const;
    QString personalConfigPath() const
    {
        return personalConfigPath_;
    }

    QString configFeedback() const
    {
        return configFeedback_;
    }

    // 仅兼容旧配置工具，工作台不装入此回调。UI 线程传入接收编号，空串表示成功。
    void setPersonalConfigEditor(QString path, std::function<QString(int)> save);
    // UI 线程读取当前席位清单副本。key 是配置名，configured 只表示已列入本机许可。
    // protocolReady 表示发送入口已接通。protocolGap 说明缺少哪项依据，不能由配置覆盖。
    QVariantList operationPermissions() const;
    // 以许可键查最近一次提交。未提交或身份失效没有该键。delivery 和 observation 独立变化。
    QVariantMap commandStates() const;
    // 同步读取当前公共阻断原因，不发消息。空串不代表业务条件全部满足。
    Q_INVOKABLE QString operationAccessError(const QString &key) const;
    QString actionFeedback() const;
    QString diagnosticText() const;
    // UI 线程接收统计副本。收包和组帧各取最近一秒，包龄来自本机单调时钟。
    // 绑定失败或停止时撤下速率，解码与显示交付各用自己的通知。
    void setUdpStatus(const video::UdpVideoStatus &status);
    QString udpBindingText() const;
    QString udpCountersText() const;
    QString udpPacketRateText() const;
    QString udpFrameRateText() const;
    QString udpPacketAgeText() const;
    QString udpHeaderText() const;
    QString udpAssemblyText() const;
    QString udpLastFrameText() const;
    QString videoDecodeText() const
    {
        return videoDecodeText_;
    }

    void setVideoDecodeText(const QString &text);
    QString videoDecodeRateText() const
    {
        return videoDecodeRateText_;
    }

    void setVideoDecodeRateText(const QString &text);
    QString videoPresentationRateText() const
    {
        return videoPresentationRateText_;
    }

    void setVideoPresentationRateText(const QString &text);

    // UI 线程读取本机报告副本，未填项不创建键。状态码原样保留，模块适用性见 moduleRows。
    // currentLife 表示动态报告归属于当前存活期，不能用进度或血量推断是否已经复活。
    QVariantMap staticReading() const;
    QVariantMap dynamicReading() const;
    QVariantMap injuryReading() const;
    QVariantMap respawnReading() const;

    // 以下文本只读实收报文。零值正常显示，未提供的字段显示占位，身份和动态数据独立刷新。
    QString healthText() const;
    QString dynamicStatusText() const;
    QString dynamicSummary() const;
    QString robotIdentityText() const;
    QString staticSummary() const;

    // 仅按当前实收阶段展示。时间单位为秒，比分和结算字段不从其他报文推断。
    // UI 线程读取各主题副本。只对 available 为真的样本返回已填字段，秒数带符号。
    // totalEconomyObtained 为十进制字符串。机器人列表按 robotId、value 配对。
    QVariantMap gameReading() const;
    QVariantMap unitsReading() const;
    QVariantMap logisticsReading() const;
    QVariantMap mechanismReading() const;

    QString gameText() const;
    QString gameSummary() const;
    QString economyText() const;
    QString logisticsSummary() const;
    // 己敌按接收身份判定，固定 R、B 前哨不随席位交换。
    QString unitsSummary() const;
    QString mechanismStatusText() const;
    QString mechanismSummary() const;
    // UI 线程按增益类型字符串或 other 取样。reportedSeconds 是实报，estimatedSeconds 是本地估算。
    QVariantMap buffReadings() const;
    // 判罚只表明本连接收到通知。sequence 在清空时归零，不能用于判定实际处罚对象和次数。
    QVariantMap penaltyReading() const;
    QString penaltyStatusText() const;
    QString penaltySummary() const;

    // 分类摘要显示本局该类最近一次有效通知，不随五条历史滚动而清除。
    QString eliminationEventStatus() const;
    QString eliminationEventSummary() const;
    QString assemblyResultEventStatus() const;
    QString assemblyResultEventSummary() const;
    QString moduleInstalledEventStatus() const;
    QString moduleInstalledEventSummary() const;
    QString heavyBufferEventStatus() const;
    QString heavyBufferEventSummary() const;
    QString destroyedOutpostEventStatus() const;
    QString destroyedOutpostEventSummary() const;
    QString stoppedOutpostEventStatus() const;
    QString stoppedOutpostEventSummary() const;
    QString dartHitEventStatus() const;
    QString dartHitEventSummary() const;
    QString dartGateEventStatus() const;
    QString dartGateEventSummary() const;
    QString baseAttackedEventStatus() const;
    QString baseAttackedEventSummary() const;
    QString baseArmorEventStatus() const;
    QString baseArmorEventSummary() const;

    // 本局有效事件由旧到新。操作席另需当前身份有效且历史非空才展示。
    QString eventHistorySummary() const;
    // UI 线程读取有效通知的副本。byId 用编号字符串索引，history 从早到晚最多五条。
    // sequence 为本地接收次序，换局或身份清理后重新从 1 开始，不用于线上去重。
    QVariantMap eventReading() const;
    QString operatorEventHistory() const;
    QString outpostEventStatus() const;
    QString outpostEventSummary() const;
    QString baseEventStatus() const;
    QString baseEventSummary() const;
    // 步兵只读。底盘和发射选项按实收值显示，不适用的席位返回空表。
    QVariantMap performanceReading() const
    {
        return performanceReading_;
    }

    // 重装只读副本。total、step 均按秒显示，timeLimit 为按比赛时间计算的难度上限。
    // prerequisites 和 limits 分别按 1～4 级排列，不表示已获操作许可。
    QVariantMap techCoreReading() const
    {
        return techCoreReading_;
    }

    // UI 线程。action 为 start、confirm 或 cancel，difficulty 为本次级别 1～4。
    // 核实时保存 draftContext 和前次请求号（没有则 "0"）。verified 只取本次现场核实结果，
    // 四级确认另核实双核心协作。timeMs 仅重试或战亡取消时填实际失败或战亡的比赛已用毫秒。
    // 空串表示核对通过或已提交，非空为拒绝原因。提交须再核对，结果查 commandStates.assembly。
    Q_INVOKABLE QString checkAssemblyOrder(const QString &context, const QString &previousId, const QString &action,
                                           int difficulty, bool verified, bool cooperationVerified,
                                           const QString &timeMs) const;
    Q_INVOKABLE QString submitAssemblyOrder(const QString &context, const QString &previousId, const QString &action,
                                            int difficulty, bool verified, bool cooperationVerified,
                                            const QString &timeMs);

    // QML 线程使用核对开始时的 draftContext，仅本地保存。空串成功，否则返回拒绝原因。
    // elapsedMs 是比赛已用毫秒，最高已成功难度 0 仅限已核实尚未成功。首条填基准毫秒，续记留空。
    // techCoreReading.protectionReview.known 为真时才有确认时刻及余额，换局和失去身份后清除。
    Q_INVOKABLE QString recordAssemblyProtection(const QString &context, const QString &elapsedMs,
                                                int highestSuccess, bool assembling, bool zoneActive,
                                                const QString &baselineUsedMs);
    Q_INVOKABLE QString clearAssemblyProtection(const QString &context);

    // UI 线程传当前 draftContext 和两个现场核实的本局毫秒时刻。只核对时间，不发送操作。
    // retry、missingCard、withdrawal、dualCore 按起止时刻，pairedStep 传双方完成时刻和步骤 1～6。
    // 返回 error 或 state、text、intervalMs、exempt。非豁免步骤还有 limitMs、remainingMs。
    Q_INVOKABLE QVariantMap reviewAssemblyTiming(const QString &context, const QString &rule,
                                                const QString &firstMs, const QString &secondMs, int step) const;

    // UI 线程读取位置副本。步兵与重装取本机，指挥取己方哨兵。过期时不返回坐标。
    // 仅对最新拒收报文提供 rejection 和可选 rejectedRobotId，不改变有效值和时间。
    QVariantMap positionReading() const;

    // 指挥席只看己方哨兵，重装席只看本机。XYZ 为米，朝向为度，不随界面视角旋转。
    QString sentryPositionText() const;
    QString heavyPositionText() const;
    // 缺少同一次存活的热量或上限时返回空，不以低于上限推断发射许可。
    QString groundHeatText() const;
    QString operatorPenaltyNotice() const;
    // 指挥席读取本次姿态效果。身份失效、未收或过期时返回空串。
    QString sentryEffectText() const;
    // 按命令编号对照实收姿态，不将相符视为操作回执。
    QVariantMap sentryPostureChecks() const;

    // 指挥席 UI 线程填写目标姿态累计、同姿态强化累计及距上次生效的毫秒数，未知留空。
    // 返回 error 或已知的各项余量、overThreshold、text 与 blocked。未发现阻断仍须确认实际条件。
    Q_INVOKABLE QVariantMap reviewSentryTiming(int commandId, const QString &postureMs,
                                             const QString &poweredMs, const QString &sinceSwitchMs) const;
    // 使用同一份已核时长和 draftContext，提交语义同 sendSentryControl，不改变线上字段。
    Q_INVOKABLE QString sendSentryPosture(const QString &context, int commandId, const QString &verifiedMode,
                                         bool conditionsChecked, const QString &postureMs,
                                         const QString &poweredMs, const QString &sinceSwitchMs);

    // QML 线程，仅响应指挥手主动选择的 automatic 或 semiAutomatic。核对失败只返回 error。
    // 确认时原样传回 context、previousId 和 mode。失焦、换局或有新请求后重新核对。
    // 空串表示已提交，非空为拒绝原因。请求见 commandStates.sentryMode，实收独立查看。
    Q_INVOKABLE QVariantMap reviewSentryMode(const QString &mode) const;
    Q_INVOKABLE QString selectSentryMode(const QString &context, const QString &previousId, const QString &mode);

    // 时段、姿态和 modeReport 分别来自比赛阶段、姿态同步和方式同步，三者独立。
    QVariantMap sentryReading() const
    {
        return sentryReading_;
    }

    QVariantList sentryCommands() const;
    // 按十进制指令号查最近一次提交，缺失的结果码不填零。
    QVariantMap sentryCommandStates() const;
    // QML 线程按当前方式试算干预。baseCoins 为现场原价文本，非手填项传空。
    // 金额为整金币。error 非空禁止提交。输入、计价、会话或本机请求变化需重新核对。
    Q_INVOKABLE QVariantMap reviewSentryControl(int commandId, const QString &verifiedMode,
                                                const QString &baseCoins) const;
    // 仅当次确认后调用。方式 automatic/semiAutomatic，原价为不含附加费的金币文本。
    // 返回非空表示本地拒绝，空串表示已提交。确认信息不写入协议。
    Q_INVOKABLE QString sendSentryControl(const QString &context, int commandId, const QString &verifiedMode,
                                          const QString &baseCoins, bool conditionsChecked);
    QString sentryStockText() const;
    QString baseDefenseText() const;
    // 费用以金币计。自动与半自动分别报价，余额取当前有效后勤同步。
    QString sentrySurcharge() const
    {
        return sentrySurcharge_;
    }

    QString sentryHealTotal() const
    {
        return sentryHealTotal_;
    }

    QVariantMap sentryAmmoTotals() const;
    // 指挥席只展示累计产生的机会、实收目标和门态。无法确定剩余次数时保持未知。
    QVariantMap dartReading() const
    {
        return dartReading_;
    }

    QStringList dartTargets() const;
    QString dartNotices() const;
    QString dartLimitsText() const
    {
        return dartLimitsText_;
    }

    // target 是协议编号 1～5。返回改选条件或无法判读的原因，不发请求。
    Q_INVOKABLE QString checkDartTarget(int target) const;
    // QML 线程用现场目标编号、完全开闸时的比赛已过秒数和余镖枚数试核。非空给出阻断原因。
    // 不发送也不保留资格，比赛时钟或表单变化后重新读取。
    Q_INVOKABLE QString reviewDartLaunch(int target, const QString &openedAtSeconds,
                                         const QString &remainingDarts) const;
    // 在 QML 线程点击确认时提交。previousId 为核实时的发射请求号，首次用 "0"。
    // openedAtSeconds 为完全开闸时的比赛已过秒数。核实值只用一次，拒绝时返回原因。
    Q_INVOKABLE QString confirmDartLaunch(const QString &context, const QString &previousId, int target,
                                          const QString &openedAtSeconds, const QString &remainingDarts,
                                          bool confirmed);
    // QML 线程提交试选时保存的 draftContext 和目标编号。空串表示已提交，否则显示拒绝原因。
    Q_INVOKABLE QString selectDartTarget(const QString &context, int target);
    // 仅供选择核对入口，返回 select、retarget 或空串。操作仍须在会话中再次核实。
    Q_INVOKABLE QString dartTargetAction(int target) const;
    // QML 线程上交当次现场核实值，时刻用比赛已过秒数。空串表示已提交，否则显示原因。
    Q_INVOKABLE QString retargetDartAfterHit(const QString &context, int target, const QString &openedAtSeconds,
                                             bool verifiedOutpostHit, bool verifiedUnused);
    // 只用本次从官方端核实的剩余次数和冷却结论。空串表示提交成功，执行情况看后续同步。
    Q_INVOKABLE QString openDartGate(const QString &context, int target, int remaining, bool cooldownClear);
    // 结果按收到顺序倒排列出，缺失的字段和明确的 0 分开显示。
    QVariantMap sentryResultReading() const
    {
        return sentryResultReading_;
    }

    // 灯臂数以个计，平均成绩以环计。仅 validScore 为真时成绩有效。
    QVariantMap runeReading() const
    {
        return runeReading_;
    }

    QString runeEventStatus() const;
    QString runeEventSummary() const;
    QString runeResultEventStatus() const;
    QString runeResultEventSummary() const;
    QString injuryStatusText() const;
    QString injurySummary() const;
    QString respawnStatusText() const;
    QString respawnSummary() const;
    QString respawnLife() const;
    // 当前进度除以总进度，保留超过 1 的实收比例。缺少进度、总数为零或数据过期时返回 -1。
    double respawnProgressRatio() const;
    QString moduleStatusText() const;
    QString moduleSummary() const;
    // 每行保留原字段名、值、适用性和显示状态。身份未知时 applicable 为空。
    QVariantList moduleRows() const
    {
        return moduleRows_;
    }

    // 界面只关心主题、收到与否和过期状态。高频报文单独刷新收到时间时保留这些行。
    QVariantList visibleTopicRows() const
    {
        return visibleTopicRows_;
    }

    // 只描述 data 字段的字节数，保留未提供、显式空块和过期状态的区别。
    QString customByteSummary() const;
    // UI 线程按需读取，每包及失效时通知。available 时检查 hasData，再取 data 的二进制副本。
    // dataBytes 不含协议开销。上一次返回值不会随换局清零，调用方须随通知丢弃。
    QVariantMap customByteReading() const;

    // UI 线程取步兵增益副本。type、levelValue 为原值，三个 Seconds 字段分别为最大、上报和估算秒数。
    // 过期保留上次读数并标 stale，身份失效或换局清空。
    QVariantList buffRows() const
    {
        return buffRows_;
    }

    // 诊断每次读取最新样本。receivedAtMs 为本次会话单调时钟毫秒，received 为真时才有意义。
    QVariantList topicStates() const;
    // UI 线程读取独立列表。id、label、state、reason、text 分别为行键、标签、状态码、依据和显示文字。
    // 仅反映本机接收，变化由 selfCheckChanged 通知，不能作为席位或控制授权。
    QVariantList selfCheckRows() const
    {
        return selfCheckRows_;
    }

    QString selfCheckSummary() const;
    // UI 线程接收状态副本，解码出帧与当前视频控件首次收到新帧分别计时。
    void setVideoReceiveHealth(const video::VideoReceiveHealth &health);
    // UI 线程按需采样，不写文件。available 表示此席已接入采样，收流与交付须分别看各段状态。
    // 调用方持有返回副本。底层对象销毁前须解除回调或使用弱引用。
    void setVideoReader(std::function<QVariantMap()> read);
    Q_INVOKABLE QVariantMap videoReading() const;

    // 返回 UI 线程当前读数的独立副本，含逐主题接收时间。不会触发诊断文件写入。
    Q_INVOKABLE QVariantMap basicEvidence() const;

    Q_INVOKABLE void start();
    Q_INVOKABLE void stop();
    // 仅限联网工作台的 GUI 线程。同步停发、断开，随后由应用释放本模型并显示选机页。
    // 调用方须在 reselectionRequested 后丢弃模型及其关联的输入、画面和草稿。
    Q_INVOKABLE void disconnectAndReselect();
    Q_INVOKABLE void requestBusinessAction();
    // 旧工具仅在停止后保存，结果由 configFeedbackChanged 通知。正式和模拟工作台均拒绝原地改号。
    Q_INVOKABLE void saveInfantryConfig(int robotId);
    // 写入中忽略重复点击。用 snapshotSaveChanged 读取进度和最终反馈。
    Q_INVOKABLE void saveDiagnosticSnapshot();
    // 同一 UI 线程启动一次短段，与单次快照共用忙状态和反馈。停止数据源时取消采样。
    Q_INVOKABLE void saveLinkSeries();

signals:
    void reselectionRequested();
    void stateChanged();
    void sessionReadingChanged();
    void sessionNoticesChanged();
    void snapshotChanged();
    void basicStateChanged();
    void eventReadingChanged();
    void penaltyReadingChanged();
    void customByteSummaryChanged();
    void customByteReadingChanged();
    void fieldViewChanged();
    void fieldRadarChanged();
    void fieldMapClickChanged();
    void fieldPathChanged();
    void fieldPathPointsChanged();
    void fieldPositionChanged();
    void buffRowsChanged();
    void performanceReadingChanged();
    void techCoreReadingChanged();
    void sentryReadingChanged();
    void sentrySurchargeChanged();
    void dartReadingChanged();
    void dartLimitsChanged();
    void sentryResultReadingChanged();
    void runeReadingChanged();
    void topicStatesChanged();
    void visibleTopicRowsChanged();
    void moduleRowsChanged();
    void diagnosticChanged();
    void udpChanged();
    void udpPacketAgeChanged();
    void videoDecodeChanged();
    void videoDecodeRateChanged();
    void videoPresentationRateChanged();
    void logWriteErrorChanged();
    void identityChanged();
    void heavyControlChanged();
    void commandsChanged();
    void heavyBalanceChanged();
    void respawnOfferChanged();
    void freeRespawnChanged();
    void paidRespawnChanged();
    void remoteAmmoChanged();
    void remoteHealChanged();
    void actionFeedbackChanged();
    void draftContextChanged();
    void personalConfigPathChanged();
    void configFeedbackChanged();
    void snapshotSaveChanged();
    void selfCheckChanged();
    void videoLogisticsChanged();

private:
    void beginDiagnosticSave(bool series);
    void appendEventEvidence(QVariantMap &evidence) const;
    void bindSessionSignals();
    void bindSeatReadings();
    void bindSelfCheck();
    void bindOperatorState();
    void refreshDraftContext();
    void refreshHeavyControl();
    void refreshPerformanceReading();
    QString seatIdentityIssue() const;
    void refreshTechCoreReading();
    QVariantMap assemblyProtectionReview() const;
    void refreshSentryReading();
    void refreshSentryQuotes();
    void refreshDartReading();
    void refreshSentryResultReading();
    void refreshRuneReading();
    QVariantList buildSelfCheckRows() const;
    QString currentVideoLogistics() const;
    void appendVideoChecks(QVariantList &rows) const;
    static QString positionDiagnostic(const domain::PositionReading &reading);
    static QVariantMap fieldPositionReadout(const domain::PositionReading &reading);
    FieldView resolvedFieldView() const;
    void refreshFieldView();
    void refreshBuffRows();
    void refreshOverviewRows();
    enum class TopicDetail { Overview, Diagnostics };
    QVariantList buildTopicRows(TopicDetail detail) const;
    QVariantList buildModuleRows() const;
    void refreshSessionReading();
    QVariantList buildSessionNotices() const;
    void refreshSessionNotices();
    void refreshSelfCheck();
    application::ClientSession &session_;
    QVariantMap sessionReading_;
    QVariantList sessionNotices_;
    QVariantMap performanceReading_;
    QVariantMap techCoreReading_;
    QVariantMap sentryReading_;
    QString sentrySurcharge_;
    QString sentryHealTotal_;
    QVariantMap dartReading_;
    QString dartLimitsText_;
    QVariantMap sentryResultReading_;
    QVariantMap runeReading_;
    std::optional<domain::RunMode> mode_;
    const bool operatorVideoEnabled_;
    QString draftContext_;
    QString heavyControlText_;
    bool canSendHeavyControl_ = false;
    QString heavyBalance_;
    QVariantMap respawnOffer_;
    QString freeRespawnText_;
    QString paidRespawnText_;
    QString remoteAmmoText_;
    QString remoteHealText_;
    void refreshHeavyResources();
    QString startupError_;
    QString logPath_;
    QString logWriteError_;
    std::function<void()> saveSnapshot_;
    std::function<void()> saveSeries_;
    std::function<QVariantMap()> readVideo_;
    bool snapshotSaving_ = false;
    bool savingSeries_ = false;
    bool snapshotSaveFailed_ = false;
    QString snapshotSaveFeedback_;
    QString personalConfigPath_;
    std::function<QString(int)> saveConfig_;
    QString configFeedback_;
    video::UdpVideoStatus udpStatus_;
    video::VideoReceiveHealth videoReceiveHealth_;
    FieldView fieldView_ = FieldWaiting;
    QVariantList fieldRadar_;
    QVariantMap fieldMapClick_;
    QVariantMap fieldPath_;
    QList<QPointF> fieldPathPoints_; // 米制起点在前，其后按报文顺序保留全部路径点。
    QVariantMap fieldPosition_;
    QVariantList buffRows_;
    QVariantList moduleRows_;
    QVariantList visibleTopicRows_;
    QString videoLogisticsText_;
    QVariantList selfCheckRows_;
    QTimer udpPacketAgeRefresh_;
    QString videoDecodeText_;
    QString videoDecodeRateText_;
    QString videoPresentationRateText_;
};

} // namespace rm27::presentation
