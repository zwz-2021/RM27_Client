#include "ClientViewModel.h"
#include "domain/VideoAccess.h"
#include "domain/SentryEffect.h"
#include "domain/BaseDefense.h"

#include <QStringList>
#include <algorithm>
#include <charconv>
#include <type_traits>
#include <utility>

namespace rm27::presentation {

void ClientViewModel::setDiagnosticSnapshotSaver(std::function<void()> save)
{
    saveSnapshot_ = std::move(save);
}

void ClientViewModel::saveDiagnosticSnapshot()
{
    if (snapshotSaving_) return;
    if (!saveSnapshot_) {
        finishDiagnosticSnapshotSave(false, QStringLiteral("诊断保存入口不可用。"));
        return;
    }
    snapshotSaving_ = true;
    snapshotSaveFeedback_ = QStringLiteral("正在保存本次采样……");
    emit snapshotSaveChanged();
    saveSnapshot_();
}

void ClientViewModel::finishDiagnosticSnapshotSave(bool success, const QString &detail)
{
    snapshotSaving_ = false;
    snapshotSaveFeedback_ = (success ? QStringLiteral("已保存诊断快照：\n") : QStringLiteral("保存失败：\n")) + detail;
    emit snapshotSaveChanged();
}

namespace {

const QString missing = QStringLiteral("—");

QString outpostControlText(std::optional<std::uint32_t> code)
{
    using Control = domain::BaseDefense::Control;
    if (!code) {
        return missing;
    }
    const auto state = domain::BaseDefense::controlState(code);
    if (state) {
        switch (*state) {
        case Control::AlliedFull: return QStringLiteral("己方完全控制");
        case Control::AlliedTemporary: return QStringLiteral("己方临时控制");
        case Control::OpponentTemporary: return QStringLiteral("对方临时控制");
        case Control::OpponentFull: return QStringLiteral("对方完全控制");
        }
    }
    return QStringLiteral("未知值 %1").arg(*code);
}

const QStringList shooterNames{QStringLiteral("未知值 0"), QStringLiteral("冷却优先"), QStringLiteral("爆发优先")};
const QStringList chassisNames{QStringLiteral("未知值 0"), QStringLiteral("血量优先"), QStringLiteral("功率优先")};

using AssemblyProgress = application::ClientSession::AssemblyProgress;

QStringList prerequisiteLabels(const std::optional<AssemblyProgress> &progress)
{
    if (!progress) return {missing, missing, missing, missing};

    using State = domain::AssemblyPrerequisite;
    QStringList labels;
    for (const auto state : progress->prerequisites) {
        switch (state) {
        case State::NotRequired: labels << QStringLiteral("无前置"); break;
        case State::Met: labels << QStringLiteral("已满足"); break;
        case State::NotMet: labels << QStringLiteral("未达到"); break;
        case State::Unknown: labels << QStringLiteral("未知"); break;
        }
    }
    return labels;
}

QStringList assemblyLimitLabels(const std::optional<AssemblyProgress> &progress)
{
    if (!progress) return {missing, missing, missing, missing};
    QStringList labels;
    for (unsigned level = 1; level <= progress->prerequisites.size(); ++level) {
        const auto limits = progress->restrictionsFor(level);
        QStringList reasons;
        if (limits->tooEarly) reasons << QStringLiteral("时间未到");
        if (limits->needsPrevious) reasons << QStringLiteral("上一级未完成");
        if (limits->alreadyCompleted) reasons << QStringLiteral("本局已完成，不能重复");
        if (limits->timeUnknown) reasons << QStringLiteral("时间未知");
        if (limits->historyUnknown) reasons << QStringLiteral("成功记录未知");
        labels << (reasons.isEmpty() ? QStringLiteral("已满足") : reasons.join(QStringLiteral("、")));
    }
    return labels;
}

QString assemblyUpgradeLabel(const std::optional<AssemblyProgress> &progress)
{
    if (!progress) return {};
    if (!progress->upgrade) return QStringLiteral("最高成功难度未知，暂不能核对升级。");
    const auto &upgrade = *progress->upgrade;
    auto text = QStringLiteral("最高成功 %1 级 · 重装应为 %2 级 · 全队等级上限 %3 级。")
                    .arg(upgrade.completed).arg(upgrade.heavyLevel).arg(upgrade.teamLevelCap);
    if (!upgrade.reportedLevel) return text + QStringLiteral("等待本局实收等级。");
    text += QStringLiteral("重装实收 %1 级，").arg(*upgrade.reportedLevel);
    return text + (*upgrade.reportedLevel == upgrade.heavyLevel
        ? QStringLiteral("与规则相符。") : QStringLiteral("与规则不符，请核对两项同步。"));
}

QString assemblyChangeLabel(const std::optional<AssemblyProgress> &progress)
{
    if (!progress || !progress->change) return missing;
    const auto &change = *progress->change;
    const auto maximum = change.maximum ? QStringLiteral("不得超过 %1 级").arg(*change.maximum)
                                        : QStringLiteral("可选上限未知");
    using Lock = domain::AssemblyChangeLimits::Lock;
    switch (change.lock) {
    case Lock::Locked: return maximum + QStringLiteral("。能量单元已放入，已选难度不得更改。");
    case Lock::NoUnit: return maximum + QStringLiteral("。尚未放入，仍需核对其他条件。");
    case Lock::Unknown: return maximum + QStringLiteral("。放入状态未知，无法确认能否改档。");
    }
    Q_UNREACHABLE();
}

QString levelFourCompletionLabel(const std::optional<AssemblyProgress> &progress)
{
    if (!progress) return missing;
    using State = domain::AssemblyLevelFourCompletion;
    switch (progress->levelFourCompletion) {
    case State::Completed: return QStringLiteral("已完成");
    case State::NotCompleted: return QStringLiteral("未完成");
    case State::Unknown: return QStringLiteral("未知");
    }
    Q_UNREACHABLE();
}

template<class T> QString number(const std::optional<T> &value)
{
    if (!value) return missing;
    if constexpr (std::is_same_v<T, bool>) {
        return *value ? QStringLiteral("是") : QStringLiteral("否");
    } else if constexpr (std::is_floating_point_v<T>) {
        return QString::number(*value, 'g', 9);
    } else if constexpr (std::is_signed_v<T>) {
        return QString::number(static_cast<qlonglong>(*value));
    } else {
        return QString::number(static_cast<qulonglong>(*value));
    }
}

QString sentryCommandLabel(std::uint32_t id)
{
    static const QStringList names{
        QStringLiteral("无效指令"), QStringLiteral("补血点补弹"), QStringLiteral("未定义指令"),
        QStringLiteral("远程补弹"), QStringLiteral("远程回血"), QStringLiteral("确认复活"),
        QStringLiteral("确认花费金币复活"), QStringLiteral("进攻姿态"), QStringLiteral("防御姿态"),
        QStringLiteral("移动姿态"), QStringLiteral("强化进攻姿态"), QStringLiteral("强化防御姿态"),
        QStringLiteral("强化移动姿态")};
    const auto name = id < names.size() ? names.at(id) : QStringLiteral("未知指令");
    return QStringLiteral("%1 · %2").arg(id).arg(name);
}

QVariantMap sentryResultItem(const domain::SentryCtrlResult &report)
{
    // §2.2.31–32. Keep the two optional fields independent, including explicit zero.
    const auto command = report.command_id ? sentryCommandLabel(*report.command_id) : QStringLiteral("未提供");
    auto result = QStringLiteral("未提供 · 未知");
    auto outcome = QStringLiteral("unknown");
    if (report.result_code) {
        const auto code = *report.result_code;
        result = QStringLiteral("%1 · %2").arg(code).arg(code == 0 ? QStringLiteral("成功") : QStringLiteral("失败"));
        outcome = code == 0 ? QStringLiteral("success") : QStringLiteral("failure");
    }
    return {{QStringLiteral("command"), command}, {QStringLiteral("result"), result},
            {QStringLiteral("outcome"), outcome}};
}

QString bufferEnergyText(const std::optional<std::uint32_t> &value)
{
    return value ? number(value) + QStringLiteral(" J") : missing;
}

QString float32Text(const std::optional<float> &value, bool preserveSignedZero = false)
{
    if (!value) return missing;
    if (*value == 0 && !preserveSignedZero) return QStringLiteral("0");
    // Shortest decimal that round-trips to this float, without widening to double.
    char buffer[32];
    const auto result = std::to_chars(buffer, buffer + sizeof buffer, *value, std::chars_format::general);
    return QString::fromLatin1(buffer, result.ptr - buffer);
}

template<class T> QString status(const domain::BasicSample<T> &sample)
{
    if (!sample.value) return QStringLiteral("未收到");
    return sample.stale ? QStringLiteral("已过期") : QStringLiteral("已收到");
}

template<class T> const T *fresh(const domain::BasicSample<T> &sample)
{
    return sample.value && !sample.stale ? &*sample.value : nullptr;
}

const domain::RobotRespawnData *freshRespawn(const domain::BasicState &state)
{
    return fresh(state.robotStatic) ? fresh(state.robotRespawn) : nullptr;
}

template<class T> QString robotSampleStatus(const domain::BasicState &state, const domain::BasicSample<T> &sample)
{
    if (!sample.stale && !fresh(state.robotStatic)) return QStringLiteral("等待本机器人身份");
    return status(sample);
}

template<class T> QString unavailable(const domain::BasicSample<T> &sample)
{
    return sample.stale ? QStringLiteral("数据已过期，等待新的报文。")
                        : QStringLiteral("尚未收到本会话的数据。缺失值显示为 —。");
}

QString roleName(std::optional<domain::RobotRole> role)
{
    if (!role) return QStringLiteral("未知角色");
    switch (*role) {
    case domain::RobotRole::Heavy: return QStringLiteral("重装");
    case domain::RobotRole::Reserved: return QStringLiteral("保留编号");
    case domain::RobotRole::Infantry: return QStringLiteral("步兵");
    case domain::RobotRole::Aerial: return QStringLiteral("空中");
    case domain::RobotRole::Sentry: return QStringLiteral("哨兵");
    case domain::RobotRole::Dart: return QStringLiteral("飞镖");
    case domain::RobotRole::Radar: return QStringLiteral("雷达");
    case domain::RobotRole::Base: return QStringLiteral("基地");
    case domain::RobotRole::Outpost: return QStringLiteral("前哨站");
    }
    return QStringLiteral("未知角色");
}

QString enumeration(const std::optional<std::uint32_t> &value, const QStringList &names)
{
    if (!value) return missing;
    return *value < static_cast<std::uint32_t>(names.size())
        ? names.at(static_cast<int>(*value))
        : QStringLiteral("未知值 %1").arg(*value);
}

template<class T, std::size_t N>
QString formattedSlots(const std::vector<T> &values, const std::array<int, N> &ids)
{
    if (values.empty()) return missing;
    QStringList parts;
    for (std::size_t i = 0; i < values.size() && i < ids.size(); ++i) {
        parts.append(QStringLiteral("%1: %2").arg(ids[i]).arg(number(std::optional<T>(values[i]))));
    }
    return parts.join(QStringLiteral("  ·  "));
}

QString describeHeavyControl(const application::ClientSession &session)
{
    using State = application::HeavyControlState;
    switch (session.heavyControlState()) {
    case State::SeatDenied: return QStringLiteral("当前席位或编号不属于重装");
    case State::Stopped: return QStringLiteral("数据源已停止");
    case State::WaitingForConnection: return QStringLiteral("等待本次连接订阅就绪");
    case State::MissingIdentity: return QStringLiteral("等待与本机编号匹配的身份");
    case State::ExpiredIdentity: return QStringLiteral("身份已过期");
    case State::MissingGame: return QStringLiteral("等待比赛状态");
    case State::ExpiredGame: return QStringLiteral("比赛状态已过期");
    case State::MissingStage: return QStringLiteral("未提供比赛阶段");
    case State::UnknownStage:
        return QStringLiteral("未知阶段 %1").arg(*session.basicState().game.value->current_stage);
    case State::BeforeMatch: return QStringLiteral("比赛未开始");
    case State::Preparation: return QStringLiteral("准备阶段");
    case State::SelfCheck: return QStringLiteral("十五秒自检");
    case State::Countdown: return QStringLiteral("五秒倒计时，机器人控制受限");
    case State::Settlement: return QStringLiteral("比赛结算中");
    case State::MissingRound: return QStringLiteral("等待有效局号");
    case State::MissingPause: return QStringLiteral("未提供暂停状态");
    case State::Paused: return QStringLiteral("比赛已暂停");
    case State::MatchInProgress:
        return QStringLiteral("第 %1 局比赛中，身份与阶段已核对，发送未开放")
            .arg(*session.basicState().game.value->current_round);
    }
    return {};
}

} // namespace

ClientViewModel::ClientViewModel(application::ClientSession &session,
                               std::optional<domain::RunMode> mode,
                               QString startupError, QString logPath, QObject *parent, bool simulationPreview)
    : QObject(parent), session_(session), mode_(mode), simulationPreview_(simulationPreview),
      startupError_(std::move(startupError)), logPath_(std::move(logPath))
{
    connect(&session_, &application::ClientSession::stateChanged,
            this, &ClientViewModel::stateChanged);
    connect(&session_, &application::ClientSession::snapshotChanged,
            this, &ClientViewModel::snapshotChanged);
    connect(&session_, &application::ClientSession::basicStateChanged,
            this, &ClientViewModel::basicStateChanged);
    // Update before self-check and external observers read the module list.
    connect(this, &ClientViewModel::topicStatesChanged, this, &ClientViewModel::refreshOverviewRows);
    refreshOverviewRows();
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::topicStatesChanged);
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::topicStatesChanged);
    connect(&session_, &application::ClientSession::diagnosticChanged,
            this, &ClientViewModel::diagnosticChanged);
    connect(&session_, &application::ClientSession::identityChanged,
            this, &ClientViewModel::identityChanged);
    connect(&session_, &application::ClientSession::actionFeedbackChanged,
            this, &ClientViewModel::actionFeedbackChanged);
    udpPacketAgeRefresh_.setInterval(200);
    connect(&udpPacketAgeRefresh_, &QTimer::timeout, this, &ClientViewModel::udpPacketAgeChanged);
    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshHeavyControl);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshHeavyControl);
    connect(&session_, &application::ClientSession::operatorDraftsDiscarded,
            this, &ClientViewModel::refreshDraftContext);
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshDraftContext);
    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshDraftContext);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshDraftContext);
    refreshDraftContext();
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshHeavyControl);
    refreshHeavyControl();
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshPerformanceReading);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshPerformanceReading);
    refreshPerformanceReading();
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshTechCoreReading);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshTechCoreReading);
    refreshTechCoreReading();
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshSentryReading);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshSentryReading);
    refreshSentryReading();
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshDartReading);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshDartReading);
    refreshDartReading();
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshSentryResultReading);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshSentryResultReading);
    refreshSentryResultReading();
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshRuneReading);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshRuneReading);
    refreshRuneReading();
    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::udpChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::udpPacketAgeChanged, this, &ClientViewModel::refreshSelfCheck);
    refreshSelfCheck();
}

