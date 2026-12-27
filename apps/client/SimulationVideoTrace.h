#pragma once

#include "SimulationVideoDecode.h"
#include "SimulationVideoTimeline.h"
#include <QJsonObject>
#include <QThreadPool>
#include <functional>
#include <vector>

namespace rm27::client {

// 只在显式开启开发跟踪时创建，不参与接收、组帧或是否交付的决定。
class SimulationVideoTrace final {
public:
    using Clock = std::chrono::steady_clock;
    using Log = SimulationVideoTimeline::Log;
    explicit SimulationVideoTrace(SimulationVideoDecode::Trace mode);

    // 输入、交付在界面线程记录。压缩数据和像素只保留摘要，不保存原文。
    void start();
    void recordSubmission(quint16 frameId, qsizetype bytes, const video::HevcSubmission &submission);
    void recordInput(quint16 frameId, const QByteArray &bytes, Clock::time_point assembledAt);
    void recordDelivery(int index, Clock::time_point now);
    // 解码线程采样。未交付记录可由两端写入，调用时须持工作台的帧锁。
    void recordPicture(const video::DecodedVideoFrame &frame);
    void recordUndelivered(int index, const char *reason);
    // 先停止解码回调，再等摘要任务并同步分批写日志，清空本次跟踪。
    void finish(const video::HevcStreamStatus &last, const Log &log);

private:
    static constexpr int TraceBatch = 32;
    static constexpr int ReplayLimit = 4096;
    // 输入和输出各用独立序号。摘要和交付时间由不同线程写入不同字段。
    struct FrameSample {
        struct Input {
            quint16 frameId = 0;
            qsizetype bytes = 0;
            qint64 assembledNs = 0;
            QByteArray digest;
        } input;
        struct Picture {
            int width = 0, height = 0;
            QByteArray digest;
        } picture;
        std::optional<qint64> presentedNs;
    };
    bool extendedTrace() const
    {
        return timeline_ || samples_.size() == ReplayLimit;
    }
    FrameSample *sampleFor(qint64 index);
    struct SampleCounts {
        int inputs = 0;
        int pictures = 0;
    };
    void writeBatch(int base, SampleCounts &counts, const Log &log);
    void writeUndelivered(const Log &log);
    void writeSamples(const video::HevcStreamStatus &last, const Log &log);
    qint64 traceTimeNs(Clock::time_point at) const;
    struct DisplayTiming {
        void record(Clock::time_point now, int output);
        std::optional<Clock::time_point> previous;
        int previousOutput = 0;
        // 只保留最长间隔的两个端点。被替换的画面会导致序号跳过。
        qint64 longestInterval = 0;
        int fromOutput = 0, toOutput = 0;
        Clock::time_point gapEnd;
        qint64 intervals = 0;
        qint64 over100Ms = 0;
        Clock::duration elapsed{};
        Clock::duration maxGap{};
    };
    struct QueueTrace {
        void record(quint16 frameId, qsizetype bytes, const video::HevcSubmission &submission);
        QJsonObject summary(const video::HevcStreamStatus &last) const;
        qint64 accepted = 0;
        qint64 rejected = 0;
        int peakFrames = 0;
        qsizetype peakBytes = 0;
        QJsonValue firstRejection = QJsonValue::Null;
        qint64 delivered = 0;
        qint64 undelivered = 0; // 解码和界面线程都可能替换尚未交付的画面。
    };
    struct MissedRange {
        struct Item {
            int index;
            const char *reason;
        };
        std::vector<Item> first;
        qint64 count = 0;
    };

    QJsonObject timingSummary() const;
    DisplayTiming displayTiming_, timingAtLastInput_;
    QueueTrace queueTrace_;
    MissedRange prefixMisses_, tailMisses_;
    Clock::time_point traceOrigin_;
    // 采样区构造后不再改变长度，逆序析构时先回收摘要线程。
    const std::unique_ptr<SimulationVideoTimeline> timeline_;
    std::vector<FrameSample> samples_;
    QThreadPool hashWorker_;
};

} // namespace rm27::client
