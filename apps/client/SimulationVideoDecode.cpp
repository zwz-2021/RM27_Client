#include "SimulationVideoDecode.h"
#include "transport/UdpVideoReceiver.h"

#include <QAbstractVideoBuffer>
#include <QCryptographicHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <algorithm>
#include <utility>

#ifdef Q_OS_WIN
#include <QtCore/qt_windows.h>
#include <bcrypt.h>
#endif

namespace rm27::client {
namespace {

// The decoder already owns packed Y, U and V planes. Qt keeps them alive for
// as long as the render thread needs them, including across a GUI resize.
class SimulationPixelBuffer final : public QAbstractVideoBuffer {
public:
    explicit SimulationPixelBuffer(video::DecodedVideoFrame frame) : frame_(std::move(frame)) {}

    QVideoFrameFormat format() const override
    {
        return {{frame_.width, frame_.height}, QVideoFrameFormat::Format_YUV420P};
    }

    MapData map(QVideoFrame::MapMode mode) override
    {
        if (mode != QVideoFrame::ReadOnly)
            return {};
        const int luma = frame_.width * frame_.height;
        const int chromaWidth = (frame_.width + 1) / 2;
        const int chroma = chromaWidth * ((frame_.height + 1) / 2);
        // MapData uses mutable pointers even for read-only planes. Never ask
        // QByteArray for writable data here: that would detach the shared frame.
        auto *pixels = reinterpret_cast<uchar *>(const_cast<char *>(frame_.pixels.constData()));
        return {3, {frame_.width, chromaWidth, chromaWidth},
                {pixels, pixels + luma, pixels + luma + chroma}, {luma, chroma, chroma}};
    }

private:
    video::DecodedVideoFrame frame_;
};

QString rejectionReason(video::HevcSubmission::Result result)
{
    using Result = video::HevcSubmission::Result;
    switch (result) {
    case Result::Inactive: return QStringLiteral("inactive");
    case Result::DecoderError: return QStringLiteral("decoder_error");
    case Result::Empty: return QStringLiteral("empty");
    case Result::TooLarge: return QStringLiteral("too_large");
    case Result::FrameLimit: return QStringLiteral("frame_limit");
    case Result::ByteLimit: return QStringLiteral("byte_limit");
    case Result::Accepted: break;
    }
    Q_UNREACHABLE();
}

QByteArray pixelDigest(const QByteArray &bytes)
{
#ifdef Q_OS_WIN
    // Even the 32-picture prefix arrives in a burst at startup. Use the
    // same provider for every opt-in trace. The decoder and its helper can
    // hash different pictures concurrently, so each call owns its handles.
    QByteArray digest(32, Qt::Uninitialized);
    BCRYPT_ALG_HANDLE algorithm = nullptr;
    if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0) {
        BCRYPT_HASH_HANDLE hash = nullptr;
        // BCryptHashData takes a non-const pointer to read-only input.
        auto *data = reinterpret_cast<PUCHAR>(const_cast<char *>(bytes.constData()));
        const bool ok = BCryptCreateHash(algorithm, &hash, nullptr, 0, nullptr, 0, 0) == 0
            && BCryptHashData(hash, data, ULONG(bytes.size()), 0) == 0
            && BCryptFinishHash(hash, reinterpret_cast<PUCHAR>(digest.data()), ULONG(digest.size()), 0) == 0;
        if (hash)
            BCryptDestroyHash(hash);
        BCryptCloseAlgorithmProvider(algorithm, 0);
        if (ok)
            return digest;
    }
#endif
    return QCryptographicHash::hash(bytes, QCryptographicHash::Sha256);
}

constexpr auto FrameTimeout = std::chrono::seconds(1);

} // namespace