void ClientViewModel::setUdpStatus(const video::UdpVideoStatus &status)
{
    udpStatus_ = status;
    // Packet notifications refresh the label during traffic. Keep it ticking through silence.
    if (status.lastValidPacketAt.isValid())
        udpPacketAgeRefresh_.start();
    else
        udpPacketAgeRefresh_.stop();
    emit udpChanged();
    emit udpPacketAgeChanged();
}

void ClientViewModel::setVideoDecodeText(const QString &text)
{
    if (text == videoDecodeText_) return;
    videoDecodeText_ = text;
    emit videoDecodeChanged();
}

void ClientViewModel::setVideoDecodeRateText(const QString &text)
{
    if (text == videoDecodeRateText_) return;
    videoDecodeRateText_ = text;
    emit videoDecodeRateChanged();
}

void ClientViewModel::setVideoPresentationRateText(const QString &text)
{
    if (text == videoPresentationRateText_) return;
    videoPresentationRateText_ = text;
    emit videoPresentationRateChanged();
}

QString ClientViewModel::udpBindingText() const
{
    const QString endpoint = QStringLiteral("%1:%2").arg(udpStatus_.bindAddress).arg(udpStatus_.bindPort);
    switch (udpStatus_.state) {
    case video::UdpVideoState::Bound: {
        QString text = QStringLiteral("已绑定 %1").arg(endpoint);
        if (!udpStatus_.simulationReceiveBufferBytes)
            return text;
        const int actual = *udpStatus_.simulationReceiveBufferBytes;
        if (actual <= 0)
            return text + QStringLiteral(" · 无法读取系统 UDP 接收缓冲大小");
        text += QStringLiteral(" · 系统 UDP 接收缓冲 %1 字节").arg(actual);
        if (actual < video::SimulationReceiveBufferBytes)
            text += QStringLiteral("（低于申请值 %1 字节，大帧可能缺片）").arg(video::SimulationReceiveBufferBytes);
        return text;
    }
    case video::UdpVideoState::BindFailed:
        return QStringLiteral("绑定失败 %1 · %2\n请检查本机网卡地址和端口占用，然后停止并重新启动数据源。")
            .arg(endpoint, udpStatus_.error);
    case video::UdpVideoState::ReadFailed:
        return QStringLiteral("接收中断 %1 · %2\n请检查网卡，然后停止并重新启动数据源。")
            .arg(endpoint, udpStatus_.error);
    case video::UdpVideoState::Stopped:
        return QStringLiteral("已停止");
    }
    return {};
}

QString ClientViewModel::udpCountersText() const
{
    return QStringLiteral("有效包 %1 · 丢弃 %2（短包 %3 · 超长 %4 · 空载 %5 · 帧长矛盾 %6）")
        .arg(udpStatus_.validPackets).arg(udpStatus_.droppedPackets()).arg(udpStatus_.shortPackets)
        .arg(udpStatus_.oversizedPackets).arg(udpStatus_.emptyPayloadPackets).arg(udpStatus_.inconsistentFramePackets);
}

QString ClientViewModel::udpPacketRateText() const
{
    if (mode_ != domain::RunMode::Simulation)
        return {};
    const QString rate = udpStatus_.state == video::UdpVideoState::Bound
        ? QStringLiteral("%1 包/秒").arg(udpStatus_.validPacketsLastSecond)
        : missing;
    return QStringLiteral("最近 1 秒有效 UDP 收包：%1").arg(rate);
}

QString ClientViewModel::udpFrameRateText() const
{
    if (mode_ != domain::RunMode::Simulation)
        return {};
    const QString rate = udpStatus_.state == video::UdpVideoState::Bound
        ? QStringLiteral("%1 帧/秒").arg(udpStatus_.completedFramesLastSecond)
        : missing;
    return QStringLiteral("最近 1 秒完整组帧：%1").arg(rate);
}

QString ClientViewModel::udpHeaderText() const
{
    if (!udpStatus_.lastHeader) return QStringLiteral("尚未收到有效包");
    const auto &header = *udpStatus_.lastHeader;
    return QStringLiteral("最近有效包 · 来源 %1:%2 · 整包 %3 字节 · 帧号 %4 · 分片号 %5 · 整帧 %6 字节")
        .arg(udpStatus_.lastSourceAddress).arg(udpStatus_.lastSourcePort).arg(udpStatus_.lastPacketBytes)
        .arg(header.frameId).arg(header.fragmentIndex).arg(header.frameBytes);
}

QString ClientViewModel::udpPacketAgeText() const
{
    if (mode_ != domain::RunMode::Simulation)
        return {};
    if (udpStatus_.state != video::UdpVideoState::Bound)
        return missing;
    if (!udpStatus_.lastValidPacketAt.isValid())
        return QStringLiteral("等待本会话首个有效 UDP 包");
    return QStringLiteral("距最近有效 UDP 包 %1 秒（本机接收）")
        .arg(udpStatus_.lastValidPacketAt.elapsed() / 1000.0, 0, 'f', 1);
}

QString ClientViewModel::udpAssemblyText() const
{
    if (mode_ != domain::RunMode::Simulation)
        return QStringLiteral("官方源分片起点待核验，当前仅统计收包。");
    const auto &stats = udpStatus_.assembly;
    return QStringLiteral("本机模拟组帧 · 完整帧 %1 · 丢帧 %2（超时 %3 · 冲突 %4 · 超出预算 %5）"
                          " · 重复分片 %6 · 迟到分片 %7\n在途 %8 帧 · 缓存 %9 字节（%10 片）")
        .arg(stats.completedFrames).arg(stats.droppedFrames()).arg(stats.timeoutFrames)
        .arg(stats.conflictFrames).arg(stats.limitFrames).arg(stats.duplicateFragments)
        .arg(stats.ignoredLateFragments).arg(stats.pendingFrames).arg(stats.bufferedBytes)
        .arg(stats.bufferedFragments);
}

QString ClientViewModel::udpLastFrameText() const
{
    if (mode_ != domain::RunMode::Simulation)
        return {};
    if (!udpStatus_.lastFrame)
        return QStringLiteral("尚未收到完整帧");
    const auto &frame = *udpStatus_.lastFrame;
    return QStringLiteral("最近完整帧 · 帧号 %1 · 长度 %2 字节 · 来源 %3:%4")
        .arg(frame.frameId).arg(frame.bytes).arg(frame.sourceAddress).arg(frame.sourcePort);
}

QString ClientViewModel::modeText() const
{
    if (!mode_) return QStringLiteral("未确定（配置错误）");
    switch (*mode_) {
    case domain::RunMode::Official: return QStringLiteral("官方接入 · 设备未验证");
    case domain::RunMode::Simulation: return QStringLiteral("外部模拟器 · MQTT");
    case domain::RunMode::Preview: return QStringLiteral("内置心跳预览");
    }
    return QStringLiteral("未知模式");
}

QString ClientViewModel::connectionText() const
{
    switch (session_.connectionState()) {
    case domain::ConnectionState::Disconnected: return QStringLiteral("已停止");
    case domain::ConnectionState::Connecting: return QStringLiteral("连接中");
    case domain::ConnectionState::Subscribing: return QStringLiteral("Broker 已连接 · 正在订阅");
    case domain::ConnectionState::Connected:
        return preview() ? QStringLiteral("预览运行中") : QStringLiteral("订阅就绪");
    case domain::ConnectionState::RetryWaiting: return QStringLiteral("等待重连");
    case domain::ConnectionState::Unavailable: return QStringLiteral("连接不可用");
    }
    return QStringLiteral("未知状态");
}

