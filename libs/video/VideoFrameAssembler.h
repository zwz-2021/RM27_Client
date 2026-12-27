#pragma once

#include "video/UdpVideoStatus.h"
#include <QByteArray>
#include <QByteArrayView>
#include <QString>
#include <array>
#include <deque>
#include <list>
#include <map>
#include <optional>

namespace rm27::video {

// 单个接收线程独占。当前以模拟器的 0 起片号检查连续性，正式源起点待确认。
class VideoFrameAssembler {
public:
    // 本机资源预算，超出时丢帧。协议没有规定这些上限。
    static constexpr int MaxFrameBytes = 2 * 1024 * 1024;
    static constexpr int MaxPendingFrames = 8;
    static constexpr int MaxBufferedBytes = 4 * 1024 * 1024;
    static constexpr int MaxFragmentsPerFrame = 4096;
    static constexpr int MaxBufferedFragments = 8192;
    static constexpr int FrameTimeoutMs = 250;
    static constexpr int MaxRecentFrames = 256;

    // nowMs 是会话内不回退的单调毫秒。按来源地址、端口和帧号隔离。
    // 仅在调用期间借用 payload。完整帧按值返回，重置后仍可读。
    // 未收齐、重复或丢弃返回空，可从 stats 区分丢弃原因。
    std::optional<QByteArray> accept(const QString &sourceAddress, quint16 sourcePort,
                                     const UdpVideoHeader &header, QByteArrayView payload,
                                     qint64 nowMs);
    // expire 返回是否回收了超时帧。没有在途帧时不需安排下次唤醒。
    bool expire(qint64 nowMs);
    std::optional<qint64> nextDeadlineMs() const;
    void reset();
    const VideoFrameAssemblyStats &stats() const
    {
        return stats_;
    }

private:
    struct FrameKey {
        QString address;
        quint16 port;
        quint16 id;

        bool operator==(const FrameKey &other) const
        {
            return id == other.id && port == other.port && address == other.address;
        }
    };
    struct Pending {
        FrameKey key;
        quint32 declaredBytes;
        qint64 deadlineMs;
        int receivedBytes = 0;
        std::map<quint16, QByteArray> fragments;
    };
    struct Closed {
        FrameKey key;
        qint64 untilMs;
    };

    using PendingIterator = std::list<Pending>::iterator;
    enum class FragmentResult { Stored, Duplicate, Conflict, OverBudget };

    FragmentResult storeFragment(Pending &frame, quint16 index, QByteArrayView payload);
    void updatePeaks(const Pending &frame);
    QByteArray concatenate(const Pending &frame);
    void removePending(PendingIterator frame);
    void remember(const FrameKey &key, qint64 nowMs);

    std::list<Pending> pending_; // 按首次到达顺序到期，帧号回绕不影响顺序。
    std::deque<Closed> recent_;
    // 解码器可能仍持有完整帧，只复用当前独占的缓冲。
    static constexpr int CopyLimitBytes = 256 * 1024;
    std::array<QByteArray, 2> completedCopies_;
    VideoFrameAssemblyStats stats_;
};

} // namespace rm27::video