SimulationVideoDecode::SimulationVideoDecode(transport::UdpVideoReceiver &receiver, Trace trace)
    : traceVideo_(trace != Trace::Off),
      timeline_(trace == Trace::Timeline ? std::make_unique<SimulationVideoTimeline>() : nullptr),
      samples_(trace == Trace::Replay ? ReplayLimit : traceVideo_ ? TraceBatch : 0)
{
    if (extendedTrace()) {
        prefixMisses_.first.reserve(TraceBatch);
        tailMisses_.first.reserve(TraceBatch);
    }
    hashWorker_.setMaxThreadCount(1);
    refresh_.setInterval(100);
    connect(&refresh_, &QTimer::timeout, this, [this] {
        const auto state = decoder_.status();
        updateDisplay(state, false);
        emit statusChanged(statusText(state));
        refreshRates();
        emit receiveHealthChanged(receiveHealth());
    });
    connect(&receiver, &transport::UdpVideoReceiver::statusChanged, this, [this, &receiver] {
        if (receiver.status().state != video::UdpVideoState::Bound) {
            stop();
            if (receiver.status().state == video::UdpVideoState::BindFailed)
                setDisplayState(QStringLiteral("视频端口绑定失败，请查看运行信息"));
            else if (receiver.status().state == video::UdpVideoState::ReadFailed)
                setDisplayState(QStringLiteral("视频接收失败，请查看运行信息"));
            return;
        }
        if (refresh_.isActive())
            return;
        if (traceVideo_)
            traceOrigin_ = Clock::now();
        decoder_.start([this](video::DecodedVideoFrame frame) {
            auto *sample = sampleFor(frame.index);
            auto *entry = timeline_ ? timeline_->picture(frame.index) : nullptr;
            if (sample || entry) {
                // Hashing 1080p pixels inline can block the decoder past the
                // input queue budget. Share at most one frame with a helper.
                // When busy, hash here instead of queuing or skipping samples.
                const auto record = [sample, entry, frame] {
                    const auto digest = pixelDigest(frame.pixels);
                    if (sample)
                        sample->picture = {frame.width, frame.height, digest};
                    if (entry)
                        entry->setContent(frame.width, frame.height, digest);
                };
                if (!hashWorker_.tryStart(record))
                    record();
            }
            queueFrame(std::move(frame));
        });
        setDisplayState(QStringLiteral("等待模拟画面"));
        refresh_.start();
        refreshRates();
        emit statusChanged(statusText(decoder_.status()));
        emit receiveHealthChanged(receiveHealth());
    });
    connect(&receiver, &transport::UdpVideoReceiver::frameAssembled, this,
            [this](quint16 frameId, const QByteArray &bytes, const QString &address, quint16 port,
                   Clock::time_point assembledAt) {
        if (!refresh_.isActive())
            return;
        if (port_ != 0 && (port != port_ || address != address_)) {
            const auto state = decoder_.status();
            if (state.phase != video::HevcStreamPhase::Idle || state.pendingFrames) {
                ++otherSourceFrames_;
                return;
            }
        }
        video::HevcSubmission submission;
        const bool accepted = decoder_.submit(bytes, traceVideo_ ? &submission : nullptr);
        if (traceVideo_)
            queueTrace_.record(frameId, bytes.size(), submission);
        if (accepted) {
            lastInput_ = Clock::now();
            // Stop at the last accepted input. FFmpeg can return delayed pictures
            // during idle drain, after playback of this recording has stopped.
            if (traceVideo_) {
                timingAtLastInput_ = displayTiming_;
                // Input and output ordinals can differ (e.g. delayed B pictures).
                // Keep only a digest, after admission and outside the queue lock.
                auto *sample = sampleFor(queueTrace_.accepted);
                auto *entry = timeline_ ? timeline_->input(queueTrace_.accepted) : nullptr;
                if (sample || entry) {
                    const auto digest = QCryptographicHash::hash(bytes, QCryptographicHash::Sha256);
                    if (sample)
                        sample->input = {frameId, bytes.size(), traceTimeNs(assembledAt), digest};
                    if (entry) {
                        entry->timeNs = traceTimeNs(assembledAt);
                        entry->setContent(frameId, quint32(bytes.size()), digest);
                    }
                }
            }
            address_ = address;
            port_ = port;
        }
    });
}

