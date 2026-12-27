#include "video/HevcStreamDecoder.h"
#include "video/HevcDecodeProcess.h"
#include <QElapsedTimer>
#include <QProcess>
#include <utility>

namespace rm27::video {

// 每次 FFmpeg 进程单独计时，不能把上段的静默、排空或诊断带给新段。
struct HevcStreamDecoder::Segment {
    QElapsedTimer lastWrite;
    QElapsedTimer drainProgress;
    bool inputClosed = false;
    bool hasDiagnostic = false;
    QString writeError;
    QString drainError;
};

HevcStreamDecoder::~HevcStreamDecoder()
{
    stop();
}

bool HevcStreamDecoder::start(HevcFileDecoder::FrameHandler onFrame)
{
    if (worker_ || !onFrame) {
        return false;
    }
    {
        QMutexLocker lock(&mutex_);
        status_ = {};
        stopping_ = false;
        accepting_ = true;
    }
    worker_.reset(QThread::create([this, onFrame = std::move(onFrame)] { run(onFrame); }));
    worker_->start();
    return true;
}

HevcSubmission::Result HevcStreamDecoder::checkInput(qsizetype inputBytes) const
{
    using Result = HevcSubmission::Result;
    if (!accepting_) {
        return !stopping_ && !status_.error.isEmpty() ? Result::DecoderError : Result::Inactive;
    }
    if (inputBytes == 0) {
        return Result::Empty;
    }
    if (inputBytes > MaxAccessUnitBytes) {
        return Result::TooLarge;
    }
    if (status_.pendingFrames >= MaxPendingFrames) {
        return Result::FrameLimit;
    }
    if (inputBytes > MaxPendingBytes - status_.pendingBytes) {
        return Result::ByteLimit;
    }
    return Result::Accepted;
}

bool HevcStreamDecoder::submit(const QByteArray &accessUnit, HevcSubmission *observation)
{
    using Result = HevcSubmission::Result;
    QMutexLocker lock(&mutex_);
    const Result result = checkInput(accessUnit.size());
    if (result == Result::Accepted) {
        queue_.push_back(accessUnit);
        ++status_.pendingFrames;
        status_.pendingBytes += accessUnit.size();
        inputReady_.wakeOne();
    } else if (result != Result::Inactive) {
        ++status_.droppedFrames;
    }
    if (observation) {
        *observation = {result, status_.pendingFrames, status_.pendingBytes};
    }
    return result == Result::Accepted;
}

HevcStreamStatus HevcStreamDecoder::status() const
{
    QMutexLocker lock(&mutex_);
    return status_;
}

void HevcStreamDecoder::clearQueue()
{
    queue_.clear();
    status_.pendingFrames = 0;
    status_.pendingBytes = 0;
}

HevcStreamStatus HevcStreamDecoder::stop()
{
    {
        QMutexLocker lock(&mutex_);
        accepting_ = false;
        stopping_ = true;
        status_.clearedOnStop += status_.pendingFrames;
        clearQueue();
        inputReady_.wakeOne();
    }
    if (worker_) {
        worker_->wait();
        worker_.reset();
    }
    QMutexLocker lock(&mutex_);
    auto finished = status_;
    status_ = {};
    return finished;
}

bool HevcStreamDecoder::waitForInput()
{
    QMutexLocker lock(&mutex_);
    while (queue_.empty() && !stopping_) {
        inputReady_.wait(&mutex_);
    }
    if (stopping_) {
        return false;
    }
    status_.error.clear();
    status_.phase = HevcStreamPhase::WaitingForPicture;
    return true;
}

QByteArray HevcStreamDecoder::takeInput()
{
    QMutexLocker lock(&mutex_);
    if (queue_.empty()) {
        return {};
    }
    auto bytes = std::move(queue_.front());
    queue_.pop_front();
    --status_.pendingFrames;
    status_.pendingBytes -= bytes.size();
    return bytes;
}

void HevcStreamDecoder::feedDecoder(QProcess &decoder, Segment &segment)
{
    if (stopping_ || decoder.state() != QProcess::Running) {
        return;
    }
    if (segment.inputClosed) {
        auto &progress = segment.drainProgress;
        if (progress.isValid() && progress.hasExpired(DrainProgressTimeoutMs)) {
            segment.drainError = QStringLiteral("模拟视频末帧排空超时");
            progress.invalidate();
            decoder.kill();
        }
        return;
    }

    // 上一帧写完再取下一帧，QProcess 自己的队列最多多占一个访问单元。
    if (decoder.bytesToWrite() > 0) {
        return;
    }
    const QByteArray bytes = takeInput();
    if (!bytes.isEmpty()) {
        if (decoder.write(bytes) != bytes.size()) {
            segment.writeError = QStringLiteral("无法写入 HEVC 解码输入：%1").arg(decoder.errorString());
            segment.inputClosed = true;
            decoder.kill();
        }
        segment.lastWrite.start();
        return;
    }

    // UDP 没有文件结束标志。静默后关闭输入，让解码器输出仍在重排的末帧。
    if (segment.lastWrite.isValid() && segment.lastWrite.hasExpired(IdleDrainMs)) {
        decoder.closeWriteChannel();
        segment.inputClosed = true;
        segment.drainProgress.start();
    }
}

void HevcStreamDecoder::deliverFrame(DecodedVideoFrame frame, Segment &segment,
                                     const HevcFileDecoder::FrameHandler &onFrame)
{
    {
        QMutexLocker lock(&mutex_);
        if (stopping_) {
            return;
        }
        frame.index = static_cast<int>(++status_.decodedFrames);
        status_.width = frame.width;
        status_.height = frame.height;
        status_.phase = HevcStreamPhase::Decoding;
        status_.error.clear();
        if (!segment.hasDiagnostic) {
            status_.diagnostic.clear();
        }
    }
    // 回调可读取状态或提交下一帧，调用时不能持队列锁。
    onFrame(std::move(frame));
    if (segment.drainProgress.isValid()) {
        segment.drainProgress.restart();
    }
}

bool HevcStreamDecoder::finishSegment(const Segment &segment, const HevcDecodeResult &result)
{
    QMutexLocker lock(&mutex_);
    status_.phase = HevcStreamPhase::Idle;
    if (stopping_) {
        return false;
    }

    status_.diagnostic = result.diagnostic;
    status_.error = segment.writeError.isEmpty() ? result.error : segment.writeError;
    if (!segment.drainError.isEmpty()) {
        status_.error = segment.drainError;
    }
    if (segment.lastWrite.isValid() && segment.writeError.isEmpty()) {
        return true;
    }

    // 启动或输入管道失败，继续消费同一队列不会有进展，等所有者重开。
    status_.clearedOnError += status_.pendingFrames;
    status_.droppedFrames += status_.pendingFrames;
    clearQueue();
    accepting_ = false;
    return false;
}

void HevcStreamDecoder::run(const HevcFileDecoder::FrameHandler &onFrame)
{
    while (waitForInput()) {
        Segment segment;
        const auto deliver = [&](DecodedVideoFrame frame) {
            deliverFrame(std::move(frame), segment, onFrame);
        };
        const auto feed = [&](QProcess &decoder) { feedDecoder(decoder, segment); };
        const auto diagnostic = [&](const QString &message) {
            QMutexLocker lock(&mutex_);
            segment.hasDiagnostic = true;
            status_.diagnostic = message;
        };
        const auto result = detail::decodeHevc({}, stopping_, deliver, feed, diagnostic);
        if (!finishSegment(segment, result)) {
            return;
        }
    }
}

} // namespace rm27::video