QString ClientViewModel::connectionDetail() const { return session_.connectionDetail(); }
bool ClientViewModel::active() const { return session_.active(); }
bool ClientViewModel::canStart() const { return mode_.has_value() && !active(); }
bool ClientViewModel::hasSnapshot() const { return session_.hasSnapshot(); }
bool ClientViewModel::preview() const { return mode_ == domain::RunMode::Preview; }
QString ClientViewModel::sourceText() const
{
    return mode_ ? session_.sourceDescription() : QStringLiteral("连接配置未加载");
}
QString ClientViewModel::seatText() const
{
    if (!mode_ || preview()) return {};
    if (heavySeat()) return QStringLiteral("本地席位 · 重装（只读）");
    if (commanderSeat()) return QStringLiteral("本地席位 · 指挥（只读）");
    return infantrySeat() ? QStringLiteral("本地席位 · 步兵（只读）")
                          : QStringLiteral("本地席位 · 未指定（只读）");
}

void ClientViewModel::refreshDraftContext()
{
    const auto generation = (commanderSeat() || heavySeat()) ? session_.draftGeneration() : 0;
    const auto next = generation ? QString::number(generation) : QString{};
    if (next == draftContext_) return;
    draftContext_ = next;
    emit draftContextChanged();
}

void ClientViewModel::refreshHeavyControl()
{
    refreshHeavyResources();
    const QString text = heavySeat() ? describeHeavyControl(session_) : QString{};
    if (heavyControlText_ == text) return;
    heavyControlText_ = text;
    emit heavyControlChanged();
}

bool ClientViewModel::heavySeat() const
{
    return mode_.has_value() && !preview() && session_.seat() == domain::OperatorSeat::Heavy;
}

bool ClientViewModel::commanderSeat() const
{
    return mode_.has_value() && !preview() && session_.seat() == domain::OperatorSeat::Commander;
}

bool ClientViewModel::videoReception() const
{
    return domain::receivesVideo(session_.seat(), mode_, simulationPreview_);
}

bool ClientViewModel::infantrySeat() const
{
    return mode_.has_value() && !preview() && session_.seat() == domain::OperatorSeat::Infantry;
}

QVariantList ClientViewModel::receiverChoices() const
{
    QVariantList choices;
    for (const int id : domain::mqttRobotIds) {
        const auto identity = domain::identifyRobot(id).value();
        const QString team = identity.team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
        const QString label = QStringLiteral("%1 · ID %2 · %3").arg(team).arg(id).arg(roleName(identity.role));
        choices.append(QVariantMap{{"id", id}, {"label", label}});
    }
    return choices;
}

void ClientViewModel::setPersonalConfigEditor(QString path, std::function<QString(int)> save)
{
    personalConfigPath_ = std::move(path);
    saveConfig_ = std::move(save);
    emit personalConfigPathChanged();
}

void ClientViewModel::saveInfantryConfig(int robotId)
{
    if (heavySeat()) {
        configFeedback_ = QStringLiteral("不能用步兵接收设置覆盖重装席位配置。");
    } else if (commanderSeat()) {
        configFeedback_ = QStringLiteral("不能用步兵接收设置覆盖指挥席位配置。");
    } else if (active()) {
        configFeedback_ = QStringLiteral("请先停止数据源，再保存接收配置。");
    } else if (!saveConfig_) {
        configFeedback_ = QStringLiteral("请通过 --config 打开个人接收配置。");
    } else {
        const auto error = saveConfig_(robotId);
        configFeedback_ = error.isEmpty()
            ? QStringLiteral("已保存步兵只读配置。下次连接使用 clientID %1。").arg(robotId)
            : QStringLiteral("保存失败，仍使用 clientID %1。\n%2").arg(configuredRobotId()).arg(error);
    }
    emit configFeedbackChanged();
}

QString ClientViewModel::actionFeedback() const { return session_.actionFeedback(); }
QString ClientViewModel::diagnosticText() const { return session_.diagnostic(); }

QString ClientViewModel::sequenceText() const
{
    return hasSnapshot() ? QString::number(session_.snapshot().sequence) : missing;
}

QString ClientViewModel::elapsedText() const
{
    return hasSnapshot() ? QStringLiteral("%1 s").arg(session_.snapshot().elapsedSeconds) : missing;
}

QString ClientViewModel::healthText() const
{
    const auto *value = fresh(session_.basicState().robotDynamic);
    return value ? number(value->current_health) : missing;
}

QString ClientViewModel::dynamicStatusText() const
{
    return status(session_.basicState().robotDynamic);
}

QString ClientViewModel::dynamicSummary() const
{
    const auto &sample = session_.basicState().robotDynamic;
    const auto *value = fresh(sample);
    if (!value) return unavailable(sample);
    return QStringLiteral("当前热量 %1  ·  剩余允许发弹量 %2\n"
                          "上次弹丸射速 %3  ·  当前缓冲能量 %4\n"
                          "当前经验 %5  ·  距下级仍需 %6  ·  累计发弹 %7\n"
                          "脱战 %8  ·  脱战倒计时 %9\n"
                          "可远程回血 %10  ·  可远程补弹 %11")
        .arg(number(value->current_heat), number(value->remaining_ammo),
             float32Text(value->last_projectile_fire_rate), bufferEnergyText(value->current_buffer_energy),
             number(value->current_experience), number(value->experience_for_upgrade),
             number(value->total_projectiles_fired), number(value->is_out_of_combat),
             value->out_of_combat_countdown ? number(value->out_of_combat_countdown) + QStringLiteral(" 秒") : missing)
        .arg(number(value->can_remote_heal), number(value->can_remote_ammo));
}

QString ClientViewModel::robotIdentityText() const
{
    const auto *value = fresh(session_.basicState().robotStatic);
    if (!value) return missing;
    return QStringLiteral("ID %1 · %2").arg(number(value->robot_id), roleName(value->role()));
}

QString ClientViewModel::staticSummary() const
{
    const auto &sample = session_.basicState().robotStatic;
    const auto *value = fresh(sample);
    if (!value) return unavailable(sample);
    const auto identity = value->robot_id ? domain::identifyRobot(*value->robot_id) : std::nullopt;
    const bool typeMismatch = identity && value->robot_type && *value->robot_type != identity->id % 100;
    return QStringLiteral("机器人连接 %1  ·  在场 %2  ·  存活 %3\n"
                          "血量上限 %4  ·  等级 %5  ·  类型原值 %6\n"
                          "热量上限 %7  ·  每秒冷却 %8\n"
                          "最大功率 %9  ·  最大缓冲能量 %10  ·  最大底盘能量 %11\n"
                          "发射性能 %12  ·  底盘性能 %13")
        .arg(enumeration(value->connection_state, {QStringLiteral("未连接"), QStringLiteral("连接")}),
             enumeration(value->field_state, {QStringLiteral("上场"), QStringLiteral("未上场")}),
             enumeration(value->alive_state, {QStringLiteral("未知"), QStringLiteral("存活"), QStringLiteral("战亡")}),
             value->max_health ? number(value->max_health) + QStringLiteral(" 点") : missing,
             number(value->level), number(value->robot_type),
             number(value->max_heat), float32Text(value->heat_cooldown_rate),
             value->max_power ? number(value->max_power) + QStringLiteral(" W") : missing)
        .arg(bufferEnergyText(value->max_buffer_energy), number(value->max_chassis_energy),
             enumeration(value->performance_system_shooter, {QStringLiteral("未知值 0"), QStringLiteral("冷却"), QStringLiteral("爆发")}),
             enumeration(value->performance_system_chassis, {QStringLiteral("未知值 0"), QStringLiteral("血量"), QStringLiteral("功率")}))
        + (typeMismatch ? QStringLiteral("\nID 与类型不一致，按报文 ID 解释。") : QString{});
}

QString ClientViewModel::gameText() const
{
    const auto *value = fresh(session_.basicState().game);
    if (!value) return missing;
    return enumeration(value->current_stage,
        {QStringLiteral("未开始"), QStringLiteral("准备阶段"), QStringLiteral("十五秒自检"),
         QStringLiteral("五秒倒计时"), QStringLiteral("比赛阶段"), QStringLiteral("结算阶段")});
}

QString ClientViewModel::gameSummary() const
{
    const auto &sample = session_.basicState().game;
    const auto *value = fresh(sample);
    if (!value) return unavailable(sample);
    QString summary = QStringLiteral("局号 %1 / %2  ·  比分 红 %3 : 蓝 %4\n"
                                     "剩余 %5 秒  ·  已过 %6 秒  ·  暂停 %7")
        .arg(number(value->current_round), number(value->total_rounds), number(value->red_score),
             number(value->blue_score), number(value->stage_countdown_sec),
             number(value->stage_elapsed_sec), number(value->is_paused));
    if (value->current_stage == 5) {
        summary += QStringLiteral("\n结果 %1  ·  结束原因 %2")
            .arg(enumeration(value->game_result, {QStringLiteral("平局"), QStringLiteral("红方胜"), QStringLiteral("蓝方胜")}),
                 enumeration(value->end_reason, {QStringLiteral("未知值 0"), QStringLiteral("基地"), QStringLiteral("控制度"),
                   QStringLiteral("总攻击伤害"), QStringLiteral("总剩余血量"), QStringLiteral("平局"),
                   QStringLiteral("异常终止"), QStringLiteral("主裁判判定")}));
    } else {
        summary += QStringLiteral("\n结算结果仅在收到结算阶段时展示；时间与比分按报文显示。");
    }
    return summary;
}

QString ClientViewModel::economyText() const
{
    const auto *value = fresh(session_.basicState().logistics);
    return value ? number(value->remaining_economy) : missing;
}

QString ClientViewModel::logisticsSummary() const
{
    const auto &sample = session_.basicState().logistics;
    const auto *value = fresh(sample);
    if (!value) return unavailable(sample);
    return QStringLiteral("累计经济 %1\n重装成功最高装配难度 %2  ·  雷达加密等级 %3")
        .arg(number(value->total_economy_obtained), number(value->tech_level), number(value->encryption_level));
}

QString ClientViewModel::unitsSummary() const
{
    const auto &sample = session_.basicState().units;
    const auto *value = fresh(sample);
    if (!value) return unavailable(sample);
    const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(session_.robotId()));
    if (!identity) return QStringLiteral("配置身份未知，无法确定己敌数组归属。");
    const bool blue = identity->team == domain::Team::Blue;
    return QStringLiteral("己方基地 %1  ·  敌方基地 %2\n固定 R 前哨 %3  ·  固定 B 前哨 %4\n"
                          "机器人 ID: 血量（前四项己方，后四项敌方）\n%5\n"
                          "己方 ID: 剩余累计发弹量（P-002 己方 1、3、4、7 号）\n%6\n"
                          "总伤害 己 %7 / 敌 %8  ·  累计控制度 己 %9 / 敌 %10")
        .arg(number(value->base_health), number(value->enemy_base_health),
             number(value->outpost_R_health), number(value->outpost_B_health),
             formattedSlots(value->robot_health, domain::healthRobotIds(blue)),
             formattedSlots(value->robot_bullets, domain::bulletRobotIds(blue)),
             number(value->total_damage_ally), number(value->total_damage_enemy),
             number(value->total_CP_ally))
        .arg(number(value->total_CP_enemy));
}


