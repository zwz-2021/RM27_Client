#include "ClientViewModel.h"
#include "domain/PositionAccess.h"

#include <utility>

namespace rm27::presentation {
namespace {

QString stateLabel(const QString &state)
{
    if (state == "ready") {
        return QStringLiteral("就绪");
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
    return {{"id", id}, {"label", label}, {"state", state}, {"reason", reason},
            {"text", label + QStringLiteral("：") + stateLabel(state) + QStringLiteral(" · ") + reason}};
}

struct CheckResult {
    QString state;
    QString reason;
};

CheckResult checkMqtt(const application::ClientSession &session)
{
    using State = domain::ConnectionState;
    const auto connection = session.connectionState();
    if (connection == State::Connected) {
        return {"ready", QStringLiteral("已确认全部订阅，各项数据另外检查。")};
    }
    if (connection == State::RetryWaiting || connection == State::Unavailable) {
        return {"error", session.connectionDetail()};
    }
    return {session.active() ? "missing" : "stopped", session.connectionDetail()};
}

CheckResult checkIdentity(const application::ClientSession &session)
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

CheckResult checkModule(const QVariantMap &module, const CheckResult &identity, bool infantry)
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

    void append(const QVariantMap &module, const CheckResult &result)
    {
        if (result.state == "ready" || result.state == "reported") {
            ++received;
        } else if (result.state == "missing") {
            ++absent;
        } else if (result.state == "error") {
            ++errors;
        }
        const auto id = "module_" + module.value("field").toString();
        rows.append(item(id, module.value("label").toString(), result.state, result.reason));
    }

    CheckResult summary(const CheckResult &identity, bool stale, bool infantry) const
    {
        // 先看归属，再看整包新鲜度，最后才汇总适用字段。旧模块不参与本次连接的就绪判断。
        if (identity.state != "ready") {
            return {identity.state, QStringLiteral("身份未就绪，不能用旧模块数据得出当前结论。")};
        }
        if (stale) {
            return {"stale", QStringLiteral("RobotModuleStatus 超过本机 3 秒时效；等待新报文。")};
        }
        if (errors) {
            return {"error", QStringLiteral("%1 个适用模块离线或安装不规范，具体原因见下方逐项结果。").arg(errors)};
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

void ClientViewModel::setVideoReceiveHealth(const video::VideoReceiveHealth &health)
{
    videoReceiveHealth_ = health;
    refreshSelfCheck();
}

static QString videoLogistics(const std::optional<domain::BaseLogistics> &base,
                              video::VideoDeliveryState delivery)
{
    QString report;
    if (base) {
        report = QStringLiteral("己方基地 %1 · 后勤系数 %2 · 规则降采样面积为原图 %3%（非实测画质）")
            .arg(base->health).arg(QString::number(base->coefficient(), 'g', 6))
            .arg(QString::number(base->pictureAreaPercent(), 'g', 9));
    } else {
        report = QStringLiteral("后勤系数未知，等待有效的己方基地血量");
    }
    switch (delivery) {
    case video::VideoDeliveryState::Fresh: return report + QStringLiteral(" · 视频控件最近 1 秒收到新帧");
    case video::VideoDeliveryState::Stale: return report + QStringLiteral(" · 视频控件末帧已过期");
    case video::VideoDeliveryState::Waiting: return report + QStringLiteral(" · 视频控件等待新帧");
    case video::VideoDeliveryState::Detached: return report + QStringLiteral(" · 视频控件未接入");
    }
    return report;
}

void ClientViewModel::refreshSelfCheck()
{
    const auto text = videoReception()
        ? videoLogistics(session_.baseLogistics(), videoReceiveHealth_.delivery) : QString{};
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
    add("mqtt", QStringLiteral("MQTT 接收"), mqtt.state, mqtt.reason);
    add("identity", QStringLiteral("机器人身份"), identity.state, identity.reason);

    ModuleChecks modules;
    for (const auto &entry : moduleRows_) {
        const auto module = entry.toMap();
        modules.append(module, checkModule(module, identity, infantrySeat()));
    }
    const auto summary = modules.summary(identity, session_.basicState().robotModule.stale, infantrySeat());
    add("modules", QStringLiteral("模块接收"), summary.state, summary.reason);
    if (videoReception()) {
        appendVideoChecks(rows);
    }
    rows.append(modules.rows);

    QString controller;
    if (commanderSeat()) {
        controller = QStringLiteral("指挥席只读，未验证实际控制源、哨兵干预和飞镖操作。");
    } else if (heavySeat()) {
        controller = QStringLiteral("重装席尚未接入外部控制器，未验证上行与机器人响应。");
    } else {
        controller = QStringLiteral("步兵由官方端控制，本机只读；未检测真实控制器或机器人动作。");
    }
    add("controller", QStringLiteral("真实控制源"), "unverified", controller);
    add("authorization", QStringLiteral("官方席位授权"), "unverified",
        QStringLiteral("本地配置和 MQTT 订阅成功不能证明官方身份、席位或图源授权。"));
    add("physical_installation", QStringLiteral("硬件安装"), "unverified",
        QStringLiteral("软件仅展示模块报文；真实安装、线缆及设备状态须现场核查。"));
    add("official_video", QStringLiteral("真实图源"), "unverified",
        videoReception() ? QStringLiteral("本机模拟画面不能代替官方图传、机器人视角和目标显示屏验证。")
                       : QStringLiteral("本席尚未接入视频收包、组帧和解码。图传模块在线不能证明有画面。"));
    add("field_conditions", QStringLiteral("现场条件"), "unverified",
        QStringLiteral("设备清单、电源、布线、控制源及演练安全须按现场清单人工核验。"));
    return rows;
}

void ClientViewModel::appendVideoChecks(QVariantList &rows) const
{
    const bool running = session_.active();
    QString udpState, udpReason;
    if (!running) {
        udpState = QStringLiteral("stopped"); udpReason = QStringLiteral("数据源未运行。");
    } else if (udpStatus_.state == video::UdpVideoState::BindFailed || udpStatus_.state == video::UdpVideoState::ReadFailed) {
        udpState = QStringLiteral("error");
        udpReason = udpStatus_.state == video::UdpVideoState::BindFailed
            ? QStringLiteral("UDP 绑定失败：") + udpStatus_.error
            : QStringLiteral("UDP 接收失败：") + udpStatus_.error;
    } else if (udpStatus_.state != video::UdpVideoState::Bound) {
        udpState = QStringLiteral("missing"); udpReason = QStringLiteral("接收端尚未绑定。");
    } else if (!udpStatus_.lastValidPacketAt.isValid()) {
        udpState = QStringLiteral("missing");
        udpReason = QStringLiteral("已绑定，尚未收到有效视频包；坏包不计作就绪。");
    } else if (udpStatus_.lastValidPacketAt.elapsed() >= video::VideoFreshnessMs) {
        udpState = QStringLiteral("stale"); udpReason = QStringLiteral("超过本机 1 秒未收到有效视频包。");
    } else {
        udpState = QStringLiteral("ready"); udpReason = QStringLiteral("最近 1 秒收到有效视频包；不代表已组成或解码画面。");
    }
    rows.append(item("udp", QStringLiteral("UDP 有效收包"), udpState, udpReason));

    const bool simulation = mode_ == domain::RunMode::Simulation;
    QString assemblyState, assemblyReason;
    if (!simulation) {
        assemblyState = QStringLiteral("unverified");
        assemblyReason = QStringLiteral("当前仅验证本机模拟源组帧，官方片号与码流边界待真实样本核验。");
    } else if (!running || udpState == "error") {
        assemblyState = udpState; assemblyReason = udpReason;
    } else if (!udpStatus_.lastCompletedFrameAt.isValid()) {
        assemblyState = QStringLiteral("missing");
        assemblyReason = udpState == "ready"
            ? QStringLiteral("已有有效包，尚无完整帧；等待全部分片，缺片不能进入解码。")
            : QStringLiteral("本会话尚未组出完整帧；先检查 UDP 收包及分片。");
    } else if (udpStatus_.lastCompletedFrameAt.elapsed() >= video::VideoFreshnessMs) {
        assemblyState = QStringLiteral("stale");
        assemblyReason = QStringLiteral("超过本机 1 秒未组出完整帧；检查停流、缺片或冲突。");
    } else {
        assemblyState = QStringLiteral("ready");
        assemblyReason = QStringLiteral("最近 1 秒组出本机模拟完整帧；不代表已成功解码。");
    }
    rows.append(item("assembly", QStringLiteral("完整组帧"), assemblyState, assemblyReason));

    QString decodeState, decodeReason;
    if (!simulation) {
        decodeState = QStringLiteral("unverified");
        decodeReason = QStringLiteral("当前只接入本机模拟解码，官方图源解码尚未验证。");
    } else if (!running || udpState == "error") {
        decodeState = udpState; decodeReason = udpReason;
    } else {
        switch (videoReceiveHealth_.state) {
        case video::VideoReceiveState::Error:
            decodeState = QStringLiteral("error");
            decodeReason = QStringLiteral("解码失败：") + videoReceiveHealth_.error;
            break;
        case video::VideoReceiveState::Playing:
            decodeState = QStringLiteral("ready");
            decodeReason = QStringLiteral("已输出新鲜像素画面；物理显示屏与真实图源仍需现场核验。");
            break;
        case video::VideoReceiveState::Stale:
            decodeState = QStringLiteral("stale");
            decodeReason = videoReceiveHealth_.waitingForPicture
                ? QStringLiteral("旧画面已过期，等待新的可解码起点（参数集和关键帧）。")
                : QStringLiteral("画面已过期；需要新的输入及解码画面，历史帧数不代表当前正常。");
            break;
        case video::VideoReceiveState::Waiting:
        case video::VideoReceiveState::Stopped:
            decodeState = QStringLiteral("missing");
            decodeReason = videoReceiveHealth_.waitingForPicture
                ? QStringLiteral("已收到完整帧，但还没有可解码起点（参数集和关键帧）。")
                : QStringLiteral("尚未输出像素画面；等待完整且可解码的视频输入。");
            break;
        }
    }
    rows.append(item("decode", QStringLiteral("像素解码"), decodeState, decodeReason));

    using Delivery = video::VideoDeliveryState;
    const auto delivery = videoReceiveHealth_.delivery;
    QString deliveryState, deliveryReason;
    if (!simulation) {
        deliveryState = QStringLiteral("unverified");
        deliveryReason = QStringLiteral("官方图源的控件交付待现场核实。");
    } else if (!running || udpState == "error") {
        deliveryState = udpState;
        deliveryReason = udpReason;
    } else if (delivery == Delivery::Detached) {
        deliveryState = decodeState == "ready" ? QStringLiteral("error") : QStringLiteral("missing");
        deliveryReason = QStringLiteral("未接入视频控件，无法交付画面。");
    } else if (decodeState != "ready") {
        deliveryState = decodeState;
        deliveryReason = QStringLiteral("控件已接入，等待新鲜的解码画面。");
    } else if (delivery == Delivery::Waiting) {
        deliveryState = QStringLiteral("missing");
        deliveryReason = QStringLiteral("已有解码画面，当前控件尚未收到新帧。");
    } else if (delivery == Delivery::Stale) {
        deliveryState = QStringLiteral("stale");
        deliveryReason = QStringLiteral("解码仍在更新，最近 1 秒未向当前控件交付新帧。");
    } else {
        deliveryState = QStringLiteral("ready");
        deliveryReason = QStringLiteral("最近 1 秒已向当前控件交付新帧，屏幕实际刷新待现场核实。");
    }
    rows.append(item("delivery", QStringLiteral("视频控件交付"), deliveryState, deliveryReason));
}

} // namespace rm27::presentation
