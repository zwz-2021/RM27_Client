#pragma once

#include "CommandStatus.h"
#include "HeavyControlInput.h"
#include "MapClickInterval.h"
#include "IDataSource.h"
#include "SampleFreshness.h"
#include "domain/AssemblyOrders.h"
#include "domain/BaseLogistics.h"
#include "domain/DartConditions.h"
#include "domain/HeavyResources.h"
#include "domain/MapClickCmd.h"
#include "domain/MatchClock.h"
#include "domain/OperationGrants.h"
#include "domain/PositionAccess.h"
#include "domain/SentryIntervention.h"
#include "domain/ShotHeat.h"

#include <QElapsedTimer>
#include <QTimer>

#include <chrono>
#include <functional>
#include <map>
#include <variant>
#include <vector>

namespace rm27::protocol {
struct EncodeResult;
}

namespace rm27::application {

// 只判定本机输入的比赛前提，任何阶段都不能单独授予发送权限。
enum class HeavyControlState {
    SeatDenied, Stopped, WaitingForConnection,
    MissingIdentity, ExpiredIdentity, MissingGame, ExpiredGame,
    MissingStage, UnknownStage, BeforeMatch, Preparation, SelfCheck, Countdown, Settlement,
    MissingRound, MissingPause, Paused, MatchInProgress
};

// 由所属线程启停和读取。数据源由应用入口持有，生命周期须长于会话。
// 返回的状态引用只适合当前同步读取，跨通知或跨线程使用时先复制。
class ClientSession : public QObject {
    Q_OBJECT

public:
    explicit ClientSession(IDataSource &source, QObject *parent = nullptr);
    ~ClientSession() override;

    // 只有停止后才能更换配置身份。连接中断等待重试时仍属活动会话。
    void configureIdentity(int robotId, const QString &sourceDescription,
                           domain::OperatorSeat seat = domain::OperatorSeat::Unspecified);
    // 仅在停止时复制身份与许可。文件登记由应用传入同线程、无副作用的版本核对函数。
    // 返回 false 后本次会话不再接受任何操作。单独调用 configureIdentity 清空许可。
    void configureAccess(int robotId, const QString &sourceDescription, domain::OperatorSeat seat,
                         const domain::OperationGrants &permissions, std::function<bool()> permissionCheck = {});
    bool hasOperationGrant(domain::Operation action) const
    {
        return permissions_.allows(action, seat_, robotId_);
    }

    // 空串表示通过连接、身份、本机清单与发送入口检查。发送前仍需检查具体动作的业务条件。
    QString operationAccessError(domain::Operation action) const;

    void start();
    void stop();
    // 换机前在会话线程调用。永久停用本实例，阻止排队中的启动、改号或发令再次生效。
    void retire();
    bool retired() const { return retired_; }

    // 仅会话线程使用。未确认、未订阅和已断开的主题都没有可用 QoS。
    SubscriptionReply subscriptionReply(const QString &topic) const
    {
        return subscriptionReplies_.value(topic);
    }

    // 仅会话线程读取。按本次订阅回执判断，连接可用时也可能有部分 Topic 被拒。
    bool hasDeniedSubscriptions() const;

    domain::ConnectionState connectionState() const
    {
        return connectionState_;
    }

    const QString &connectionDetail() const
    {
        return connectionDetail_;
    }

    const domain::ClientSnapshot &snapshot() const
    {
        return snapshot_;
    }

    bool hasSnapshot() const
    {
        return hasSnapshot_;
    }

    bool active() const
    {
        return active_;
    }

    const domain::BasicState &basicState() const
    {
        return basicState_;
    }

    // 会话线程读取最近动态数据的生命归属。时效仍以 robotDynamic 样本为准。
    bool hasCurrentLifeDynamic() const;

    const std::optional<domain::RobotStaticData> &rejectedRobotStatic() const
    {
        return rejectedRobotStatic_;
    }

    // 拒绝原因可能是报文没有编号。仅在明确包含编号时报告错配。
    bool identityRejected() const
    {
        return rejectedRobotStatic_.has_value();
    }

    std::optional<std::uint32_t> rejectedRobotId() const
    {
        return rejectedRobotStatic_ ? rejectedRobotStatic_->robot_id : std::nullopt;
    }

