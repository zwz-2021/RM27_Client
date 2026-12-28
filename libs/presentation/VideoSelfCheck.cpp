#include "ClientViewModel.h"

#include "ReceiveCheck.h"

#include <utility>

namespace rm27::presentation {
namespace {

ReceiveCheck checkUdp(bool running, const video::UdpVideoStatus &status)
{
    using State = video::UdpVideoState;
    if (!running) {
        return {"stopped", QStringLiteral("数据源未运行。")};
    }
    if (status.state == State::BindFailed) {
        return {"error", QStringLiteral("UDP 绑定失败：") + status.error};
    }
    if (status.state == State::ReadFailed) {
        return {"error", QStringLiteral("UDP 接收失败：") + status.error};
    }
    if (status.state != State::Bound) {
        return {"missing", QStringLiteral("接收端尚未绑定。")};
    }
    if (!status.lastValidPacketAt.isValid()) {
        return {"missing", QStringLiteral("已绑定，尚未收到有效视频包；坏包不计作就绪。")};
    }
    if (status.lastValidPacketAt.elapsed() >= video::VideoFreshnessMs) {
        return {"stale", QStringLiteral("超过本机 1 秒未收到有效视频包。")};
    }
    return {"ready", QStringLiteral("最近 1 秒收到有效视频包；不代表已组成或解码画面。")};
}

ReceiveCheck checkAssembly(const video::UdpVideoStatus &status, bool packetsReady)
{
    if (!status.lastCompletedFrameAt.isValid()) {
        return {"missing", packetsReady
            ? QStringLiteral("已有有效包，尚无完整帧；等待全部分片，缺片不能进入解码。")
            : QStringLiteral("本会话尚未组出完整帧；先检查 UDP 收包及分片。")};
    }
    if (status.lastCompletedFrameAt.elapsed() >= video::VideoFreshnessMs) {
        return {"stale", QStringLiteral("超过本机 1 秒未组出完整帧；检查停流、缺片或冲突。")};
    }
    return {"ready", QStringLiteral("最近 1 秒已组出完整帧，解码状态单独检查。")};
}

ReceiveCheck checkDecode(const video::VideoReceiveHealth &health)
{
    using State = video::VideoReceiveState;
    switch (health.state) {
    case State::Error:
        return {"error", QStringLiteral("解码失败：") + health.error};
    case State::Playing:
        return {"ready", QStringLiteral("已输出新鲜像素画面；物理显示屏与真实图源仍需现场核验。")};
    case State::Stale:
        return {"stale", health.waitingForPicture
            ? QStringLiteral("旧画面已过期，等待新的可解码起点（参数集和关键帧）。")
            : QStringLiteral("画面已过期；需要新的输入及解码画面，历史帧数不代表当前正常。")};
    case State::Waiting:
    case State::Stopped:
        return {"missing", health.waitingForPicture
            ? QStringLiteral("已收到完整帧，但还没有可解码起点（参数集和关键帧）。")
            : QStringLiteral("尚未输出像素画面；等待完整且可解码的视频输入。")};
    }
    return {};
}

ReceiveCheck checkDelivery(video::VideoDeliveryState delivery, const ReceiveCheck &decode)
{
    using State = video::VideoDeliveryState;
    if (delivery == State::Detached) {
        return {decode.state == "ready" ? "error" : "missing", QStringLiteral("未接入视频控件，无法交付画面。")};
    }
    if (decode.state != "ready") {
        return {decode.state, QStringLiteral("控件已接入，等待新鲜的解码画面。")};
    }
    if (delivery == State::Waiting) {
        return {"missing", QStringLiteral("已有解码画面，当前控件尚未收到新帧。")};
    }
    if (delivery == State::Stale) {
        return {"stale", QStringLiteral("解码仍在更新，最近 1 秒未向当前控件交付新帧。")};
    }
    return {"ready", QStringLiteral("最近 1 秒已向当前控件交付新帧，屏幕实际刷新待现场核实。")};
}

QString videoLogistics(const std::optional<domain::BaseLogistics> &base,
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

} // namespace

void ClientViewModel::setVideoReader(std::function<QVariantMap()> read)
{
    readVideo_ = std::move(read);
}

QVariantMap ClientViewModel::videoReading() const
{
    auto result = videoReception() && readVideo_ ? readVideo_() : QVariantMap{};
    const bool available = !result.isEmpty();
    result.insert(QStringLiteral("available"), available);
    return result;
}

void ClientViewModel::setVideoReceiveHealth(const video::VideoReceiveHealth &health)
{
    videoReceiveHealth_ = health;
    refreshSelfCheck();
}

QString ClientViewModel::currentVideoLogistics() const
{
    if (!videoReception()) {
        return {};
    }
    return videoLogistics(session_.baseLogistics(), videoReceiveHealth_.delivery);
}

void ClientViewModel::appendVideoChecks(QVariantList &rows) const
{
    const auto udp = checkUdp(session_.active(), udpStatus_);
    // 停止或收包失败时沿用同一原因，不能让旧帧使下游环节看起来仍在更新。
    auto assembly = udp;
    auto decode = udp;
    auto delivery = udp;
    if (session_.active() && udp.state != "error") {
        assembly = checkAssembly(udpStatus_, udp.state == "ready");
        decode = checkDecode(videoReceiveHealth_);
        delivery = checkDelivery(videoReceiveHealth_.delivery, decode);
    }
    rows.append(udp.row("udp", QStringLiteral("UDP 有效收包")));
    rows.append(assembly.row("assembly", QStringLiteral("完整组帧")));
    rows.append(decode.row("decode", QStringLiteral("像素解码")));
    rows.append(delivery.row("delivery", QStringLiteral("视频控件交付")));
}

} // namespace rm27::presentation