SimulationVideoDecode::FrameSample *SimulationVideoDecode::sampleFor(qint64 index)
{
    return index > 0 && index <= qint64(samples_.size()) ? &samples_[index - 1] : nullptr;
}

void SimulationVideoDecode::writeSamples(const video::HevcStreamStatus &last)
{
    // Both workers have stopped. Preserve the original prefix and emit only
    // bounded tail batches, never a single JSON line the size of a whole replay.
    const auto log = [this](const QString &event, const QJsonDocument &data) {
        emit logRecord(QStringLiteral("info"), event, QString::fromUtf8(data.toJson(QJsonDocument::Compact)));
    };
    static_assert(ReplayLimit % TraceBatch == 0);
    int inputs = 0;
    int pictures = 0;
    for (int base = 0; base < int(samples_.size()); base += TraceBatch) {
        QJsonArray compressed;
        QJsonArray decoded;
        for (int i = base; i < base + TraceBatch; ++i) {
            auto &sample = samples_[i];
            const auto &input = sample.input;
            if (input.bytes)
                compressed.append(QJsonObject{{"index", i + 1}, {"frameId", input.frameId}, {"bytes", input.bytes},
                    {"assembledNs", input.assembledNs}, {"sha256", QString::fromLatin1(input.digest.toHex())}});
            const auto &picture = sample.picture;
            if (picture.width) {
                const auto time = sample.presentedNs ? QJsonValue(*sample.presentedNs) : QJsonValue(QJsonValue::Null);
                decoded.append(QJsonObject{{"index", i + 1}, {"width", picture.width}, {"height", picture.height},
                    {"sha256", QString::fromLatin1(picture.digest.toHex())}, {"presentedNs", time}});
            }
            sample = {};
        }
        inputs += int(compressed.size());
        pictures += int(decoded.size());
        if (base == 0) {
            log(QStringLiteral("video.input_samples"), QJsonDocument(compressed));
            for (const auto &item : std::as_const(decoded))
                log(QStringLiteral("video.decode_frame"), QJsonDocument(item.toObject()));
        } else {
            if (!compressed.isEmpty())
                log(QStringLiteral("video.replay_inputs"), QJsonDocument(compressed));
            if (!decoded.isEmpty())
                log(QStringLiteral("video.replay_frames"), QJsonDocument(decoded));
        }
    }
    if (extendedTrace()) {
        const auto examples = [](const MissedRange &range) {
            QJsonArray items;
            for (const auto &item : range.first)
                items.append(QJsonObject{{"index", item.index}, {"reason", QString::fromLatin1(item.reason)}});
            return items;
        };
        const QJsonObject misses{{"limitPerRange", TraceBatch}, {"prefix", examples(prefixMisses_)},
            {"tail", examples(tailMisses_)},
            {"omittedPrefix", prefixMisses_.count - qint64(prefixMisses_.first.size())},
            {"omittedTail", tailMisses_.count - qint64(tailMisses_.first.size())}};
        log(timeline_ ? QStringLiteral("video.timeline_undelivered") : QStringLiteral("video.replay_undelivered"),
            QJsonDocument(misses));
        prefixMisses_.first.clear();
        tailMisses_.first.clear();
        prefixMisses_.count = tailMisses_.count = 0;
        if (timeline_) {
            timeline_->writeAndClear(queueTrace_.accepted, qint64(last.decodedFrames), log);
            return;
        }
        const QJsonObject summary{{"limit", ReplayLimit}, {"inputs", inputs}, {"pictures", pictures},
            {"omittedInputs", queueTrace_.accepted - inputs}, {"omittedPictures", qint64(last.decodedFrames) - pictures}};
        log(QStringLiteral("video.replay_trace"), QJsonDocument(summary));
    }
}

qint64 SimulationVideoDecode::traceTimeNs(Clock::time_point at) const
{
    return std::chrono::duration_cast<std::chrono::nanoseconds>(at - traceOrigin_).count();
}