    int robotId() const
    {
        return robotId_;
    }

    domain::OperatorSeat seat() const
    {
        return seat_;
    }

    const QString &actionFeedback() const
    {
        return actionFeedback_;
    }

    QString diagnostic() const
    {
        return diagnostic_;
    }

    QString sourceDescription() const
    {
        return sourceDescription_;
    }

    // 这里只判断配置对应的接收范围。数据可用性另看订阅、实收身份和各样本时效。
    bool receivesOwnPosition() const
    {
        return domain::receivesOwnPosition(seat_, robotId_);
    }

    bool receivesPathPlan() const
    {
        return domain::receivesPathPlan(seat_, robotId_);
    }

    bool receivesMapClick() const
    {
        return domain::receivesMapClick(seat_, robotId_);
    }

    bool receivesRadar() const
    {
        return domain::receivesRadar(seat_, robotId_);
    }

    bool receivesTechCoreMotionState() const
    {
        return domain::receivesTechCoreMotionState(seat_, robotId_);
    }

    bool receivesPerformanceSelection() const
    {
        return domain::receivesPerformanceSelection(seat_, robotId_);
    }

    bool receivesSentryPosition() const
    {
        return domain::receivesSentryPosition(seat_, robotId_);
    }

    bool receivesSentryStatus() const
    {
        return domain::receivesSentryStatus(seat_, robotId_);
    }

    bool receivesSentryCtrlResult() const
    {
        return domain::receivesSentryCtrlResult(seat_, robotId_);
    }

    bool receivesDartStatus() const
    {
        return domain::receivesDartStatus(seat_, robotId_);
    }

    bool receivesRuneStatus() const
    {
        return domain::receivesRuneStatus(seat_, robotId_);
    }

    // 在会话线程按查询时刻返回独立副本。断线、身份无效或席位不适用时返回空。
    // 地面热量需要同一次生命的新鲜动态值和静态上限。基地补给只依赖己方基地血量。
    std::optional<domain::ShotHeat> groundHeat() const;
    std::optional<domain::BaseLogistics> baseLogistics() const;
    // 重装的金币、复活和动态信息逐项保留未知与过期，不以估价替代服务器报价。
    std::optional<domain::HeavyResources> heavyResources() const;

    // 会话线程同步调用，订单只借用到返回。核对不占额度，提交时按最新读数重验。
    // 非空返回拒绝原因，空串表示本次检查通过或已提交，到账仍看实收发弹量。
    // Method::Remote 只允许 RemoteAmmo::roundsFor 给出的发数，无须填场地，仍须核实全队额度。
    QString checkAmmoExchange(quint64 generation, const domain::AmmoOrder &order) const;
    QString exchangeAmmo(quint64 generation, const domain::AmmoOrder &order);

    // 会话线程。免费时不传报价，立即复活须传操作手确认的实收整金币（可为零）。
    // 空串表示提交成功，仍须等本机静态状态从战亡转为存活。
    QString requestRespawn(quint64 generation, domain::Operation action,
                           std::optional<quint32> confirmedCoins);

    // UI 线程按表 5-7 重算费用并核对本次确认的金币数，空串仅表示已提交。
    // 默认请求 60%，实际回血量受生效时的基地和上限影响，结果查 commandStatus(RemoteHeal)。
    QString checkRemoteHeal(quint64 generation, quint32 confirmedCoins) const;
    QString requestRemoteHeal(quint64 generation, quint32 confirmedCoins);

    // 会话线程调用。只记录已核实的装配区时间，不发操作、不覆盖裁判读数或授予权限。
    // 返回本局最后的核对副本。失去重装身份、断线或换局清除，缺少新鲜局号时暂不可读。
    std::optional<domain::AssemblyProtection> assemblyProtection() const;
    // generation 取自本次核对开始时的 draftGeneration()。首条必填已用毫秒，后续只传状态变化。
    // 空串表示本地记录成功，非空为原因。遗漏区间或裁判更正后先清除，再恢复已知累计值。
    QString recordAssemblyProtection(quint64 generation, domain::AssemblyObservation at,
                                     std::optional<qint64> baselineUsedMs = std::nullopt);
    QString clearAssemblyProtection(quint64 generation);

