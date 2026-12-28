#include "ClientViewModel.h"
#include "domain/CustomControl.h"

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
        return QStringLiteral("第 %1 局比赛中，身份与阶段已核对，%2")
            .arg(*session.basicState().game.value->current_round)
            .arg(session.hasOperationGrant(domain::Operation::CustomControl)
                     ? QStringLiteral("可手动确认单次输入")
                     : QStringLiteral("发送未开放，未配置重装控制许可"));
    }
    return {};
}

// fromHex 会跳过非法字符，控制输入须先逐位校验，禁止静默删改或截断。
struct ManualBytes {
    QByteArray data;
    QString error;
};

ManualBytes parseControlBytes(const QString &hex)
{
    QByteArray digits;
    for (const auto ch : hex) {
        if (ch == u' ') {
            continue;
        }
        const auto c = ch.toLatin1();
        if (!(c >= '0' && c <= '9') && !(c >= 'a' && c <= 'f') && !(c >= 'A' && c <= 'F')) {
            return {{}, QStringLiteral("请只输入十六进制数字和空格。")};
        }
        if (digits.size() >= 2 * domain::customControlMaxDataBytes) {
            return {{}, QStringLiteral("最多 %1 字节，超长不会截断。").arg(domain::customControlMaxDataBytes)};
        }
        digits.append(c);
    }
    if (digits.size() % 2 != 0 || (digits.isEmpty() && !hex.isEmpty())) {
        return {{}, QStringLiteral("请成对输入十六进制数字，空块请清空输入。")};
    }
    return {QByteArray::fromHex(digits), {}};
}

} // namespace

QVariantMap ClientViewModel::inspectHeavyControl(const QString &hex) const
{
    const auto parsed = parseControlBytes(hex);
    const auto detail = parsed.error.isEmpty()
        ? QStringLiteral("待发 %1 字节 · %2").arg(parsed.data.size()).arg(parsed.data.isEmpty()
              ? QStringLiteral("显式空块") : QString::fromLatin1(parsed.data.toHex(' ')))
        : parsed.error;
    return {{QStringLiteral("ok"), parsed.error.isEmpty()}, {QStringLiteral("detail"), detail}};
}

QString ClientViewModel::sendHeavyControlOnce(const QString &context, const QString &hex)
{
    const auto parsed = parseControlBytes(hex);
    if (!parsed.error.isEmpty()) {
        return parsed.error;
    }
    const auto error = session_.sendHeavyControlOnce(context.toULongLong(), parsed.data);
    return error.isEmpty()
        ? QStringLiteral("已将 %1 字节交给 MQTT，机端接收与动作待核。").arg(parsed.data.size())
        : error;
}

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
                {QStringLiteral("configured"), session_.hasOperationGrant(spec.action)},
                {QStringLiteral("protocolReady"), spec.protocolGap == nullptr},
                {QStringLiteral("protocolGap"), spec.protocolGap ? QString::fromUtf8(spec.protocolGap) : QString{}}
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
    connect(&session_, &application::ClientSession::commandsChanged, this, &ClientViewModel::commandsChanged);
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
    const bool allowed = heavySeat() && !preview()
        && session_.heavyControlState() == application::HeavyControlState::MatchInProgress
        && session_.hasOperationGrant(domain::Operation::CustomControl);
    if (heavyControlText_ != text || canSendHeavyControl_ != allowed) {
        canSendHeavyControl_ = allowed;
        heavyControlText_ = text;
        emit heavyControlChanged();
    }
}

} // namespace rm27::presentation
