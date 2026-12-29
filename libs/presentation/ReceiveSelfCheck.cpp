#include "ClientViewModel.h"

#include "ReceiveCheck.h"
#include "domain/PositionAccess.h"

#include <utility>

namespace rm27::presentation {
namespace {

QString stateLabel(const QString &state)
{
    if (state == "ready") {
        return QStringLiteral("就绪");
    }
    if (state == "partial") {
        return QStringLiteral("部分就绪");
    }
    if (state == "reported") {
        return QStringLiteral("已收到");
    }
    if (state == "stale") {
        return QStringLiteral("过期");
    }
    if (state == "error") {
        return QStringLiteral("异常");
    }
    if (state == "not_applicable") {
        return QStringLiteral("不适用");
    }
    if (state == "unverified") {
        return QStringLiteral("未验证");
    }
    if (state == "stopped") {
        return QStringLiteral("已停止");
    }
    return QStringLiteral("未收到");
}

QVariantMap item(const QString &id, const QString &label, const QString &state, const QString &reason)
{
    const auto stateText = stateLabel(state);
    return {{"id", id}, {"label", label}, {"state", state}, {"stateText", stateText}, {"reason", reason},
            {"text", label + QStringLiteral("：") + stateText + QStringLiteral(" · ") + reason}};
}

ReceiveCheck checkMqtt(const application::ClientSession &session)
{
    using State = domain::ConnectionState;
    const auto connection = session.connectionState();
    if (connection == State::Connected) {
        if (session.hasDeniedSubscriptions()) {
            return {"partial", session.connectionDetail()};
        }
        return {"ready", QStringLiteral("已确认全部订阅，各项数据另外检查。")};
    }
    if (connection == State::RetryWaiting || connection == State::Unavailable) {
        return {"error", session.connectionDetail()};
    }
    return {session.active() ? "missing" : "stopped", session.connectionDetail()};
}

ReceiveCheck checkIdentity(const application::ClientSession &session)
{
    if (!session.active()) {
        return {"stopped", QStringLiteral("数据源未运行，身份与旧数据已清除。")};
    }
    if (session.identityRejected()) {
        const auto rejected = session.rejectedRobotId();
        const auto received = rejected ? QString::number(*rejected) : QStringLiteral("未提供");
        return {"error", QStringLiteral("配置 ID %1，静态报文 ID %2；机器人相对数据已清除。")
                             .arg(session.robotId()).arg(received)};
    }
    const auto &identity = session.basicState().robotStatic;
    if (identity.stale) {
        return {"stale", QStringLiteral("匹配静态身份超过本机 3 秒时效，不能沿用旧身份判定模块就绪。")};
    }
    if (identity.value && identity.value->robot_id == static_cast<std::uint32_t>(session.robotId())) {
        return {"ready", QStringLiteral("新鲜静态报文匹配配置 ID %1；这不证明官方席位授权。").arg(session.robotId())};
    }
    return {"missing", QStringLiteral("等待本会话的 RobotStaticStatus 匹配配置 ID %1。").arg(session.robotId())};
}

ReceiveCheck checkModule(const QVariantMap &module, const ReceiveCheck &identity, bool infantry)
{
    if (identity.state != "ready") {
        return {identity.state, QStringLiteral("先取得本会话新鲜且匹配的静态身份。")};
    }
    const auto state = module.value("state").toString();
    const bool permission = module.value("field").toString() == "modular_42mm";
    if (state == "not_applicable") {
        return {state, QStringLiteral("本机器人角色不适用，不计作模块故障。")};
    }
    if (state == "stale") {
        return {state, permission ? QStringLiteral("上次权限值已超过 3 秒，等待新报文。")
                                  : QStringLiteral("模块报文超过本机 3 秒时效，旧值不能证明当前在线。")};
    }
    if (state == "missing") {
        return {state, permission ? QStringLiteral("尚未收到权限值，无法判断是否有安装权限。")
                                  : QStringLiteral("本会话尚未提供该字段，不能按在线处理。")};
    }
    const auto text = module.value("text").toString();
    if (state == "online") {
        return {"ready", infantry ? QStringLiteral("新鲜报文为在线（1）；硬件安装另需现场核验。") : text};
    }
    if (state == "permission_granted" || state == "permission_denied") {
        // §2.2.12 模块化 42 mm 字段表示权限，显式零也是有效回报，不能由此判断安装是否完成。
        return {"reported", text + QStringLiteral("，实际安装结果需另行确认。")};
    }
    return {"error", text + QStringLiteral("，请核查对应模块。")};
}

struct ModuleChecks {
    QVariantList rows;
    int received = 0;
    int absent = 0;
    int errors = 0;

    void append(const QVariantMap &module, const ReceiveCheck &result)
    {
        if (result.state == "ready" || result.state == "reported") {
            ++received;
        } else if (result.state == "missing") {
            ++absent;
        } else if (result.state == "error") {
            ++errors;
        }
        const auto id = "module_" + module.value("field").toString();
        rows.append(result.row(id, module.value("label").toString()));
    }