    using AssemblyProgress = domain::AssemblyProgress;
    using AssemblyPrerequisites = AssemblyProgress::Prerequisites;
    // 表 5-11 只给出当前可选难度上限（1～4），不授予装配权限。
    std::optional<unsigned> assemblyDifficultyTimeLimit() const;
    std::optional<AssemblyProgress> assemblyProgress() const;
    std::optional<AssemblyPrerequisites> assemblyPrerequisites() const;
    // targetDifficulty 为 1～4，超范围或缺少必要的成功记录时前置状态为 Unknown。
    std::optional<domain::AssemblyPrerequisite> assemblyPrerequisite(std::uint32_t targetDifficulty) const;

    // 只读检查一档（1～4）的已知限制。输入借用同一次刷新中的读数，空串仍需现场核实和发送前复核。
    static QString assemblyLevelRestriction(unsigned level, const AssemblyProgress &progress,
                                            const domain::TechCoreMotionStateSync *core);

    // 会话线程同步核对。previousRequestId 取自核对开始时的 commandStatus(Assembly)，首笔传 0。
    // 仅在操作手确认 1～4 级和现场条件后提交。空串为通过或已提交，非空为拒绝原因。
    QString checkAssemblyStart(quint64 generation, quint64 previousRequestId,
                               const domain::AssemblyStart &order) const;
    QString startAssembly(quint64 generation, quint64 previousRequestId, const domain::AssemblyStart &order);
    // 同上。中途接入须人工核实当次难度。重试只接受已核实的失败时刻，单位为比赛已用毫秒。
    QString checkAssemblyConfirmation(quint64 generation, quint64 previousRequestId,
                                      const domain::AssemblyConfirmation &order) const;
    QString confirmAssembly(quint64 generation, quint64 previousRequestId,
                            const domain::AssemblyConfirmation &order);
    // 取消沿用本次难度。战亡时必须重新核实回收条件和战亡时刻，满 15 秒不提交。
    QString checkAssemblyCancellation(quint64 generation, quint64 previousRequestId,
                                      const domain::AssemblyCancellation &order) const;
    QString cancelAssembly(quint64 generation, quint64 previousRequestId,
                           const domain::AssemblyCancellation &order);
    // 仅返回本席上次提交的副本，不代表已生效。身份失效、换局或断线后不可沿用。
    std::optional<domain::AssemblyRequest> lastAssemblyRequest() const;