QString ClientViewModel::mechanismStatusText() const
{
    const auto &state = session_.basicState();
    return robotSampleStatus(state, state.globalSpecialMechanism);
}

QString ClientViewModel::mechanismSummary() const
{
    const auto &state = session_.basicState();
    const auto *data = fresh(state.globalSpecialMechanism);
    if (!data || !fresh(state.robotStatic)) return {};
    if (data->timers.empty()) return QStringLiteral("当前无生效机制");

    static const std::array<QString, 6> names{
        QStringLiteral("己方堡垒被对方激活"), QStringLiteral("对方堡垒被己方激活"),
        QStringLiteral("红方前哨阵地"), QStringLiteral("蓝方前哨阵地"),
        QStringLiteral("红方基地阵地"), QStringLiteral("蓝方基地阵地")};
    QStringList rows;
    for (const auto &timer : data->timers) {
        const auto name = timer.id >= 1 && timer.id <= names.size()
            ? names[timer.id - 1] : QStringLiteral("未知机制");
        const auto seconds = timer.seconds > 0 ? QStringLiteral("+%1").arg(timer.seconds) : QString::number(timer.seconds);
        auto row = QStringLiteral("%1 · %2　%3 秒").arg(timer.id).arg(name, seconds);
        if (timer.id >= 3 && timer.id <= 6) {
            if (timer.seconds > 0) row += QStringLiteral(" · 己方推进");
            else if (timer.seconds < 0) row += QStringLiteral(" · 对方推进");
            else row += QStringLiteral(" · 激活状态无变化");
        }
        rows.append(row);
    }
    return rows.join(u'\n');
}

QString ClientViewModel::moduleStatusText() const
{
    return status(session_.basicState().robotModule);
}

static QString eventStatus(const domain::BasicState &state, bool received)
{
    if (received) return QStringLiteral("已收到");
    return fresh(state.robotStatic) ? QStringLiteral("未收到") : QStringLiteral("等待本机器人身份");
}

static QString eliminationText(const domain::Elimination &elimination)
{
    const auto name = [](const domain::RobotIdentity &robot) {
        const auto team = robot.team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
        return QStringLiteral("%1%2（%3）").arg(team, roleName(robot.role)).arg(robot.id);
    };
    return QStringLiteral("%1淘汰%2").arg(name(elimination.winner), name(elimination.victim));
}

QString ClientViewModel::eliminationEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastElimination.has_value());
}

QString ClientViewModel::eliminationEventSummary() const
{
    const auto &last = session_.basicState().lastElimination;
    return last ? eliminationText(*last) : QString{};
}

static QString assemblyResultDescription(domain::AssemblyResult result)
{
    static const std::array<QString, 9> descriptions{
        QStringLiteral("成功"), QStringLiteral("拔出"), QStringLiteral("超时"),
        QStringLiteral("离开装配区过久"), QStringLiteral("重装战亡"), QStringLiteral("四级难度未满足完成协作时限"),
        QStringLiteral("主动退出"), QStringLiteral("完成装配但结算时未检测到有能量单元"),
        QStringLiteral("缓冲期到期，装配流程强制结束")};
    return descriptions.at(static_cast<std::size_t>(result));
}

static QString assemblyResultText(domain::AssemblyResult result)
{
    return QStringLiteral("装配结果 · ") + assemblyResultDescription(result);
}

QString ClientViewModel::assemblyResultEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastAssemblyResult.has_value());
}

QString ClientViewModel::assemblyResultEventSummary() const
{
    const auto result = session_.basicState().lastAssemblyResult;
    return result ? assemblyResultText(*result) : QString{};
}

static QString moduleInstalledText()
{
    return QStringLiteral("重装机器人成功安装模块化 42 mm 发射机构");
}

QString ClientViewModel::moduleInstalledEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedModularLauncherInstalled);
}

QString ClientViewModel::moduleInstalledEventSummary() const
{
    return session_.basicState().receivedModularLauncherInstalled ? moduleInstalledText() : QString{};
}

static QString heavyBufferText()
{
    return QStringLiteral("重装战亡临时激活，进入强制退出缓冲期");
}

QString ClientViewModel::heavyBufferEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedHeavyBufferEntry);
}

QString ClientViewModel::heavyBufferEventSummary() const
{
    return session_.basicState().receivedHeavyBufferEntry ? heavyBufferText() : QString{};
}

static QString positionEventSummary(const domain::EventData &event)
{
    const auto control = event.positionControl();
    if (!control) return {};
    static const std::array<QString, 4> positions{
        QStringLiteral("红方前哨阵地"), QStringLiteral("蓝方前哨阵地"),
        QStringLiteral("红方基地阵地"), QStringLiteral("蓝方基地阵地")};
    QString description;
    switch (*control) {
    case domain::PositionControl::RedTemporary: description = QStringLiteral("红方临时控制"); break;
    case domain::PositionControl::RedFull: description = QStringLiteral("红方完全控制"); break;
    case domain::PositionControl::BlueTemporary: description = QStringLiteral("蓝方临时控制"); break;
    case domain::PositionControl::BlueFull: description = QStringLiteral("蓝方完全控制"); break;
    }
    return QStringLiteral("%1 · %2").arg(positions.at(*event.event_id - 5), description);
}

QString ClientViewModel::destroyedOutpostEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastDestroyedOutpost.has_value());
}

static QString destroyedOutpostText(domain::Team team)
{
    return team == domain::Team::Red ? QStringLiteral("红方前哨站被摧毁") : QStringLiteral("蓝方前哨站被摧毁");
}

QString ClientViewModel::destroyedOutpostEventSummary() const
{
    const auto team = session_.basicState().lastDestroyedOutpost;
    return team ? destroyedOutpostText(*team) : QString{};
}

QString ClientViewModel::stoppedOutpostEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedOpponentOutpostStop);
}

static QString stoppedOutpostText(int receiverId)
{
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(receiverId));
    if (!receiver) return QStringLiteral("对方前哨站停转");
    return receiver->team == domain::Team::Red ? QStringLiteral("蓝方前哨站停转") : QStringLiteral("红方前哨站停转");
}

QString ClientViewModel::stoppedOutpostEventSummary() const
{
    return session_.basicState().receivedOpponentOutpostStop ? stoppedOutpostText(session_.robotId()) : QString{};
}

QString ClientViewModel::baseArmorEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.receivedOpponentBaseArmorOpen);
}

static QString baseArmorText(int receiverId)
{
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(receiverId));
    if (!receiver) return QStringLiteral("对方基地护甲展开");
    return receiver->team == domain::Team::Red ? QStringLiteral("蓝方基地护甲展开") : QStringLiteral("红方基地护甲展开");
}

QString ClientViewModel::baseArmorEventSummary() const
{
    return session_.basicState().receivedOpponentBaseArmorOpen ? baseArmorText(session_.robotId()) : QString{};
}

static QString activatedRuneText(domain::RuneSize rune)
{
    return rune == domain::RuneSize::Small ? QStringLiteral("小能量机关已激活") : QStringLiteral("大能量机关已激活");
}

static QString largeRuneResultText(const domain::LargeRuneResult &result)
{
    // A valid decimal may have arbitrarily many digits. Bound only its UI preview.
    constexpr std::size_t previewLimit = 96;
    const auto &rings = result.averageRings;
    auto display = QString::fromLatin1(rings.data(), qsizetype(std::min(rings.size(), previewLimit)));
    if (rings.size() > previewLimit) display += QStringLiteral("…");
    return QStringLiteral("激活灯臂数 %1 · 平均环数 %2").arg(result.activatedArms).arg(display);
}

static const QStringList &dartTargetLabels();

static QString battlefieldNotice(const domain::EventData &event, int robotId)
{
    if (const auto hit = event.dartHit()) {
        const auto team = hit->team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
        return QStringLiteral("%1飞镖命中%2")
            .arg(team, dartTargetLabels().value(static_cast<int>(hit->target)));
    }
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(robotId));
    if (event.isOpponentDartGateOpened()) {
        if (!receiver) return QStringLiteral("对方飞镖闸门开启");
        return receiver->team == domain::Team::Red ? QStringLiteral("对方飞镖闸门开启（蓝方）")
                                                    : QStringLiteral("对方飞镖闸门开启（红方）");
    }
    if (!receiver) return QStringLiteral("己方基地遭到攻击");
    return receiver->team == domain::Team::Red ? QStringLiteral("己方基地遭到攻击（红方）")
                                                : QStringLiteral("己方基地遭到攻击（蓝方）");
}

QString ClientViewModel::operatorEventHistory() const
{
    if ((!heavySeat() && !commanderSeat()) || !session_.draftGeneration()
        || session_.basicState().eventHistory.empty()) return {};
    return eventHistorySummary();
}

QString ClientViewModel::eventHistorySummary() const
{
    const auto &state = session_.basicState();
    if (state.eventHistory.empty()) return eventStatus(state, false);
    QStringList rows;
    for (const auto &event : state.eventHistory) {
        if (const auto elimination = event.elimination()) rows.append(eliminationText(*elimination));
        else if (const auto assembly = event.assemblyResult()) rows.append(assemblyResultText(*assembly));
        else if (event.isHeavyBufferEntry()) rows.append(heavyBufferText());
        else if (event.isModularLauncherInstalled()) rows.append(moduleInstalledText());
        else if (const auto team = event.destroyedOutpostTeam()) rows.append(destroyedOutpostText(*team));
        else if (event.dartHit() || event.isOpponentDartGateOpened() || event.isOwnBaseAttacked())
            rows.append(battlefieldNotice(event, session_.robotId()));
        else if (event.isOpponentOutpostStop()) rows.append(stoppedOutpostText(session_.robotId()));
        else if (event.isOpponentBaseArmorOpen()) rows.append(baseArmorText(session_.robotId()));
        else if (const auto result = event.largeRuneResult()) rows.append(largeRuneResultText(*result));
        else if (const auto rune = event.activatedRune()) rows.append(activatedRuneText(*rune));
        else rows.append(positionEventSummary(event));
    }
    return rows.join(u'\n');
}

QString ClientViewModel::outpostEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastOutpostEvent.has_value());
}

QString ClientViewModel::outpostEventSummary() const
{
    const auto &event = session_.basicState().lastOutpostEvent;
    return event ? positionEventSummary(*event) : QString{};
}

QString ClientViewModel::baseEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastBaseEvent.has_value());
}

QString ClientViewModel::baseEventSummary() const
{
    const auto &event = session_.basicState().lastBaseEvent;
    return event ? positionEventSummary(*event) : QString{};
}

static QString runeStatusText(const domain::RuneReading &reading)
{
    using State = domain::RuneStatus;
    switch (reading.status()) {
    case State::Missing: return QStringLiteral("未提供");
    case State::Inactive: return QStringLiteral("未激活");
    case State::Activated: return QStringLiteral("已激活");
    case State::Unknown: return QStringLiteral("未知（%1）").arg(*reading.raw().rune_status);
    case State::Activating:
        const auto size = reading.activatingSize();
        if (!size) return QStringLiteral("正在激活 · 大小待定");
        return *size == domain::RuneSize::Small ? QStringLiteral("正在激活 · 小机关")
                                                : QStringLiteral("正在激活 · 大机关");
    }
    Q_UNREACHABLE();
}