void SimulationVideoDecode::setVideoSink(QVideoSink *sink)
{
    if (sink_ == sink)
        return;
    if (sink_)
        sink_->setVideoFrame({});
    sink_ = sink;
    lastSinkDelivery_ = {};
    deliverCurrentFrame();
    emit videoSinkChanged();
    emit receiveHealthChanged(receiveHealth());
}

void SimulationVideoDecode::recordUndelivered(int index, const char *reason)
{
    ++queueTrace_.undelivered;
    if (!extendedTrace())
        return;
    // The GUI can retire an older picture after several newer ones in the
    // worker slot. Keep the lowest output ordinals, not the first callbacks.
    auto &range = index <= ReplayLimit ? prefixMisses_ : tailMisses_;
    ++range.count;
    auto &items = range.first;
    if (items.size() == TraceBatch) {
        if (index > items.back().index)
            return;
        items.pop_back();
    }
    const auto position = std::lower_bound(items.begin(), items.end(), index,
        [](const MissedRange::Item &item, int key) { return item.index < key; });
    items.insert(position, MissedRange::Item{index, reason});
}

void SimulationVideoDecode::queueFrame(video::DecodedVideoFrame frame)
{
    QMutexLocker lock(&frameMutex_);
    // Count every worker output before the GUI's latest-frame slot coalesces it.
    // Idle drain also produces real pixels; timestamp those at delivery, not input.
    const auto now = Clock::now();
    decodeRate_.record(std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()).count());
    if (traceVideo_ && pendingFrame_)
        recordUndelivered(pendingFrame_->index, "pendingReplaced");
    pendingFrame_ = std::move(frame);
    pendingSince_ = now;
    if (!deliveryScheduled_) {
        deliveryScheduled_ = true;
        QMetaObject::invokeMethod(this, &SimulationVideoDecode::presentLatest, Qt::QueuedConnection);
    }
}

void SimulationVideoDecode::refreshRates()
{
    quint64 count;
    qint64 nowMs;
    {
        QMutexLocker lock(&frameMutex_);
        nowMs = std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now().time_since_epoch()).count();
        count = decodeRate_.countAt(nowMs);
    }
    emit decodeRateChanged(QStringLiteral("最近 1 秒解码输出：%1 帧/秒").arg(count));
    emit presentationRateChanged(QStringLiteral("最近 1 秒控件交付：%1 帧/秒").arg(presentationRate_.countAt(nowMs)));
}

QJsonObject SimulationVideoDecode::diagnosticSnapshot()
{
    const bool active = refresh_.isActive();
    // Decoder status and GUI state are sampled sequentially, not a hardware timestamp.
    const auto status = decoder_.status();
    quint64 decodedRate;
    qint64 nowMs;
    {
        QMutexLocker lock(&frameMutex_);
        nowMs = std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now().time_since_epoch()).count();
        decodedRate = decodeRate_.countAt(nowMs);
    }
    const bool hasFrame = currentFrame_.isValid();
    const auto now = Clock::now();
    const bool expired = hasFrame && (stale_ || !status.error.isEmpty()
        || status.phase == video::HevcStreamPhase::WaitingForPicture
        || now - lastInput_ >= FrameTimeout || now - lastOutput_ >= FrameTimeout);
    QString state = QStringLiteral("stopped");
    if (active) {
        if (!status.error.isEmpty()) state = QStringLiteral("error");
        else if (expired) state = QStringLiteral("stale");
        else state = hasFrame ? QStringLiteral("playing") : QStringLiteral("waiting");
    }
    QString phase = QStringLiteral("idle");
    if (status.phase == video::HevcStreamPhase::WaitingForPicture) phase = QStringLiteral("waiting_for_picture");
    if (status.phase == video::HevcStreamPhase::Decoding) phase = QStringLiteral("decoding");
    return {{"state", state}, {"phase", phase},
        {"decoded_frames_total", QString::number(status.decodedFrames)},
        {"decoded_frames_last_second", active ? QJsonValue(QString::number(decodedRate)) : QJsonValue(QJsonValue::Null)},
        {"presented_frames_last_second", active ? QJsonValue(QString::number(presentationRate_.countAt(nowMs))) : QJsonValue(QJsonValue::Null)},
        {"pending_frames", status.pendingFrames}, {"pending_bytes", status.pendingBytes},
        {"dropped_frames_total", QString::number(status.droppedFrames)},
        {"other_source_frames_total", QString::number(otherSourceFrames_)},
        {"width", status.width > 0 ? QJsonValue(status.width) : QJsonValue(QJsonValue::Null)},
        {"height", status.height > 0 ? QJsonValue(status.height) : QJsonValue(QJsonValue::Null)},
        {"has_frame", hasFrame}, {"frame_stale", expired}, {"sink_attached", bool(sink_)},
        {"error_present", !status.error.isEmpty()}, {"diagnostic_present", !status.diagnostic.isEmpty()}};
}