    // 指挥席在会话线程查询。时段和条件独立判读，失去有效身份时返回未知或空，不代表授权。
    domain::SentrySelectionWindow sentrySelectionWindow() const;
    // 界面按当前草稿代次查询能否开始选择。空串表示可选，提交时仍需复核。
    QString sentryModeSelectionError(quint64 generation) const;
    // 会话线程。仅空中编号 6/106 的指挥手主动选择后调用。首笔 previousRequestId 为 0，
    // 后续用核对时 commandStatus(SentryMode) 的请求号。空串为通过或已提交，非空为拒绝原因。
    QString checkSentryMode(quint64 generation, quint64 previousRequestId, domain::SentryControlMode mode) const;
    QString selectSentryMode(quint64 generation, quint64 previousRequestId, domain::SentryControlMode mode);
    // 只读最近一次本机提交。未提交、失去身份、断线或换局返回 Unverified，不是实际控制方式。
    domain::SentryControlMode requestedSentryMode() const;
    // 会话线程按值读取指挥席字段 3。三秒到期或身份失效后不返回旧码，实收不证明本机生效。
    domain::SentryModeReport sentryModeReport() const;
    std::optional<domain::SentryIntervention> sentryIntervention() const;
    // 会话线程。空串只表示当局允许核对干预，具体费用、姿态与冷却在提交时再查。
    QString sentryInterventionError(quint64 generation) const;
    // 会话线程查询本机发送间隔。false 仍需另核官方的姿态切换生效时刻。
    bool sentryPostureRequestCoolingDown() const;
    // 会话线程预检与最终提交共用同一套条件。空串只表示当前可继续，不保留资格或费用。
    QString checkSentryControl(quint64 generation, const domain::SentryOrder &order) const;
    // 当次核对的方式不得与本局有效同步冲突。返回空串表示已提交，同号反馈仍需核对来源。
    QString sendSentryControl(quint64 generation, const domain::SentryOrder &order);
    // 返回按比赛时间已产生的开闸次数（0～2），无法由此得出剩余次数。
    std::optional<unsigned> dartOpportunitiesGenerated() const;
    // target 为协议目标编号 1～5。非法编号或缺少当前同步时返回 Unknown。
    domain::DartTargetChange dartTargetChange(std::uint32_t target) const;
    domain::DartLimits dartLimits() const;
    // 仅限会话线程。按飞镖操作检查许可、局次、阶段和共用的待回执请求；空串仍需核实目标与现场条件。
    QString dartPrerequisiteError(domain::Operation action, quint64 generation) const;
    // 在会话线程按当前输入代次申请选目标。空串仅表示已提交，目标以周期实收为准。
    QString selectDartTarget(quint64 generation, quint32 target);
    // 仅在本次开启期间核实前哨命中后改选。核实时刻以比赛已过秒数计，拒绝返回原因。
    QString retargetDartAfterHit(quint64 generation, const domain::DartRetargetOrder &order);
    // 每次提交需重新从官方端核对机会和冷却。返回值与 selectDartTarget 相同，不推定扣次成功。
    QString openDartGate(quint64 generation, const domain::DartGateOrder &order);
    // 会话线程按当前实收条件检查单次确认。空串仅表示暂可提交，不占用发射窗。
    QString checkDartLaunch(quint64 generation, quint64 previousLaunchId, const domain::DartLaunchOrder &order) const;
    // 上次发射请求号取自开始核对时的 commandStatus，无记录传 0。已用确认不可重放。
    // 仅在会话线程提交，空串只说明已提交。协议不含执行回执，必须另核实际结果。
    QString confirmDartLaunch(quint64 generation, quint64 previousLaunchId, const domain::DartLaunchOrder &order);

    // 只读当前控制前提，不缓存授权。正式发送前还要复核焦点、输入和连接。
    HeavyControlState heavyControlState() const;
    // 会话线程同步交付一份已确认的原字节。返回空串仅表示传输层接受，不能立即提交则丢弃。
    // generation 来自当前草稿。外部输入启用时不允许手动抢占。
    QString sendHeavyControlOnce(quint64 generation, const QByteArray &data);
    // 会话线程借用输入对象，生命周期与本会话相同。
    HeavyControlInput &heavyControlInput()
    {
        return heavyControlInput_;
    }
    // 无参数入口仅检查通用前提，未指定动作时返回 false，原因写入 actionFeedback。
    bool requestBusinessAction();
    // 草稿随失焦、换席、换局、暂停状态变化、进出五秒倒计时和身份失效而作废。代次为零时不可用，非零也不代表授权。
    quint64 draftGeneration() const;
    void discardOperatorDrafts();
    // 在会话线程按输入顺序核对十进制编号。返回独立的请求副本或首个失败原因，未发布。
    using MapDraft = std::variant<domain::MapClickCmd, QString>;
    MapDraft checkMapDraft(quint64 generation, domain::MapClickCmd draft,
                           const std::vector<std::uint32_t> &recipients) const;
    // 核对本席授权、身份与阶段。空串表示可继续核对具体标记，不消耗发送间隔。
    QString mapClickPrerequisiteError(quint64 generation) const;
    // 对 checkMapDraft 成功返回的副本检查实际投递对象，去掉非当前模式字段。非空表示拒绝。
    static QString prepareMapClick(domain::MapClickCmd &mark);

    // 使用当前草稿代次和场地米值。空串表示提交成功，失败不排队，需人工重新确认。
    QString sendMapClick(quint64 generation, domain::MapClickCmd draft,
                         const std::vector<std::uint32_t> &recipients);
    // 会话线程取实际已交接的最近一份标记。与 commandStatus(MapClick) 一起失效，不从下行补字段。
    std::optional<domain::MapClickCmd> lastMapClickRequest() const;