static QString runeAverageText(const domain::RuneReading &reading)
{
    using State = domain::RuneAverage;
    const auto value = float32Text(reading.raw().average_rings, true);
    switch (reading.averageState()) {
    case State::Missing: return QStringLiteral("未提供");
    case State::NotApplicable: return QStringLiteral("原值 %1 · 不适用").arg(value);
    case State::Unexpected: return QStringLiteral("原值 %1 · 与状态不符").arg(value);
    case State::Unconfirmed: return QStringLiteral("原值 %1 · 待核对").arg(value);
    case State::Zero: return QStringLiteral("原值 %1 · 暂无有效成绩").arg(value);
    case State::OutOfRange: return QStringLiteral("原值 %1 · 超出范围").arg(value);
    case State::Valid: return QStringLiteral("%1 环").arg(value);
    }
    Q_UNREACHABLE();
}

// In a fresh report an omitted field is different from having no current report.
static QString reportedName(const std::optional<std::uint32_t> &value, const QStringList &names)
{
    return value ? enumeration(value, names) : QStringLiteral("未提供");
}

void ClientViewModel::refreshPerformanceReading()
{
    QVariantMap next;
    if (infantrySeat() && session_.receivesPerformanceSelection()) {
        const auto &sample = session_.basicState().performanceSelection;
        const auto *choice = fresh(sample);
        next = {{QStringLiteral("freshness"), status(sample)},
                {QStringLiteral("stale"), sample.stale},
                {QStringLiteral("chassis"), choice ? reportedName(choice->chassis, chassisNames) : missing},
                {QStringLiteral("shooter"), choice ? reportedName(choice->shooter, shooterNames) : missing}};
    }
    if (next == performanceReading_) return;
    performanceReading_ = std::move(next);
    emit performanceReadingChanged();
}

QString ClientViewModel::sentryEffectText() const
{
    if (!commanderSeat() || !session_.receivesSentryStatus() || !seatIdentityIssue().isEmpty()) return {};
    const auto *report = fresh(session_.basicState().sentryStatus);
    if (!report) return {};
    const auto effect = domain::sentryEffect(*report);
    if (!effect) {
        if (report->is_powered == true && report->is_weakened == true)
            return QStringLiteral("弱化和强化同时上报，姿态效果待确认。");
        return QStringLiteral("姿态未知或标志不全，暂不能判读效果。");
    }
    using Heat = domain::SentryEffect::Heat;
    using Power = domain::SentryEffect::Power;
    QString heat, power;
    switch (effect->heat) {
    case Heat::NoHeat: heat = QStringLiteral("热量保持为 0"); break;
    case Heat::TripleGain: heat = QStringLiteral("3 倍热量冷却增益"); break;
    case Heat::DoubleGain: heat = QStringLiteral("2 倍热量冷却增益"); break;
    case Heat::OneThird: heat = QStringLiteral("冷却速率降至 1/3"); break;
    }
    switch (effect->power) {
    case Power::Half: power = QStringLiteral("底盘功率上限降至 1/2"); break;
    case Power::Limit200W: power = QStringLiteral("底盘功率上限提高到 200 W"); break;
    case Power::Gain150: power = QStringLiteral("1.5 倍底盘功率增益"); break;
    case Power::Gain120: power = QStringLiteral("1.2 倍底盘功率增益"); break;
    }
    const auto defense = effect->defensePercent < 0
        ? QStringLiteral("易伤 %1%").arg(-effect->defensePercent)
        : QStringLiteral("防御增益 %1%").arg(effect->defensePercent);
    return QStringLiteral("姿态效果 · %1，%2，%3。").arg(defense, power, heat);
}

static QString positionSummary(const QString &title, const domain::PositionReading &reading)
{
    using Reason = domain::PositionReading::Rejection;
    auto text = title + status(reading.sample);
    if (const auto *raw = fresh(reading.sample)) {
        text += QStringLiteral(" · X %1 m  Y %2 m  Z %3 m  朝向 %4")
                    .arg(float32Text(raw->x), float32Text(raw->y), float32Text(raw->z),
                         raw->yaw ? float32Text(raw->yaw) + QStringLiteral("°") : missing);
        if (raw->outsideField()) text += QStringLiteral(" · 超出场地");
    }
    switch (reading.rejection) {
    case Reason::None: break;
    case Reason::MissingOwner: text += QStringLiteral(" · 已忽略缺少归属的位置"); break;
    case Reason::UnknownOwner: text += QStringLiteral(" · 已忽略未知编号 %1").arg(number(reading.rejectedOwner)); break;
    case Reason::OtherRobot: text += QStringLiteral(" · 已忽略其他机器人 %1").arg(number(reading.rejectedOwner)); break;
    case Reason::NonFinite: text += QStringLiteral(" · 已忽略非有限坐标或朝向"); break;
    }
    return text;
}

QString ClientViewModel::sentryPositionText() const
{
    if (!session_.receivesSentryPosition()) return {};
    const auto &state = session_.basicState();
    const auto issue = seatIdentityIssue();
    const auto title = QStringLiteral("己方哨兵 %1 · ").arg(session_.robotId() == 6 ? 7 : 107);
    if (!issue.isEmpty()) return title + issue;
    if (!state.robotStatic.value) return title + QStringLiteral("等待指挥席身份");
    return positionSummary(title, state.sentryPosition);
}

QString ClientViewModel::groundHeatText() const
{
    const auto heat = session_.groundHeat();
    if (!heat) {
        return {};
    }
    const auto values = QStringLiteral("射击热量 %1 / 上限 %2 · ")
        .arg(float32Text(heat->current)).arg(heat->limit);
    using Relation = domain::ShotHeat::Relation;
    switch (heat->relation()) {
    case Relation::AboveLimit:
        return values + QStringLiteral("高于上限，判罚和图传以实际接收为准");
    case Relation::PositiveWithinLimit:
        return values + QStringLiteral("未超上限，尚未回零");
    case Relation::Zero:
        return values + QStringLiteral("当前为零，解锁以裁判系统为准");
    case Relation::Unknown:
        return values + QStringLiteral("暂不判定是否超限");
    }
    return {};
}

QString ClientViewModel::customByteSummary() const
{
    const auto &slot = session_.basicState().customByteBlock;
    if (!slot.value || slot.stale) return status(slot);
    const auto &data = slot.value->data;
    if (!data) return QStringLiteral("未提供数据字段");
    if (data->empty()) return QStringLiteral("0 字节（空）");
    return QStringLiteral("%1 字节").arg(data->size());
}

QString ClientViewModel::operatorPenaltyNotice() const
{
    if (preview() || !domain::isOperatorSeat(session_.seat(), session_.robotId())
        || !session_.draftGeneration()) return {};
    const auto &penalty = session_.basicState().penaltyInfo.value;
    if (!penalty) return {};
    static const std::array<QString, 6> names{
        QStringLiteral("黄牌"), QStringLiteral("双方黄牌"), QStringLiteral("红牌"),
        QStringLiteral("超功率"), QStringLiteral("超热"), QStringLiteral("超射速")};
    const auto type = penalty->penalty_type.value_or(0);
    if (!type || type > names.size()) return {};
    const auto &title = names[type - 1];
    const auto duration = penalty->penalty_effect_sec
        ? QStringLiteral("%1 秒").arg(*penalty->penalty_effect_sec) : QStringLiteral("—");
    const auto summary = QStringLiteral("效果时长 %1 · 当前判罚数量 %2")
        .arg(duration, number(penalty->total_penalty_num));
    return QStringLiteral("最近判罚 · %1（%2） · %3 · 对象未知，复活资格以裁判系统同步为准。")
        .arg(title, number(penalty->penalty_type), summary);
}

QString ClientViewModel::heavyPositionText() const
{
    if (!heavySeat() || !session_.receivesOwnPosition() || !session_.draftGeneration()) return {};
    return positionSummary(QStringLiteral("重装 %1 本机位置 · ").arg(session_.robotId()),
                           session_.basicState().robotPosition);
}

QString ClientViewModel::seatIdentityIssue() const
{
    if (session_.identityRejected())
        return session_.rejectedRobotId() ? QStringLiteral("身份不符") : QStringLiteral("缺少编号");
    if (session_.basicState().robotStatic.stale) return QStringLiteral("身份已过期");
    return {};
}

void ClientViewModel::refreshTechCoreReading()
{
    QVariantMap next;
    if (heavySeat() && session_.receivesTechCoreMotionState()) {
        static const QStringList difficulties{QStringLiteral("未知值 0"), QStringLiteral("1 级"), QStringLiteral("2 级"),
                                              QStringLiteral("3 级"), QStringLiteral("4 级")};
        static const QStringList positions{QStringLiteral("未知值 0"), QStringLiteral("1 · 初始位置"),
                                           QStringLiteral("2 · 运动中"), QStringLiteral("3 · 已到达对应位姿")};
        static const QStringList putin{QStringLiteral("0 · 未放入"), QStringLiteral("1 · 已放入")};
        static const QStringList move{QStringLiteral("0 · 未平移"), QStringLiteral("1 · 已平移")};
        static const QStringList rotate{QStringLiteral("0 · 未旋转"), QStringLiteral("1 · 已旋转")};
        static const QStringList enemy{QStringLiteral("0 · 当前未在装配"), QStringLiteral("1 · 正在装配非四级"),
                                       QStringLiteral("2 · 正在装配四级")};
        const auto progress = session_.assemblyProgress();
        const auto timeLimit = progress ? progress->timeLimit : std::nullopt;
        // Progress is present for a bound heavy seat even without a logistics sample.
        // The two notifications are independent. Entry is a receipt, not a running timer.
        const auto &state = session_.basicState();
        const auto &result = state.lastAssemblyResult;
        const auto notice = result ? assemblyResultDescription(*result) : QStringLiteral("未收到");
        const auto entry = state.receivedHeavyBufferEntry ? QStringLiteral("已收到") : QStringLiteral("未收到");
        const auto &sample = state.techCoreMotionState;
        const auto issue = seatIdentityIssue();
        const auto *raw = issue.isEmpty() ? fresh(sample) : nullptr;
        // The two durations are reported seconds. Neither a value nor the selectable
        // difficulty establishes which assembly phase is active.
        const auto seconds = [](const std::optional<std::uint32_t> &value) {
            return value ? QStringLiteral("%1 秒").arg(*value) : QStringLiteral("未提供");
        };
        next = {{QStringLiteral("freshness"), issue.isEmpty() ? status(sample) : issue},
                {QStringLiteral("attention"), !issue.isEmpty() || sample.stale},
                {QStringLiteral("timeLimit"), timeLimit ? QStringLiteral("%1 级").arg(*timeLimit) : missing},
                {QStringLiteral("prerequisites"), prerequisiteLabels(progress)},
                {QStringLiteral("limits"), assemblyLimitLabels(progress)},
                {QStringLiteral("changeLimits"), assemblyChangeLabel(progress)},
                {QStringLiteral("upgrade"), assemblyUpgradeLabel(progress)},
                {QStringLiteral("levelFourCompletion"), levelFourCompletionLabel(progress)},
                {QStringLiteral("assemblyResult"), progress ? notice : missing},
                {QStringLiteral("bufferEntry"), progress ? entry : missing},
                {QStringLiteral("difficulty"), raw ? reportedName(raw->maximum_difficulty_level, difficulties) : missing},
                {QStringLiteral("position"), raw ? reportedName(raw->basic_state, positions) : missing},
                {QStringLiteral("putin"), raw ? reportedName(raw->putin_state, putin) : missing},
                {QStringLiteral("move"), raw ? reportedName(raw->move_state, move) : missing},
                {QStringLiteral("rotate"), raw ? reportedName(raw->rotate_state, rotate) : missing},
                {QStringLiteral("enemy"), raw ? reportedName(raw->enemy_core_status, enemy) : missing},
                {QStringLiteral("total"), raw ? seconds(raw->remain_time_all) : missing},
                {QStringLiteral("step"), raw ? seconds(raw->remain_time_step) : missing}};
    }
    if (next == techCoreReading_) return;
    techCoreReading_ = std::move(next);
    emit techCoreReadingChanged();
}