    ReceiveCheck summary(const ReceiveCheck &identity, bool stale, bool infantry) const
    {
        // 先看归属，再看整包新鲜度，最后才汇总适用字段。旧模块不参与本次连接的就绪判断。
        if (identity.state != "ready") {
            return {identity.state, QStringLiteral("身份未就绪，不能用旧模块数据得出当前结论。")};
        }
        if (stale) {
            return {"stale", QStringLiteral("RobotModuleStatus 超过本机 3 秒时效；等待新报文。")};
        }
        if (errors) {
            return {"error", QStringLiteral("%1 个适用模块离线或安装不规范，具体原因见「机器人模块」。").arg(errors)};
        }
        if (absent) {
            const auto reason = infantry
                ? QStringLiteral("%1 个适用字段未收到；未提供不代表在线。")
                : QStringLiteral("%1 个适用字段未收到，等待新报文补齐。");
            return {"missing", reason.arg(absent)};
        }
        return {"ready", QStringLiteral("%1 个适用字段已有新鲜状态；不适用项未计作故障。").arg(received)};
    }
};

} // namespace

QVariantMap ReceiveCheck::row(const QString &id, const QString &label) const
{
    return item(id, label, state, reason);
}

void ClientViewModel::refreshSelfCheck()
{
    const auto text = currentVideoLogistics();
    if (text != videoLogisticsText_) {
        videoLogisticsText_ = text;
        emit videoLogisticsChanged();
    }
    auto rows = buildSelfCheckRows();
    // 网络和解码计时会频繁刷新，只有可见内容变化才让 QML 重排列表。
    if (rows == selfCheckRows_) {
        return;
    }
    selfCheckRows_ = std::move(rows);
    emit selfCheckChanged();
}

QString ClientViewModel::selfCheckSummary() const
{
    if (selfCheckRows_.isEmpty()) {
        return QStringLiteral("当前席位不在本机接收自检范围。");
    }
    int ready = 0;
    int attention = 0;
    int unverified = 0;
    int inapplicable = 0;
    int reported = 0;
    for (const auto &row : selfCheckRows_) {
        const auto state = row.toMap().value("state").toString();
        if (state == "ready") {
            ++ready;
        } else if (state == "reported") {
            ++reported;
        } else if (state == "unverified") {
            ++unverified;
        } else if (state == "not_applicable") {
            ++inapplicable;
        } else {
            ++attention;
        }
    }
    auto summary = QStringLiteral("就绪 %1 项 · 待处理 %2 项 · 不适用 %3 项 · 未验证 %4 项")
        .arg(ready).arg(attention).arg(inapplicable).arg(unverified);
    if (reported) {
        summary += QStringLiteral(" · 已收到权限值 %1 项").arg(reported);
    }
    return summary + QStringLiteral("。仅反映本机接收状态，不代表比赛合格。");
}

QVariantList ClientViewModel::buildSelfCheckRows() const
{
    QVariantList rows;
    if (!mode_ || preview() || (!infantrySeat() && !domain::isOperatorSeat(session_.seat(), session_.robotId()))) {
        return rows;
    }
    const auto add = [&](const QString &id, const QString &label, const QString &state, const QString &reason) {
        rows.append(item(id, label, state, reason));
    };

    const auto mqtt = checkMqtt(session_);
    const auto identity = checkIdentity(session_);
    rows.append(mqtt.row("mqtt", QStringLiteral("MQTT 接收")));
    rows.append(identity.row("identity", QStringLiteral("机器人身份")));

    ModuleChecks modules;
    for (const auto &entry : moduleRows_) {
        const auto module = entry.toMap();
        modules.append(module, checkModule(module, identity, infantrySeat()));
    }
    const auto summary = modules.summary(identity, session_.basicState().robotModule.stale, infantrySeat());
    rows.append(summary.row("modules", QStringLiteral("模块接收")));
    if (videoReception()) {
        appendVideoChecks(rows);
    }
    rows.append(modules.rows);

    QString controller;
    if (commanderSeat()) {
        controller = QStringLiteral("指挥标记、哨兵干预、飞镖操作和实际控制源需现场核实。");
    } else if (heavySeat()) {
        controller = QStringLiteral("串口收数不能证明控制帧有效，控制器输出与机器人响应需实机核验。");
    } else {
        controller = QStringLiteral("步兵由官方端控制，本机只读；未检测真实控制器或机器人动作。");
    }
    add("controller", QStringLiteral("真实控制源"), "unverified", controller);
    add("authorization", QStringLiteral("官方席位授权"), "unverified",
        QStringLiteral("本地配置和 MQTT 订阅成功不能证明官方身份、席位或图源授权。"));
    add("physical_installation", QStringLiteral("硬件安装"), "unverified",
        QStringLiteral("软件仅展示模块报文；真实安装、线缆及设备状态须现场核查。"));
    add("official_video", QStringLiteral("真实图源"), "unverified",
        videoReception() ? QStringLiteral("实际图源、机器人视角和目标显示屏刷新需在现场确认。")
                       : QStringLiteral("当前配置未启用主图传。图传模块在线不能证明有画面。"));
    add("field_conditions", QStringLiteral("现场条件"), "unverified",
        QStringLiteral("设备清单、电源、布线、控制源及演练安全须按现场清单人工核验。"));
    return rows;
}

} // namespace rm27::presentation