    // 会话线程取最近一次已提交操作的值副本。换身份、换局、重连后返回空闲状态。
    CommandStatus commandStatus(domain::Operation action,
                                std::optional<quint32> commandId = std::nullopt) const;

signals:
    void commandsChanged();
    // 同线程报告本次控制字节的提交结果。空错误仅表示交给传输层，数据引用在回调期间有效。
    void heavyControlSubmitted(const QString &error, const QByteArray &data);
    void stateChanged();
    void subscriptionsChanged();
    void snapshotChanged();
    void basicStateChanged();
    void operatorDraftsDiscarded();
    // 高频字节块单独通知，避免刷新整个工作台。
    void customByteBlockChanged();
    void diagnosticChanged();
    void identityChanged();
    void actionFeedbackChanged();

private:
    static quint64 nextLocalId();
    void refreshPermissions();
    QString submitOperation(domain::Operation action, const protocol::EncodeResult &packet,
                            quint64 requestId = 0);
    QString commandPrerequisiteError(domain::Operation action, quint64 generation) const;
    QString assemblyPrerequisiteError(quint64 generation, quint64 previousRequestId,
                                      domain::AssemblyAction operation) const;
    QString assemblyDifficultyError(unsigned difficulty) const;
    void observeAssemblyCore(const domain::TechCoreMotionStateSync &core, qint64 receivedAtMs);
    QString submitAssembly(domain::AssemblyRequest request);
    QString submitCommand(domain::Operation action, const protocol::EncodeResult &packet,
                          quint32 commandId = 0);
    void finishCommandTransport(domain::Operation action, const CommandStatus &command);
    void acceptCommandReceipt(quint64 requestId, const QString &error);
    void expireCommands(qint64 nowMs);
    void stopHealOnDeath(qint64 receivedAtMs);
    void clearCommands();
    void notifyCommands();
    CommandStatus *pendingObservation(domain::Operation action, qint64 receivedAtMs, quint32 commandId);
    void markResultUnknown(domain::Operation action, qint64 receivedAtMs, const QString &reason);
    void observeCommand(domain::Operation action, qint64 receivedAtMs, const QString &detail,
                        quint32 commandId = 0, std::optional<quint32> resultCode = std::nullopt);
    void observeSentryMode(qint64 receivedAtMs);
    void observeSentryResult(const domain::SentryCtrlResult &result, qint64 receivedAtMs);
    QString submitDartTarget(quint32 target);
    void observeDartStatus(const domain::DartSelectTargetStatusSync &report, qint64 receivedAtMs);
    void finishMapClickInterval();
    void observeMapClick(const domain::MapClickInfo &report, qint64 receivedAtMs);
    void submitHeavyControl(const QByteArray &data);
    void acceptConnectionState(domain::ConnectionState state, const QString &detail);
    void acceptSnapshot(const domain::ClientSnapshot &snapshot);
    bool hasCurrentExchangeBuff() const;
    bool awaitingAmmo() const;
    void observeAmmo(const domain::RobotDynamicData &report, qint64 receivedAtMs);
    quint64 clearSessionData();
    void notifySampleChanges(quint64 generation, bool readingsChanged, bool blockUpdated = false);
    void acceptEvent(const domain::EventData &event, qint64 receivedAtMs);
    void clearEventDiagnostic();
    void acceptBasicMessage(const domain::BasicMessage &message, qint64 ageMs);

    // 同一次分发只读取一次单调时钟。收到时间已扣除排队延迟，可能早于会话计时起点。
    struct Reception {
        quint64 generation;
        qint64 nowMs;
        qint64 receivedAtMs;
        bool identityReady;
        bool readingsChanged;

        bool expired(qint64 timeoutMs) const
        {
            return sampleExpired(receivedAtMs, nowMs, timeoutMs);
        }
    };