static QString sentrySelectionLabel(domain::SentrySelectionWindow window)
{
    using Window = domain::SentrySelectionWindow;
    switch (window) {
    case Window::NotStarted: return QStringLiteral("尚未开始");
    case Window::Preparation: return QStringLiteral("准备期，须在自检前选择");
    case Window::Closed: return QStringLiteral("已截止");
    case Window::Unknown: return QStringLiteral("时段未知");
    }
    Q_UNREACHABLE();
}

static QString defenseCheck(const domain::BaseDefense &entry)
{
    const auto expected = entry.expected();
    const auto reported = entry.reported();
    const auto control = outpostControlText(entry.control);
    QString defense = entry.status ? QStringLiteral("未知值 %1").arg(*entry.status) : missing;
    if (reported) {
        defense = *reported ? QStringLiteral("有") : QStringLiteral("无");
    }
    auto result = QStringLiteral("条件未知");
    if (expected && reported) {
        result = *reported == *expected ? QStringLiteral("与规则相符") : QStringLiteral("与规则不符，请核对同步");
    }
    return QStringLiteral("%1前哨阵地 %2 · %3基地 100% 防御增益 %4 · %5")
        .arg(entry.site == domain::Team::Red ? QStringLiteral("R ") : QStringLiteral("B "),
             control, entry.allied ? QStringLiteral("己方") : QStringLiteral("对方"), defense, result);
}

QString ClientViewModel::baseDefenseText() const
{
    if (!commanderSeat() || !session_.draftGeneration()) {
        return {};
    }
    const auto *units = fresh(session_.basicState().units);
    if (!units || (!units->base_status && !units->enemy_base_status
                   && !units->outpost_R_status && !units->outpost_B_status)) {
        return {};
    }
    const auto identity = domain::identifyRobot(static_cast<std::uint32_t>(session_.robotId()));
    if (!identity) {
        return {};
    }
    const auto own = identity->team;
    const auto opponent = own == domain::Team::Red ? domain::Team::Blue : domain::Team::Red;
    return defenseCheck(domain::BaseDefense::forSite(*units, own, own)) + QLatin1Char('\n')
        + defenseCheck(domain::BaseDefense::forSite(*units, own, opponent));
}

QString ClientViewModel::sentryStockText() const
{
    const auto policy = session_.sentryIntervention();
    if (!policy) return {};
    const auto title = QStringLiteral("己方哨兵 %1 · ").arg(session_.robotId() == 6 ? 7 : 107);
    auto text = title;
    if (policy->stock)
        text += QStringLiteral("血量 %1 · 剩余累计发弹量 %2")
                    .arg(number(policy->stock->health), number(policy->stock->cumulativeAmmo));
    else
        text += policy->stockStale ? QStringLiteral("全局单位数据已过期") : QStringLiteral("等待全局单位数据");
    if (policy->supplyIfUnclaimed)
        text += QStringLiteral("。己方补给区若从未领取，已累积 %1 发。实际未领量未知，与付费补弹分开。")
                    .arg(*policy->supplyIfUnclaimed);
    return text;
}

QVariantMap ClientViewModel::sentryPostureChecks() const
{
    using Comparison = domain::SentryIntervention::Comparison;
    const auto policy = session_.sentryIntervention();
    if (!policy) return {};
    QVariantMap result;
    for (const auto id : domain::sentryCommands) {
        if (!domain::SentryIntervention::switchesPosture(id)) continue;
        QString detail;
        switch (policy->comparePosture(id)) {
        case Comparison::Matches:
            detail = QStringLiteral("当前姿态和强化标记已相符，不代表指令已执行。");
            break;
        case Comparison::DifferentPosture:
            detail = QStringLiteral("与当前姿态不同。");
            break;
        case Comparison::DifferentPower:
            detail = QStringLiteral("姿态相同，强化标记不同。");
            break;
        case Comparison::Unknown:
            detail = QStringLiteral("缺少可判读的最新姿态或强化信息。");
            break;
        }
        result.insert(QString::number(id), sentryCommandLabel(id) + QStringLiteral(" · ") + detail);
    }
    return result;
}

QVariantList ClientViewModel::sentryCommands() const
{
    using Policy = domain::SentryIntervention;
    QVariantList commands;
    for (const auto id : domain::sentryCommands) {
        const auto detail = Policy::switchesPosture(id)
            ? QStringLiteral("姿态切换冷却 %1 秒，剩余时间未知。").arg(Policy::postureCooldownSeconds)
            : QStringLiteral("操作本身的费用和条件需另核。");
        commands.append(QVariantMap{{QStringLiteral("label"), sentryCommandLabel(id)},
                                    {QStringLiteral("id"), id}, {QStringLiteral("detail"), detail}});
    }
    return commands;
}

static QString sentryCostText(const domain::SentryIntervention &policy,
                              const domain::SentryIntervention::Totals &cost)
{
    const auto comparison = [&](std::uint32_t amount) {
        const auto difference = policy.shortfall(amount);
        if (!difference) return QStringLiteral("余额未知");
        return *difference ? QStringLiteral("还差 %1").arg(*difference) : QStringLiteral("余额足够");
    };
    return QStringLiteral("基本费用 %1 金币。自动合计 %2（%3），半自动合计 %4（%5）。")
        .arg(cost.base).arg(cost.automatic).arg(comparison(cost.automatic))
        .arg(cost.semiAutomatic).arg(comparison(cost.semiAutomatic));
}

static QString sentryHealQuote(const domain::SentryIntervention &policy)
{
    const auto totals = policy.healTotals();
    if (!totals) return QStringLiteral("缺少有效比赛剩余时间，远程回血基本费用与合计未知。");
    return QStringLiteral("远程回血") + sentryCostText(policy, *totals);
}

QVariantMap ClientViewModel::sentryAmmoTotals() const
{
    const auto policy = session_.sentryIntervention();
    if (!policy) return {};
    QVariantMap result;
    for (const auto command : {1u, 3u}) {
        const auto quote = policy->minimumAmmo(command);
        if (!quote) continue;
        auto text = QStringLiteral("仅按 17 mm 最小一档 %1 发估算，").arg(quote->rounds)
            + sentryCostText(*policy, quote->cost);
        if (command == 3)
            text += QStringLiteral("须脱战，成功后 %1 秒生效。").arg(domain::RemoteAmmo::delaySeconds);
        else
            text += QStringLiteral("须激活可兑换的增益点。");
        result.insert(QString::number(command), text + QStringLiteral("实际发数、方式与资格未知，不发送指令。"));
    }
    return result;
}

void ClientViewModel::refreshSentryReading()
{
    QString surcharge;
    QString healTotal;
    if (const auto policy = session_.sentryIntervention()) {
        healTotal = sentryHealQuote(*policy);
        const auto shortfall = policy->automaticShortfall();
        const auto comparison = !shortfall ? QStringLiteral("余额未知")
            : *shortfall ? QStringLiteral("还差 %1").arg(*shortfall) : QStringLiteral("附加费已够");
        surcharge = QStringLiteral("当前金币 %1  ·  自动另付 %2（%3）  ·  半自动附加费 %4")
                        .arg(policy->balance ? QString::number(*policy->balance) : QStringLiteral("未知"))
                        .arg(policy->automaticFee).arg(comparison).arg(policy->semiAutomaticFee);
    }
    if (surcharge != sentrySurcharge_ || healTotal != sentryHealTotal_) {
        sentryHealTotal_ = std::move(healTotal);
        sentrySurcharge_ = std::move(surcharge);
        emit sentrySurchargeChanged();
    }

    QVariantMap next;
    if (commanderSeat() && session_.receivesSentryStatus()) {
        const auto &state = session_.basicState();
        const auto &sample = state.sentryStatus;
        const auto issue = seatIdentityIssue();
        const auto freshness = issue.isEmpty() ? status(sample) : issue;

        // Expired values stay in the session for diagnostics, never as current readings.
        const auto *raw = fresh(sample);
        auto posture = missing;
        if (raw) {
            if (const auto known = raw->posture()) {
                switch (*known) {
                case domain::SentryPosture::Attack: posture = QStringLiteral("进攻"); break;
                case domain::SentryPosture::Defense: posture = QStringLiteral("防御"); break;
                case domain::SentryPosture::Movement: posture = QStringLiteral("移动"); break;
                }
            } else {
                posture = raw->posture_id ? QStringLiteral("未知值 %1").arg(*raw->posture_id)
                                          : QStringLiteral("未提供");
            }
        }
        const auto flag = [](const std::optional<bool> &value) {
            return value ? number(value) : QStringLiteral("未提供");
        };
        next = {{QStringLiteral("freshness"), freshness},
                {QStringLiteral("attention"), !issue.isEmpty() || sample.stale},
                {QStringLiteral("selectionWindow"), sentrySelectionLabel(session_.sentrySelectionWindow())},
                {QStringLiteral("posture"), posture},
                {QStringLiteral("weakened"), raw ? flag(raw->is_weakened) : missing},
                {QStringLiteral("powered"), raw ? flag(raw->is_powered) : missing}};
    }
    if (next == sentryReading_) return;
    sentryReading_ = std::move(next);
    emit sentryReadingChanged();
}

static const QStringList &dartTargetLabels()
{
    static const QStringList targets{
        QStringLiteral("未知值 0"), QStringLiteral("前哨站"), QStringLiteral("基地固定目标"),
        QStringLiteral("基地随机固定目标"), QStringLiteral("基地随机移动目标"), QStringLiteral("基地末端移动目标")};
    return targets;
}

QStringList ClientViewModel::dartTargets() const
{
    return dartTargetLabels().mid(1);
}