video::VideoReceiveHealth SimulationVideoDecode::receiveHealth() const
{
    if (!refresh_.isActive()) return {};
    const auto state = decoder_.status();
    const auto now = Clock::now();
    using Delivery = video::VideoDeliveryState;
    auto delivery = Delivery::Detached;
    if (sink_) {
        if (lastSinkDelivery_ == Clock::time_point{}) delivery = Delivery::Waiting;
        else delivery = now - lastSinkDelivery_ >= FrameTimeout ? Delivery::Stale : Delivery::Fresh;
    }
    const bool waiting = state.phase == video::HevcStreamPhase::WaitingForPicture;
    if (!state.error.isEmpty()) return {video::VideoReceiveState::Error, waiting, state.error, delivery};
    if (!currentFrame_.isValid()) return {video::VideoReceiveState::Waiting, waiting, {}, delivery};
    const bool expired = stale_ || waiting || now - lastInput_ >= FrameTimeout
        || now - lastOutput_ >= FrameTimeout;
    return {expired ? video::VideoReceiveState::Stale : video::VideoReceiveState::Playing, waiting, {}, delivery};
}

void SimulationVideoDecode::QueueTrace::record(quint16 frameId, qsizetype bytes,
                                                const video::HevcSubmission &submission)
{
    peakFrames = qMax(peakFrames, submission.pendingFrames);
    peakBytes = qMax(peakBytes, submission.pendingBytes);
    if (submission.result == video::HevcSubmission::Result::Accepted) {
        ++accepted;
        return;
    }
    if (++rejected == 1) {
        firstRejection = QJsonObject{{"attempt", accepted + rejected}, {"frameId", frameId}, {"bytes", bytes},
            {"reason", rejectionReason(submission.result)}, {"pendingFrames", submission.pendingFrames},
            {"pendingBytes", submission.pendingBytes}};
    }
}

QJsonObject SimulationVideoDecode::QueueTrace::summary(const video::HevcStreamStatus &last) const
{
    return {{"accepted", accepted}, {"rejected", rejected}, {"firstRejection", firstRejection},
            {"peakFrames", peakFrames}, {"peakBytes", peakBytes},
            {"clearedOnError", qint64(last.clearedOnError)}, {"clearedOnStop", qint64(last.clearedOnStop)},
            {"decoded", qint64(last.decodedFrames)}, {"delivered", delivered}, {"undelivered", undelivered}};
}

void SimulationVideoDecode::DisplayTiming::record(Clock::time_point now, int output)
{
    if (previous) {
        const auto gap = now - *previous;
        ++intervals;
        elapsed += gap;
        if (gap > std::chrono::milliseconds(100))
            ++over100ms;
        // A tie retains the first interval, even for two equal timestamps.
        if (intervals == 1 || gap > maxGap) {
            maxGap = gap;
            longestInterval = intervals;
            fromOutput = previousOutput;
            toOutput = output;
            gapEnd = now;
        }
    }
    previous = now;
    previousOutput = output;
}