    // 合并本次收包变化和此前到期的读数，换连接后丢弃通知。
    void finishReading(const Reception &reception, bool changed);
    // 返回 true 表示属于这组报文，包含因席位或数据无效而跳过更新的情况。
    bool dispatchSeatMessage(const domain::BasicMessage &message, const Reception &reception);
    bool acceptRune(const domain::RuneStatusSync &report, const Reception &reception);
    Reception prepareReception(qint64 ageMs);
    bool updateBasicReading(const domain::BasicMessage &message, const Reception &reception);
    void updatePeriodicReading(const domain::BasicMessage &message, const Reception &reception);
    bool acceptDynamic(const domain::RobotDynamicData &report, const Reception &reception);
    bool acceptRadar(const domain::RadarInfoToClient &report, const Reception &reception);
    bool acceptMapClick(const domain::MapClickInfo &report, const Reception &reception);
    bool acceptPath(const domain::RobotPathPlanInfo &report, const Reception &reception);
    bool acceptPosition(const domain::RobotPosition &report, const Reception &reception);
    bool acceptBuff(const domain::Buff &buff, const Reception &reception);
    void acceptByteBlock(const domain::CustomByteBlock &block, const Reception &reception);
    void acceptIdentity(const domain::RobotStaticData &robot, bool previousReady,
                        qint64 receivedAtMs, qint64 nowMs);
    void rejectIdentity(const domain::RobotStaticData &robot);
    void observeLife(const domain::RobotStaticData &robot, qint64 receivedAtMs);
    void clearAttributedReadings();
    void acceptGame(const domain::GameData &game, qint64 receivedAtMs, qint64 nowMs);
    void updateDraftWindow(const domain::GameData &game, bool roundChanged);
    void clearPreviousRound();
    std::optional<qint64> confirmedReadTimeMs() const;
    const domain::GameData *freshGameForIdentity() const;
    void refreshFreshness();
    void setDiagnostic(const QString &detail);
    // 返回空串仅表示通用前提满足，各动作另查权限。
    QString businessActionPrerequisiteError() const;
    void setActionFeedback(const QString &detail);

    IDataSource &source_;
    HeavyControlInput heavyControlInput_{*this};
    MapClickInterval mapClickInterval_{MapClickSource::Gunner};
    using CommandKey = std::pair<domain::Operation, quint32>;
    using CommandClock = std::chrono::steady_clock;
    std::map<CommandKey, CommandStatus> commands_;
    // 按协议主题共享频率预算。重连接续计时，不使用可被系统校时改变的墙钟。
    std::map<QString, CommandClock::time_point> lastSubmission_;
    std::optional<CommandClock::time_point> lastPostureRequest_;
    std::optional<std::int32_t> lastDartRetargetSeconds_; // 本局提交改选时的比赛已过秒数
    std::optional<domain::MapClickCmd> lastMapClick_;
    std::optional<domain::AssemblyRequest> lastAssembly_;
    std::optional<quint32> lastAssemblyConfirmMs_; // 提交时比赛已用毫秒，只作失败时间的下界。
    domain::SentryControlMode requestedSentryMode_ = domain::SentryControlMode::Unverified;
    SubscriptionReplies subscriptionReplies_;
    domain::ConnectionState connectionState_ = domain::ConnectionState::Disconnected;
    QString connectionDetail_ = QStringLiteral("数据源尚未启动。");
    domain::ClientSnapshot snapshot_;
    bool hasSnapshot_ = false;
    bool active_ = false;
    bool retired_ = false;
    bool announcedByteBlock_ = false;
    quint64 dataGeneration_ = 0;
    quint64 draftGeneration_ = 0;
    // 窗口失焦只作废输入，不能重置热量或远程补给读数。
    quint64 lifeGeneration_ = 0;
    quint64 dynamicLifeGeneration_ = 0;
    quint64 exchangeBuffLife_ = 0;
    struct PendingAmmo {
        domain::Operation action;
        quint64 life;
        quint32 previousRounds;
        quint32 requestedRounds;
    };
    std::optional<PendingAmmo> pendingAmmo_;
    domain::BasicState basicState_;
    std::optional<std::uint32_t> lastKnownRound_;
    bool inControlCountdown_ = false;
    bool staticFromCurrentRound_ = false;
    bool observedDead_ = false;
    std::optional<domain::RobotStaticData> rejectedRobotStatic_;
    int robotId_ = 1;
    domain::OperationGrants permissions_;
    std::function<bool()> permissionCheck_;
    bool permissionsExpired_ = false;
    domain::OperatorSeat seat_ = domain::OperatorSeat::Unspecified;
    QString actionFeedback_;
    QString sourceDescription_;
    QString diagnostic_;
    QElapsedTimer receiveClock_;
    QTimer freshnessTimer_;
};

} // namespace rm27::application