QString ClientViewModel::dartNotices() const
{
    if (!commanderSeat() || !session_.receivesDartStatus() || !session_.draftGeneration()) return {};
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(session_.robotId()));
    if (!receiver) return {};
    const auto &state = session_.basicState();
    QStringList lines;
    if (const auto &hit = state.lastDartHit) {
        const bool own = hit->team == receiver->team;
        const auto team = hit->team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
        lines.append(QStringLiteral("最近命中 · %1（%2）命中%3")
            .arg(own ? QStringLiteral("己方") : QStringLiteral("对方"), team,
                 dartTargetLabels().value(static_cast<int>(hit->target))));
        // A hit has no opening ID. Never turn it into a target change permission.
        if (own && hit->target == domain::DartHitTarget::Outpost)
            lines.last() += QStringLiteral(" · 无法关联本次开闸，改选资格未知");
    }
    if (state.receivedOpponentDartGateOpened) {
        const auto other = receiver->team == domain::Team::Red ? QStringLiteral("蓝方") : QStringLiteral("红方");
        lines.append(QStringLiteral("曾收到对方（%1）开闸通知，当前门态以各自同步为准").arg(other));
    }
    return lines.join(QLatin1Char('\n'));
}

QString ClientViewModel::checkDartTarget(int target) const
{
    using Change = domain::DartTargetChange;
    switch (session_.dartTargetChange(target)) {
    case Change::Unchanged: return QStringLiteral("与当前目标相同，无需改选。");
    case Change::BeforeOpening: return QStringLiteral("闸门关闭。规则允许在开闸前选定目标，剩余机会未知。");
    case Change::Opening: return QStringLiteral("闸门开启中，开闸前的选择时段已过。");
    case Change::OutpostHitRequired:
        return QStringLiteral("本次开闸须已命中前哨站且尚未改选，限改一次。当前资格未知。");
    case Change::Locked: return QStringLiteral("闸门已开启且当前为基地目标，本次不能改选。");
    case Change::Unknown: break;
    }
    return QStringLiteral("缺少有效的目标或闸门状态，改选条件未知。");
}

static QString describeDartWindow(domain::DartLimits limits)
{
    using Phase = domain::DartLimits::Phase;
    using Gate = domain::DartLimits::Gate;
    QString phase;
    switch (limits.phase) {
    case Phase::Unknown: phase = QStringLiteral("比赛条件未知。"); break;
    case Phase::OutsideMatch: phase = QStringLiteral("非比赛阶段，不能开闸或发射。"); break;
    case Phase::Paused: phase = QStringLiteral("比赛暂停，暂停操作。"); break;
    case Phase::BeforeFirstGrant: phase = QStringLiteral("尚未产生首次开闸机会。"); break;
    case Phase::GrantReached: break;
    }
    switch (limits.gate) {
    case Gate::Closed:
        if (limits.phase == Phase::GrantReached)
            phase += QStringLiteral("实际可用次数未知，首次关闸后冷却 %1 秒，剩余未知。")
                         .arg(limits.firstCloseCooldown);
        return phase + QStringLiteral("闸门关闭，不能发射。");
    case Gate::Opening: return phase + QStringLiteral("闸门开启中，不能重复开闸，禁止发射。");
    case Gate::Open:
        return phase + QStringLiteral("已开闸，不能重复开闸。完全开启后发射窗 %1 秒、检测窗 %2 秒，剩余时间未知。")
                           .arg(limits.launchWindow).arg(limits.detectionWindow);
    case Gate::Unknown: return phase + QStringLiteral("闸门状态未知，无法确认开闸和发射条件。");
    }
    return phase;
}

static QString describeDartLimits(domain::DartLimits limits)
{
    using Movement = domain::DartLimits::Movement;
    const auto window = describeDartWindow(limits);
    switch (limits.movement) {
    case Movement::MustStop:
        return window + QStringLiteral("命中须等检测模块完成移动并静止。完成状态未知，请看裁判系统选手端。");
    case Movement::NotRequired:
        return window + QStringLiteral("当前目标无移动完成要求。");
    case Movement::UnknownTarget:
        return window + QStringLiteral("目标待确认，移动条件未知。");
    }
    return window;
}

void ClientViewModel::refreshDartReading()
{
    const auto limits = commanderSeat() ? describeDartLimits(session_.dartLimits()) : QString{};
    if (limits != dartLimitsText_) {
        dartLimitsText_ = limits;
        emit dartLimitsChanged();
    }
    QVariantMap next;
    if (commanderSeat() && session_.receivesDartStatus()) {
        const auto &targets = dartTargetLabels();
        static const QStringList gates{QStringLiteral("关闭"), QStringLiteral("开启中"), QStringLiteral("已开启")};
        const auto &sample = session_.basicState().dartStatus;
        const auto generated = session_.dartOpportunitiesGenerated();
        const auto issue = seatIdentityIssue();
        const auto *raw = issue.isEmpty() ? fresh(sample) : nullptr;
        next = {{QStringLiteral("freshness"), issue.isEmpty() ? status(sample) : issue},
                {QStringLiteral("attention"), !issue.isEmpty() || sample.stale},
                {QStringLiteral("target"), raw ? reportedName(raw->target_id, targets) : missing},
                {QStringLiteral("gate"), raw ? reportedName(raw->open, gates) : missing},
                {QStringLiteral("generated"), generated ? QStringLiteral("累计产生 %1 次").arg(*generated)
                                                       : QStringLiteral("累计产生未知")}};
    }
    if (next == dartReading_) return;
    dartReading_ = std::move(next);
    emit dartReadingChanged();
}

void ClientViewModel::refreshSentryResultReading()
{
    QVariantMap next;
    if (commanderSeat() && session_.receivesSentryCtrlResult()) {
        const auto &results = session_.basicState().sentryResults;
        const auto issue = seatIdentityIssue();
        QVariantList items;
        for (auto it = results.history.crbegin(); it != results.history.crend(); ++it)
            items.append(sentryResultItem(*it));
        next = {{QStringLiteral("freshness"), issue.isEmpty() ? status(results.latest) : issue},
                {QStringLiteral("attention"), !issue.isEmpty()},
                {QStringLiteral("count"), QString::number(results.count)},
                {QStringLiteral("items"), items}};
    }
    if (next == sentryResultReading_) return;
    sentryResultReading_ = std::move(next);
    emit sentryResultReadingChanged();
}

void ClientViewModel::refreshRuneReading()
{
    QVariantMap next;
    if (infantrySeat() && session_.receivesRuneStatus()) {
        const auto &sample = session_.basicState().rune;
        const auto *reading = fresh(sample);
        const bool invalidArms = reading && reading->armsState() == domain::RuneArms::OutOfRange;
        QString arms = missing;
        if (reading) {
            const auto count = reading->raw().activated_arms;
            arms = count ? QStringLiteral("%1 个").arg(*count) : QStringLiteral("未提供");
            if (invalidArms) arms += QStringLiteral(" · 超出范围");
        }
        next = {{QStringLiteral("freshness"), status(sample)},
                {QStringLiteral("stale"), sample.stale},
                {QStringLiteral("status"), reading ? runeStatusText(*reading) : missing},
                {QStringLiteral("arms"), arms},
                {QStringLiteral("invalidArms"), invalidArms},
                {QStringLiteral("average"), reading ? runeAverageText(*reading) : missing},
                {QStringLiteral("validScore"), reading && reading->validAverage().has_value()}};
    }
    if (next == runeReading_) return;
    runeReading_ = std::move(next);
    emit runeReadingChanged();
}

QString ClientViewModel::runeEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastActivatedRune.has_value());
}

QString ClientViewModel::runeEventSummary() const
{
    const auto &rune = session_.basicState().lastActivatedRune;
    return rune ? activatedRuneText(*rune) : QString{};
}

QString ClientViewModel::runeResultEventStatus() const
{
    const auto &state = session_.basicState();
    return eventStatus(state, state.lastLargeRuneResult.has_value());
}

QString ClientViewModel::runeResultEventSummary() const
{
    const auto &result = session_.basicState().lastLargeRuneResult;
    return result ? largeRuneResultText(*result) : QString{};
}

QString ClientViewModel::injuryStatusText() const
{
    const auto &state = session_.basicState();
    return robotSampleStatus(state, state.robotInjury);
}

QString ClientViewModel::injurySummary() const
{
    const auto &state = session_.basicState();
    const auto *data = fresh(state.robotInjury);
    if (!data || !fresh(state.robotStatic)) return {};
    const QString killer = data->killer_id == 0 ? QStringLiteral("未检测到（0）") : number(data->killer_id);
    return QStringList{
        QStringLiteral("累计受伤 %1  ·  击杀者 ID %2").arg(number(data->total_damage), killer),
        QStringLiteral("撞击 %1  ·  17mm 弹丸 %2  ·  42mm 弹丸 %3  ·  飞镖溅射 %4")
            .arg(number(data->collision_damage), number(data->small_projectile_damage),
                 number(data->large_projectile_damage), number(data->dart_splash_damage)),
        QStringLiteral("模块离线 %1  ·  异常离线 %2  ·  判罚 %3  ·  服务器强制战亡 %4")
            .arg(number(data->module_offline_damage), number(data->offline_damage),
                 number(data->penalty_damage), number(data->server_kill_damage))
    }.join(QLatin1Char('\n'));
}

QString ClientViewModel::respawnStatusText() const
{
    const auto &state = session_.basicState();
    return robotSampleStatus(state, state.robotRespawn);
}

QString ClientViewModel::respawnSummary() const
{
    const auto *data = freshRespawn(session_.basicState());
    if (!data) return {};
    return QStringLiteral("待复活 %1  ·  读条进度 %2 / %3\n免费复活 %4  ·  付费复活 %5  ·  所需金币 %6")
        .arg(number(data->is_pending_respawn), number(data->current_respawn_progress),
             number(data->total_respawn_progress), number(data->can_free_respawn),
             number(data->can_pay_for_respawn), number(data->gold_cost_for_respawn));
}

double ClientViewModel::respawnProgressRatio() const
{
    const auto *data = freshRespawn(session_.basicState());
    if (!data || !data->current_respawn_progress || data->total_respawn_progress.value_or(0) == 0)
        return -1;
    return static_cast<double>(*data->current_respawn_progress) / *data->total_respawn_progress;
}

QString ClientViewModel::respawnLife() const
{
    const auto *identity = fresh(session_.basicState().robotStatic);
    if (!identity) return QStringLiteral("等待本机器人静态状态");
    QString detail = QStringLiteral("静态存活状态：") + enumeration(identity->alive_state,
        {QStringLiteral("未知"), QStringLiteral("存活"), QStringLiteral("战亡")});
    if (identity->alive_state != 1 && respawnProgressRatio() >= 1)
        detail += QStringLiteral("  ·  读条已满，等待静态状态确认存活");
    return detail;
}

QString ClientViewModel::moduleSummary() const
{
    return QStringLiteral("装甲为协议提供的整体模块状态，不代表四块装甲分别在线。\n"
                          "42mm 安装权限独立于测速模块状态；不适用项不计作离线故障。");
}