void SimulationVideoDecode::deliverCurrentFrame()
{
    if (!sink_)
        return;
    const auto frame = currentFrame_;
    // Count the first actual delivery, including a first sink attached after
    // decoding. Reattaching an already delivered frame and clearing a sink do
    // not count. Set these before notifying the sink: its synchronous callback
    // may detach it (delivery still counts) or stop/reopen (stop clears it).
    if (!currentFrameDelivered_ && frame.isValid() && refresh_.isActive()) {
        currentFrameDelivered_ = true;
        const auto now = Clock::now();
        lastSinkDelivery_ = now;
        presentationRate_.record(std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()).count());
        if (traceVideo_) {
            ++queueTrace_.delivered;
            displayTiming_.record(now, currentIndex_);
            if (auto *sample = sampleFor(currentIndex_))
                sample->presentedNs = traceTimeNs(now);
            if (timeline_) {
                if (auto *entry = timeline_->picture(currentIndex_))
                    entry->timeNs = traceTimeNs(now);
            }
        }
    }
    sink_->setVideoFrame(frame);
}

void SimulationVideoDecode::presentLatest()
{
    std::optional<video::DecodedVideoFrame> frame;
    {
        QMutexLocker lock(&frameMutex_);
        deliveryScheduled_ = false;
        frame.swap(pendingFrame_);
        if (!frame)
            return;
        if (traceVideo_ && currentFrame_.isValid() && !currentFrameDelivered_)
            recordUndelivered(currentIndex_, "currentReplaced");
        lastOutput_ = pendingSince_;
    }
    currentIndex_ = frame->index;
    currentFrame_ = QVideoFrame(std::make_unique<SimulationPixelBuffer>(std::move(*frame)));
    currentFrameDelivered_ = false;
    deliverCurrentFrame();
    updateDisplay(decoder_.status(), true);
    emit receiveHealthChanged(receiveHealth());
}

void SimulationVideoDecode::updateDisplay(const video::HevcStreamStatus &state, bool newFrame)
{
    if (!state.error.isEmpty()) {
        const bool hasFrame = currentFrame_.isValid();
        setDisplayState(hasFrame ? QStringLiteral("画面已过期 · 解码失败，请查看运行信息")
                                 : QStringLiteral("解码失败，请查看运行信息"), hasFrame);
    } else if (state.phase == video::HevcStreamPhase::WaitingForPicture) {
        const bool hasFrame = currentFrame_.isValid();
        setDisplayState(hasFrame ? QStringLiteral("画面已过期 · 等待可解码画面")
                                 : QStringLiteral("等待可解码画面"), hasFrame);
    } else if (currentFrame_.isValid()) {
        const auto now = Clock::now();
        // Draining a quiet recording can deliver delayed pixels. New input alone
        // must also never relabel a stale picture before a new frame arrives.
        const bool expired = now - lastInput_ >= FrameTimeout || now - lastOutput_ >= FrameTimeout
                             || (stale_ && !newFrame);
        setDisplayState(expired ? QStringLiteral("画面已过期") : QStringLiteral("正在播放"), expired);
    }
}

void SimulationVideoDecode::setDisplayState(const QString &text, bool stale)
{
    if (displayStatus_ == text && stale_ == stale)
        return;
    displayStatus_ = text;
    stale_ = stale;
    emit displayStateChanged();
}

QString SimulationVideoDecode::statusText(const video::HevcStreamStatus &state) const
{
    QString detail;
    switch (state.phase) {
    case video::HevcStreamPhase::Idle: detail = QStringLiteral("等待输入"); break;
    case video::HevcStreamPhase::WaitingForPicture:
        detail = QStringLiteral("等待可解码画面（参数集和关键帧）");
        break;
    case video::HevcStreamPhase::Decoding: detail = QStringLiteral("正在解码"); break;
    }
    detail += QStringLiteral(" · 已解码 %1 帧").arg(state.decodedFrames);
    if (state.width > 0)
        detail += QStringLiteral(" · %1×%2").arg(state.width).arg(state.height);
    detail += QStringLiteral(" · 排队 %1 帧 / %2 字节 · 输入丢弃 %3 帧")
                  .arg(state.pendingFrames).arg(state.pendingBytes).arg(state.droppedFrames);
    if (otherSourceFrames_)
        detail += QStringLiteral(" · 忽略其他发送端 %1 帧").arg(otherSourceFrames_);
    if (!state.error.isEmpty())
        detail += QStringLiteral("\n解码错误 · %1。请检查视频源和 FFmpeg，必要时停止并重新启动数据源。").arg(state.error);
    if (!state.diagnostic.isEmpty())
        detail += QStringLiteral("\nFFmpeg 最近诊断 · ") + state.diagnostic.simplified().right(320);
    return QStringLiteral("本机模拟解码 · ") + detail;
}

