#include "ClientViewModel.h"

#include "DisplayText.h"

namespace rm27::presentation {

namespace {

QString bufferDescription(const video::UdpVideoStatus &status)
{
    if (!status.simulationReceiveBufferBytes) {
        return {};
    }
    const auto actualBytes = *status.simulationReceiveBufferBytes;
    if (actualBytes <= 0) {
        return QStringLiteral(" · 无法读取系统 UDP 接收缓冲大小");
    }
    auto text = QStringLiteral(" · 系统 UDP 接收缓冲 %1 字节").arg(actualBytes);
    if (actualBytes < video::SimulationReceiveBufferBytes) {
        text += QStringLiteral("（低于申请值 %1 字节，大帧可能缺片）").arg(video::SimulationReceiveBufferBytes);
    }
    return text;
}

} // namespace

void ClientViewModel::setUdpStatus(const video::UdpVideoStatus &status)
{
    udpStatus_ = status;
    // 有流量时由收包刷新，静默后继续更新包龄。新会话还没有有效包时停表。
    if (status.lastValidPacketAt.isValid()) {
        udpPacketAgeRefresh_.start();
    } else {
        udpPacketAgeRefresh_.stop();
    }
    emit udpChanged();
    emit udpPacketAgeChanged();
}

void ClientViewModel::setVideoDecodeText(const QString &text)
{
    if (text == videoDecodeText_) {
        return;
    }
    videoDecodeText_ = text;
    emit videoDecodeChanged();
}

void ClientViewModel::setVideoDecodeRateText(const QString &text)
{
    if (text == videoDecodeRateText_) {
        return;
    }
    videoDecodeRateText_ = text;
    emit videoDecodeRateChanged();
}

void ClientViewModel::setVideoPresentationRateText(const QString &text)
{
    if (text == videoPresentationRateText_) {
        return;
    }
    videoPresentationRateText_ = text;
    emit videoPresentationRateChanged();
}

QString ClientViewModel::udpBindingText() const
{
    const QString endpoint = QStringLiteral("%1:%2").arg(udpStatus_.bindAddress).arg(udpStatus_.bindPort);
    switch (udpStatus_.state) {
    case video::UdpVideoState::Bound:
        return QStringLiteral("已绑定 %1").arg(endpoint) + bufferDescription(udpStatus_);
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
    if (mode_ != domain::RunMode::Simulation) {
        return {};
    }
    const auto rate = udpStatus_.state == video::UdpVideoState::Bound
        ? QStringLiteral("%1 包/秒").arg(udpStatus_.validPacketsLastSecond)
        : missing;
    return QStringLiteral("最近 1 秒有效 UDP 收包：%1").arg(rate);
}

QString ClientViewModel::udpFrameRateText() const
{
    if (mode_ != domain::RunMode::Simulation) {
        return {};
    }
    const auto rate = udpStatus_.state == video::UdpVideoState::Bound
        ? QStringLiteral("%1 帧/秒").arg(udpStatus_.completedFramesLastSecond)
        : missing;
    return QStringLiteral("最近 1 秒完整组帧：%1").arg(rate);
}

QString ClientViewModel::udpHeaderText() const
{
    if (!udpStatus_.lastHeader) {
        return QStringLiteral("尚未收到有效包");
    }
    const auto &header = *udpStatus_.lastHeader;
    return QStringLiteral("最近有效包 · 来源 %1:%2 · 整包 %3 字节 · 帧号 %4 · 分片号 %5 · 整帧 %6 字节")
        .arg(udpStatus_.lastSourceAddress).arg(udpStatus_.lastSourcePort).arg(udpStatus_.lastPacketBytes)
        .arg(header.frameId).arg(header.fragmentIndex).arg(header.frameBytes);
}

QString ClientViewModel::udpPacketAgeText() const
{
    if (mode_ != domain::RunMode::Simulation) {
        return {};
    }
    if (udpStatus_.state != video::UdpVideoState::Bound) {
        return missing;
    }
    if (!udpStatus_.lastValidPacketAt.isValid()) {
        return QStringLiteral("等待本会话首个有效 UDP 包");
    }
    constexpr double msPerSecond = 1000.0;
    return QStringLiteral("距最近有效 UDP 包 %1 秒（本机接收）")
        .arg(udpStatus_.lastValidPacketAt.elapsed() / msPerSecond, 0, 'f', 1);
}

QString ClientViewModel::udpAssemblyText() const
{
    if (mode_ != domain::RunMode::Simulation) {
        return QStringLiteral("官方源分片起点待核验，当前仅统计收包。");
    }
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
    if (mode_ != domain::RunMode::Simulation) {
        return {};
    }
    if (!udpStatus_.lastFrame) {
        return QStringLiteral("尚未收到完整帧");
    }
    const auto &frame = *udpStatus_.lastFrame;
    return QStringLiteral("最近完整帧 · 帧号 %1 · 长度 %2 字节 · 来源 %3:%4")
        .arg(frame.frameId).arg(frame.bytes).arg(frame.sourceAddress).arg(frame.sourcePort);
}

} // namespace rm27::presentation