QVariantList ClientViewModel::buildModuleRows() const
{
    using Role = domain::RobotRole;
    using Data = domain::RobotModuleData;
    // RMUC, fabrication specification table 3-3, PDF 47-48. Role applicability
    // describes the configured module set, never an inferred received value.
    constexpr unsigned heavy = 1, infantry = 2, aerial = 4, sentry = 8, dart = 16, radar = 32;
    constexpr unsigned all = heavy | infantry | aerial | sentry | dart | radar;
    constexpr unsigned ground = heavy | infantry | sentry;
    struct Field {
        const char *name;
        const char *label;
        std::optional<std::uint32_t> Data::*member;
        unsigned roles;
        bool permission = false;
    };
    static constexpr std::array<Field, 11> fields{{
        {"power_manager", "电源管理", &Data::power_manager, all},
        {"rfid", "RFID / 场地交互", &Data::rfid, ground},
        {"light_strip", "灯条", &Data::light_strip, ground},
        {"small_shooter", "17mm 测速", &Data::small_shooter, infantry | sentry},
        {"big_shooter", "42mm 测速", &Data::big_shooter, heavy},
        {"uwb", "定位", &Data::uwb, ground},
        {"armor", "装甲模块（整体）", &Data::armor, ground},
        {"video_transmission", "图传模块", &Data::video_transmission, ground | aerial},
        {"capacitor", "电容", &Data::capacitor, ground},
        {"main_controller", "主控", &Data::main_controller, all},
        {"modular_42mm", "模块化 42mm 安装权限", &Data::modular_42mm, heavy, true}
    }};
    const auto &sample = session_.basicState().robotModule;
    const auto *identity = fresh(session_.basicState().robotStatic);
    // Only a current matching static identity grants role context; robot_type's
    // fallback is not used to bypass the configured receive identity gate.
    const auto robot = identity && identity->robot_id == static_cast<std::uint32_t>(session_.robotId())
        ? domain::identifyRobot(*identity->robot_id) : std::nullopt;
    unsigned role = 0;
    if (robot) {
        switch (robot->role) {
        case Role::Heavy: role = heavy; break;
        case Role::Infantry: role = infantry; break;
        case Role::Aerial: role = aerial; break;
        case Role::Sentry: role = sentry; break;
        case Role::Dart: role = dart; break;
        case Role::Radar: role = radar; break;
        default: break;
        }
    }
    QVariantList rows;
    for (const auto &field : fields) {
        const auto value = sample.value ? (*sample.value).*field.member : std::nullopt;
        const bool applicable = (field.roles & role) != 0;
        QString state, text;
        if (!role) {
            state = QStringLiteral("waiting_identity"); text = QStringLiteral("等待本机器人身份");
        } else if (!applicable) {
            state = QStringLiteral("not_applicable"); text = QStringLiteral("不适用");
            if (value && !sample.stale) text += QStringLiteral("（收到原值 %1）").arg(*value);
        } else if (sample.stale) {
            state = QStringLiteral("stale"); text = QStringLiteral("数据已过期");
        } else if (!value) {
            state = QStringLiteral("missing"); text = QStringLiteral("未收到");
        } else if (field.permission) {
            state = *value ? QStringLiteral("permission_granted") : QStringLiteral("permission_denied");
            text = *value ? QStringLiteral("拥有安装权限（1）") : QStringLiteral("未拥有安装权限（0）");
        } else {
            const std::array<QString, 3> states{QStringLiteral("offline"), QStringLiteral("online"), QStringLiteral("installation_invalid")};
            const std::array<QString, 3> labels{QStringLiteral("离线（0）"), QStringLiteral("在线（1）"), QStringLiteral("安装不规范，视为离线（2）")};
            state = states.at(*value); text = labels.at(*value);
        }
        rows.append(QVariantMap{{"field", QString::fromLatin1(field.name)},
            {"label", QString::fromUtf8(field.label)}, {"state", state}, {"text", text},
            {"applicable", role ? QVariant(applicable) : QVariant()},
            {"value", value ? QVariant::fromValue(*value) : QVariant()}});
    }
    return rows;
}

void ClientViewModel::refreshOverviewRows()
{
    auto modules = buildModuleRows();
    auto topics = buildTopicRows(false);
    const bool moduleChange = modules != moduleRows_;
    const bool topicChange = topics != visibleTopicRows_;
    if (moduleChange) moduleRows_ = std::move(modules);
    if (topicChange) visibleTopicRows_ = std::move(topics);
    if (moduleChange) emit moduleRowsChanged();
    if (topicChange) emit visibleTopicRowsChanged();
}

QVariantList ClientViewModel::topicStates() const
{
    // Diagnostic snapshots must still observe every sample's actual receipt time.
    return buildTopicRows(true);
}

QVariantList ClientViewModel::buildTopicRows(bool includeTiming) const
{
    const auto topicEntry = [includeTiming](const QString &topic, const auto &sample) {
        QVariantMap row{{QStringLiteral("topic"), topic}, {QStringLiteral("state"), status(sample)},
                        {QStringLiteral("received"), sample.value.has_value()},
                        {QStringLiteral("stale"), sample.stale}};
        if (includeTiming)
            row.insert(QStringLiteral("receivedAtMs"), static_cast<qlonglong>(sample.receivedAtMs));
        return row;
    };
    const auto &state = session_.basicState();
    QVariantList entries{topicEntry(QStringLiteral("GameStatus"), state.game),
            topicEntry(QStringLiteral("GlobalUnitStatus"), state.units),
            topicEntry(QStringLiteral("GlobalLogisticsStatus"), state.logistics),
            topicEntry(QStringLiteral("GlobalSpecialMechanism"), state.globalSpecialMechanism),
            topicEntry(QStringLiteral("Event"), state.event),
            topicEntry(QStringLiteral("RobotStaticStatus"), state.robotStatic),
            topicEntry(QStringLiteral("RobotDynamicStatus"), state.robotDynamic),
            topicEntry(QStringLiteral("RobotModuleStatus"), state.robotModule),
            topicEntry(QStringLiteral("RobotInjuryStat"), state.robotInjury),
            topicEntry(QStringLiteral("RobotRespawnStatus"), state.robotRespawn)};
    if (session_.receivesRuneStatus())
        entries.append(topicEntry(QStringLiteral("RuneStatusSync"), state.rune));
    if (session_.receivesPerformanceSelection())
        entries.append(topicEntry(QStringLiteral("RobotPerformanceSelectionSync"), state.performanceSelection));
    if (domain::isHeavySeat(session_.seat(), session_.robotId()))
        entries.append(topicEntry(QStringLiteral("Buff"), state.lastBuff));
    if (session_.receivesTechCoreMotionState())
        entries.append(topicEntry(QStringLiteral("TechCoreMotionStateSync"), state.techCoreMotionState));
    if (domain::isOperatorSeat(session_.seat(), session_.robotId())) {
        entries.append(topicEntry(QStringLiteral("PenaltyInfo"), state.penaltyInfo));
        entries.append(topicEntry(QStringLiteral("CustomByteBlock"), state.customByteBlock));
    }
    if (session_.receivesOwnPosition())
        entries.append(topicEntry(QStringLiteral("RobotPosition"), state.robotPosition.sample));
    if (session_.receivesSentryPosition())
        entries.append(topicEntry(QStringLiteral("RobotPosition"), state.sentryPosition.sample));
    if (session_.receivesSentryStatus())
        entries.append(topicEntry(QStringLiteral("SentryStatusSync"), state.sentryStatus));
    if (session_.receivesSentryCtrlResult())
        entries.append(topicEntry(QStringLiteral("SentryCtrlResult"), state.sentryResults.latest));
    if (session_.receivesDartStatus())
        entries.append(topicEntry(QStringLiteral("DartSelectTargetStatusSync"), state.dartStatus));
    return entries;
}

QVariantMap ClientViewModel::basicEvidence() const
{
    return {{QStringLiteral("mode"), modeText()}, {QStringLiteral("source"), sourceText()},
            {QStringLiteral("connection"), connectionText()}, {QStringLiteral("active"), active()},
            {QStringLiteral("health"), healthText()}, {QStringLiteral("dynamic"), dynamicSummary()},
            {QStringLiteral("identity"), robotIdentityText()}, {QStringLiteral("static"), staticSummary()},
            {QStringLiteral("game"), gameText()}, {QStringLiteral("gameSummary"), gameSummary()},
            {QStringLiteral("economy"), economyText()}, {QStringLiteral("logistics"), logisticsSummary()},
            {QStringLiteral("units"), unitsSummary()}, {QStringLiteral("topics"), topicStates()},
            {QStringLiteral("mechanismStatus"), mechanismStatusText()}, {QStringLiteral("mechanismSummary"), mechanismSummary()},
            {QStringLiteral("eliminationEventStatus"), eliminationEventStatus()},
            {QStringLiteral("eliminationEventSummary"), eliminationEventSummary()},
            {QStringLiteral("assemblyResultEventStatus"), assemblyResultEventStatus()},
            {QStringLiteral("assemblyResultEventSummary"), assemblyResultEventSummary()},
            {QStringLiteral("heavyBufferEventStatus"), heavyBufferEventStatus()},
            {QStringLiteral("heavyBufferEventSummary"), heavyBufferEventSummary()},
            {QStringLiteral("moduleInstalledEventStatus"), moduleInstalledEventStatus()},
            {QStringLiteral("moduleInstalledEventSummary"), moduleInstalledEventSummary()},
            {QStringLiteral("destroyedOutpostEventStatus"), destroyedOutpostEventStatus()},
            {QStringLiteral("destroyedOutpostEventSummary"), destroyedOutpostEventSummary()},
            {QStringLiteral("stoppedOutpostEventStatus"), stoppedOutpostEventStatus()},
            {QStringLiteral("stoppedOutpostEventSummary"), stoppedOutpostEventSummary()},
            {QStringLiteral("baseArmorEventStatus"), baseArmorEventStatus()},
            {QStringLiteral("baseArmorEventSummary"), baseArmorEventSummary()},
            {QStringLiteral("eventHistorySummary"), eventHistorySummary()},
            {QStringLiteral("outpostEventStatus"), outpostEventStatus()}, {QStringLiteral("outpostEventSummary"), outpostEventSummary()},
            {QStringLiteral("baseEventStatus"), baseEventStatus()}, {QStringLiteral("baseEventSummary"), baseEventSummary()},
            {QStringLiteral("runeEventStatus"), runeEventStatus()}, {QStringLiteral("runeEventSummary"), runeEventSummary()},
            {QStringLiteral("runeResultEventStatus"), runeResultEventStatus()}, {QStringLiteral("runeResultEventSummary"), runeResultEventSummary()},
            {QStringLiteral("diagnostic"), diagnosticText()},
            {QStringLiteral("injuryStatus"), injuryStatusText()}, {QStringLiteral("injurySummary"), injurySummary()},
            {QStringLiteral("respawnStatus"), respawnStatusText()}, {QStringLiteral("respawnSummary"), respawnSummary()},
            {QStringLiteral("respawnLife"), respawnLife()},
            {QStringLiteral("moduleStatus"), moduleStatusText()},
            {QStringLiteral("modulesSummary"), moduleSummary()}, {QStringLiteral("moduleRows"), moduleRows()},
            {QStringLiteral("selfCheck"), selfCheckRows()}, {QStringLiteral("selfCheckSummary"), selfCheckSummary()}};
}

QString ClientViewModel::startupError() const { return startupError_; }
QString ClientViewModel::logPath() const { return logPath_; }

void ClientViewModel::start()
{
    if (canStart()) session_.start();
}

void ClientViewModel::stop() { session_.stop(); }

void ClientViewModel::requestBusinessAction() { session_.requestBusinessAction(); }

} // namespace rm27::presentation
