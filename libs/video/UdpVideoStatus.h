#pragma once

#include <QElapsedTimer>
#include <QString>
#include <optional>

namespace rm27::video {

// 通信协议第 2 章（PDF 第 47 页），包长包含大端包头。
inline constexpr int VideoHeaderBytes = 8;
inline constexpr int MaxVideoDatagramBytes = 1400;
inline constexpr int MaxFragmentBytes = MaxVideoDatagramBytes - VideoHeaderBytes;

// 本机录屏验证过的系统接收缓冲申请值，实际容量由操作系统决定。
inline constexpr int RequestedReceiveBufferBytes = 2 * 1024 * 1024;
// 保留原诊断接口的名称。实际申请值和系统读数适用于所有图源。
inline constexpr int SimulationReceiveBufferBytes = RequestedReceiveBufferBytes;

struct UdpVideoHeader {
    quint16 frameId;
    quint16 fragmentIndex;
    quint32 frameBytes;

    // 两个入口共用净载荷边界。空片、过长片或声明总长矛盾均不可参与拼接。
    bool acceptsPayload(qsizetype payloadBytes) const
    {
        return payloadBytes > 0 && payloadBytes <= MaxFragmentBytes && payloadBytes <= frameBytes;
    }
};

enum class UdpVideoState { Stopped, Bound, BindFailed, ReadFailed };

struct UdpFrameInfo {
    quint16 frameId;
    qsizetype bytes;
    QString sourceAddress;
    quint16 sourcePort;
};

// 每次接收分别取各项峰值。字节只算已缓存的净载荷，不含包头和拼接副本。
struct VideoFrameAssemblyPeaks {
    int frameBytes = 0;
    int frameFragments = 0;
    int pendingFrames = 0;
    int bufferedBytes = 0;
    int bufferedFragments = 0;
};

struct VideoFrameAssemblyStats {
    quint64 completedFrames = 0;
    quint64 timeoutFrames = 0;
    quint64 conflictFrames = 0;
    quint64 limitFrames = 0;
    quint64 duplicateFragments = 0;
    quint64 ignoredLateFragments = 0;
    int pendingFrames = 0;
    int bufferedBytes = 0;
    int bufferedFragments = 0;

    VideoFrameAssemblyPeaks peaks;

    quint64 droppedFrames() const
    {
        return timeoutFrames + conflictFrames + limitFrames;
    }
};

struct UdpVideoStatus {
    UdpVideoState state = UdpVideoState::Stopped;
    QString bindAddress;
    quint16 bindPort = 0;
    QString error;
    std::optional<int> simulationReceiveBufferBytes; // 两种配置共用。读取失败为非正数，未申请时为空。

    quint64 validPackets = 0;
    quint64 validPacketsLastSecond = 0;
    quint64 shortPackets = 0;
    quint64 oversizedPackets = 0;
    quint64 emptyPayloadPackets = 0;
    quint64 inconsistentFramePackets = 0;
    QElapsedTimer lastValidPacketAt;
    std::optional<UdpVideoHeader> lastHeader;
    QString lastSourceAddress;
    quint16 lastSourcePort = 0;
    int lastPacketBytes = 0;
    VideoFrameAssemblyStats assembly;
    quint64 completedFramesLastSecond = 0;
    QElapsedTimer lastCompletedFrameAt;
    std::optional<UdpFrameInfo> lastFrame;

    quint64 droppedPackets() const
    {
        return shortPackets + oversizedPackets + emptyPayloadPackets + inconsistentFramePackets;
    }
};

} // namespace rm27::video
