#include "ClientViewModel.h"

namespace rm27::presentation {

namespace {

// 阶段和身份只在会话中判定。仅在该状态保证字段存在时读取原始编号。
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

QVariantList ClientViewModel::operationPermissions() const
{
    QVariantList rows;
    if (preview()) {
        return rows;
    }
    for (const auto &spec : domain::operationSpecs) {
        if (session_.seat() == spec.seat) {
            rows.append(QVariantMap{
                {QStringLiteral("key"), QString::fromLatin1(spec.key)},
                {QStringLiteral("title"), QString::fromUtf8(spec.title)},
                {QStringLiteral("configured"), session_.hasOperationGrant(spec.action)}
            });
        }
    }
    return rows;
}

QString ClientViewModel::operationAccessError(const QString &key) const
{
    const auto *spec = domain::operationForKey(key.toStdString());
    return spec ? session_.operationAccessError(spec->action) : QStringLiteral("未知操作名。");
}

QString ClientViewModel::seatIdentityIssue() const
{
    if (session_.identityRejected()) {
        return session_.rejectedRobotId() ? QStringLiteral("身份不符") : QStringLiteral("缺少编号");
    }
    if (session_.basicState().robotStatic.stale) {
        return QStringLiteral("身份已过期");
    }
    return {};
}

void ClientViewModel::bindOperatorState()
{
    // 失焦会单独作废草稿，不必等到下一帧遥测才清空输入。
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
}

void ClientViewModel::refreshDraftContext()
{
    const bool operatorView = commanderSeat() || heavySeat();
    const auto generation = operatorView ? session_.draftGeneration() : 0;
    const auto next = generation ? QString::number(generation) : QString{};
    if (draftContext_ != next) {
        draftContext_ = next;
        emit draftContextChanged();
    }
}

void ClientViewModel::refreshHeavyControl()
{
    // 资源变化和控制阶段不是一一对应关系，控制提示相同也要刷新余额。
    refreshHeavyResources();
    const auto text = heavySeat() ? describeHeavyControl(session_) : QString{};
    if (heavyControlText_ != text) {
        heavyControlText_ = text;
        emit heavyControlChanged();
    }
}

} // namespace rm27::presentation
