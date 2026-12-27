#pragma once

#include "video/HevcFileDecoder.h"
#include <QMutex>
#include <QWaitCondition>
#include <deque>

class QProcess;

namespace rm27::video {

enum class HevcStreamPhase { Idle, WaitingForPicture, Decoding };

// 在同一把队列锁内记录判断结果和占用量。成功时包含刚入队的这一帧。
struct HevcSubmission {
    enum class Result { Accepted, Inactive, DecoderError, Empty, TooLarge, FrameLimit, ByteLimit };
    Result result = Result::Inactive;
    int pendingFrames = 0;
    qsizetype pendingBytes = 0;
};

struct HevcStreamStatus {
    int pendingFrames = 0;
    qsizetype pendingBytes = 0;
    quint64 droppedFrames = 0;
    // 只有异常清队才计入丢帧，主动停止单独统计。
    quint64 clearedOnError = 0;
    quint64 clearedOnStop = 0;
    quint64 decodedFrames = 0;
    int width = 0;
    int height = 0;
    HevcStreamPhase phase = HevcStreamPhase::Idle;
    QString error;
    QString diagnostic;
};

// 启停和析构由所有者线程执行。submit 和 status 可跨线程调用。
class HevcStreamDecoder {
public:
    static constexpr int MaxAccessUnitBytes = 2 * 1024 * 1024;
    static constexpr int MaxPendingFrames = 32;
    static constexpr int MaxPendingBytes = 4 * 1024 * 1024;
    static constexpr int IdleDrainMs = 1000;
    static constexpr int DrainProgressTimeoutMs = 5000;

    ~HevcStreamDecoder();
    // 已启动或回调为空则返回 false。回调在解码线程执行，可按值保留像素帧。
    bool start(HevcFileDecoder::FrameHandler onFrame);
    // 每次接收一个完整的 Annex B 访问单元。入队后持有字节副本。
    // 返回值只表示入队成功，失败原因和当时的队列用量由可选 observation 返回。
    bool submit(const QByteArray &accessUnit, HevcSubmission *observation = nullptr);
    HevcStreamStatus status() const;
    // 等待工作线程退出并返回最终统计，之后 status() 恢复初始值。
    HevcStreamStatus stop();

private:
    void run(const HevcFileDecoder::FrameHandler &onFrame);
    struct Segment;
    bool waitForInput();
    QByteArray takeInput();
    void feedDecoder(QProcess &decoder, Segment &segment);
    void deliverFrame(DecodedVideoFrame frame, Segment &segment, const HevcFileDecoder::FrameHandler &onFrame);
    bool finishSegment(const Segment &segment, const HevcDecodeResult &result);

    // 以下方法由持锁方调用，确保计数与队列同时更新。
    HevcSubmission::Result checkInput(qsizetype inputBytes) const;
    void clearQueue();

    std::unique_ptr<QThread> worker_;
    mutable QMutex mutex_;
    QWaitCondition inputReady_;
    std::deque<QByteArray> queue_;
    HevcStreamStatus status_;
    bool accepting_ = false;
    std::atomic_bool stopping_{false};
};

} // namespace rm27::video