void SimulationVideoDecode::stop()
{
    if (refresh_.isActive()) {
        refresh_.stop();
        const auto last = decoder_.stop();
        // No more callbacks after join. A wakeup already on the GUI queue can
        // now only take an empty slot or a frame produced by the next session.
        {
            QMutexLocker lock(&frameMutex_);
            if (traceVideo_) {
                if (pendingFrame_)
                    recordUndelivered(pendingFrame_->index, "pendingStopped");
                if (currentFrame_.isValid() && !currentFrameDelivered_)
                    recordUndelivered(currentIndex_, "currentStopped");
            }
            pendingFrame_.reset();
            decodeRate_.clear();
        }
        currentFrame_ = {};
        currentIndex_ = 0;
        currentFrameDelivered_ = false;
        lastSinkDelivery_ = {};
        presentationRate_.clear();
        if (sink_)
            sink_->setVideoFrame({});
        if (traceVideo_) {
            hashWorker_.waitForDone();
            writeSamples(last);
            emit logRecord(QStringLiteral("info"), QStringLiteral("video.decode_queue"),
                           QString::fromUtf8(QJsonDocument(queueTrace_.summary(last)).toJson(QJsonDocument::Compact)));
            queueTrace_ = {};
            const auto &timing = timingAtLastInput_;
            const qint64 elapsedNs = std::chrono::duration_cast<std::chrono::nanoseconds>(timing.elapsed).count();
            QJsonObject data{{"intervals", timing.intervals}, {"elapsedNs", elapsedNs},
                {"over100ms", timing.over100ms},
                {"maxGapMs", std::chrono::duration<double, std::milli>(timing.maxGap).count()}};
            if (extendedTrace()) {
                // Freeze both endpoints at the same last accepted input as the
                // existing counters. Drain deliveries still count in the queue.
                data["lastNs"] = timing.previous ? QJsonValue(traceTimeNs(*timing.previous)) : QJsonValue::Null;
                QJsonValue longest = QJsonValue::Null;
                if (timing.intervals) {
                    longest = QJsonObject{{"interval", timing.longestInterval},
                        {"fromOutput", timing.fromOutput}, {"toOutput", timing.toOutput},
                        {"fromNs", traceTimeNs(timing.gapEnd - timing.maxGap)},
                        {"toNs", traceTimeNs(timing.gapEnd)}};
                }
                data["longest"] = longest;
            }
            traceOrigin_ = {};
            emit logRecord(QStringLiteral("info"), QStringLiteral("video.display_timing"),
                           QString::fromUtf8(QJsonDocument(data).toJson(QJsonDocument::Compact)));
            displayTiming_ = {};
            timingAtLastInput_ = {};
        }
        emit logRecord(last.error.isEmpty() && last.diagnostic.isEmpty() ? QStringLiteral("info") : QStringLiteral("warning"),
                       QStringLiteral("video.decode_summary"), statusText(last));
        address_.clear();
        port_ = 0;
        otherSourceFrames_ = 0;
    }
    setDisplayState(QStringLiteral("已停止"));
    emit decodeRateChanged(QStringLiteral("最近 1 秒解码输出：—"));
    emit presentationRateChanged(QStringLiteral("最近 1 秒控件交付：—"));
    emit statusChanged(QStringLiteral("本机模拟解码 · 已停止 · 已解码 0 帧"));
    emit receiveHealthChanged(receiveHealth());
}

} // namespace rm27::client
