#include "SimulationVideoTrace.h"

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

// 日志 over100ms 固定记录超过 100 毫秒的间隔，与画面过期阈值无关。
constexpr auto LongInterval = std::chrono::milliseconds(100);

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
    // 解码线程和摘要线程可同时计算不同画面，每次调用独立持有系统句柄。
    QByteArray digest(32, Qt::Uninitialized);
    BCRYPT_ALG_HANDLE algorithm = nullptr;
    if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0) {
        BCRYPT_HASH_HANDLE hash = nullptr;
        // BCryptHashData 的输入参数类型可写，实际只读。
        auto *data = reinterpret_cast<PUCHAR>(const_cast<char *>(bytes.constData()));
        const bool ok = BCryptCreateHash(algorithm, &hash, nullptr, 0, nullptr, 0, 0) == 0
            && BCryptHashData(hash, data, ULONG(bytes.size()), 0) == 0
            && BCryptFinishHash(hash, reinterpret_cast<PUCHAR>(digest.data()), ULONG(digest.size()), 0) == 0;
        if (hash) {
            BCryptDestroyHash(hash);
        }
        BCryptCloseAlgorithmProvider(algorithm, 0);
        if (ok) {
            return digest;
        }
    }
#endif
    return QCryptographicHash::hash(bytes, QCryptographicHash::Sha256);
}

} // namespace

SimulationVideoTrace::SimulationVideoTrace(SimulationVideoDecode::Trace mode)
    : timeline_(mode == SimulationVideoDecode::Trace::Timeline ? std::make_unique<SimulationVideoTimeline>() : nullptr),
      samples_(mode == SimulationVideoDecode::Trace::Replay ? ReplayLimit : TraceBatch)
{
    if (extendedTrace()) {
        prefixMisses_.first.reserve(TraceBatch);
        tailMisses_.first.reserve(TraceBatch);
    }
    hashWorker_.setMaxThreadCount(1);
}

void SimulationVideoTrace::start()
{
    traceOrigin_ = Clock::now();
}

void SimulationVideoTrace::recordSubmission(quint16 frameId, qsizetype bytes,
                                           const video::HevcSubmission &submission)
{
    queueTrace_.record(frameId, bytes, submission);
}

void SimulationVideoTrace::recordInput(quint16 frameId, const QByteArray &bytes, Clock::time_point assembledAt)
{
    // 排空仍可能交帧。播放间隔以最后一次接受输入时的统计为准。
    timingAtLastInput_ = displayTiming_;
    auto *sample = sampleFor(queueTrace_.accepted);
    auto *entry = timeline_ ? timeline_->input(queueTrace_.accepted) : nullptr;
    if (!sample && !entry) {
        return;
    }
    const auto digest = QCryptographicHash::hash(bytes, QCryptographicHash::Sha256);
    const auto assembledNs = traceTimeNs(assembledAt);
    if (sample) {
        sample->input = {frameId, bytes.size(), assembledNs, digest};
    }
    if (entry) {
        entry->timeNs = assembledNs;
        entry->setContent(frameId, quint32(bytes.size()), digest);
    }
}

void SimulationVideoTrace::recordPicture(const video::DecodedVideoFrame &frame)
{
    auto *sample = sampleFor(frame.index);
    auto *entry = timeline_ ? timeline_->picture(frame.index) : nullptr;
    if (!sample && !entry) {
        return;
    }

    // 摘要线程最多多持有一帧。它忙时在解码线程直接完成，避免另起无界队列。
    const auto record = [sample, entry, frame] {
        const auto digest = pixelDigest(frame.pixels);
        if (sample) {
            sample->picture = {frame.width, frame.height, digest};
        }
        if (entry) {
            entry->setContent(frame.width, frame.height, digest);
        }
    };
    if (!hashWorker_.tryStart(record)) {
        record();
    }
}

void SimulationVideoTrace::recordDelivery(int index, Clock::time_point now)
{
    ++queueTrace_.delivered;
    displayTiming_.record(now, index);
    if (auto *sample = sampleFor(index)) {
        sample->presentedNs = traceTimeNs(now);
    }
    if (auto *entry = timeline_ ? timeline_->picture(index) : nullptr) {
        entry->timeNs = traceTimeNs(now);
    }
}

SimulationVideoTrace::FrameSample *SimulationVideoTrace::sampleFor(qint64 index)
{
    return index > 0 && index <= qint64(samples_.size()) ? &samples_[index - 1] : nullptr;
}

void SimulationVideoTrace::writeBatch(int base, SampleCounts &counts, const Log &log)
{
    QJsonArray compressed;
    QJsonArray decoded;
    for (int i = base; i < base + TraceBatch; ++i) {
        auto &sample = samples_[i];
        const auto &input = sample.input;
        if (input.bytes) {
            compressed.append(QJsonObject{{"index", i + 1}, {"frameId", input.frameId}, {"bytes", input.bytes},
                {"assembledNs", input.assembledNs}, {"sha256", QString::fromLatin1(input.digest.toHex())}});
        }
        const auto &picture = sample.picture;
        if (picture.width) {
            const auto presentedNs = sample.presentedNs ? QJsonValue(*sample.presentedNs) : QJsonValue(QJsonValue::Null);
            decoded.append(QJsonObject{{"index", i + 1}, {"width", picture.width}, {"height", picture.height},
                {"sha256", QString::fromLatin1(picture.digest.toHex())}, {"presentedNs", presentedNs}});
        }
        sample = {};
    }
    counts.inputs += int(compressed.size());
    counts.pictures += int(decoded.size());
    if (base == 0) {
        log(QStringLiteral("video.input_samples"), QJsonDocument(compressed));
        for (const auto &item : std::as_const(decoded)) {
            log(QStringLiteral("video.decode_frame"), QJsonDocument(item.toObject()));
        }
    } else {
        if (!compressed.isEmpty()) {
            log(QStringLiteral("video.replay_inputs"), QJsonDocument(compressed));
        }
        if (!decoded.isEmpty()) {
            log(QStringLiteral("video.replay_frames"), QJsonDocument(decoded));
        }
    }
}

void SimulationVideoTrace::writeUndelivered(const Log &log)
{
    const auto examples = [](const MissedRange &range) {
        QJsonArray items;
        for (const auto &item : range.first) {
            items.append(QJsonObject{{"index", item.index}, {"reason", QString::fromLatin1(item.reason)}});
        }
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
}

void SimulationVideoTrace::writeSamples(const video::HevcStreamStatus &last, const Log &log)
{
    // 首批沿用逐帧记录格式，后续按固定大小写出，保持离线工具兼容。
    static_assert(ReplayLimit % TraceBatch == 0);
    SampleCounts counts;
    for (int base = 0; base < int(samples_.size()); base += TraceBatch) {
        writeBatch(base, counts, log);
    }
    if (!extendedTrace()) {
        return;
    }
    writeUndelivered(log);
    if (timeline_) {
        timeline_->writeAndClear(queueTrace_.accepted, qint64(last.decodedFrames), log);
        return;
    }
    const QJsonObject summary{
        {"limit", ReplayLimit},
        {"inputs", counts.inputs},
        {"pictures", counts.pictures},
        {"omittedInputs", queueTrace_.accepted - counts.inputs},
        {"omittedPictures", qint64(last.decodedFrames) - counts.pictures}
    };
    log(QStringLiteral("video.replay_trace"), QJsonDocument(summary));
}

qint64 SimulationVideoTrace::traceTimeNs(Clock::time_point at) const
{
    return std::chrono::duration_cast<std::chrono::nanoseconds>(at - traceOrigin_).count();
}

void SimulationVideoTrace::recordUndelivered(int index, const char *reason)
{
    ++queueTrace_.undelivered;
    if (!extendedTrace()) {
        return;
    }
    // 两端替换画面的先后顺序不固定，保留最小的输出序号。
    auto &range = index <= ReplayLimit ? prefixMisses_ : tailMisses_;
    ++range.count;
    auto &items = range.first;
    if (items.size() == TraceBatch) {
        if (index > items.back().index) {
            return;
        }
        items.pop_back();
    }
    const auto position = std::lower_bound(items.begin(), items.end(), index,
        [](const MissedRange::Item &item, int key) { return item.index < key; });
    items.insert(position, MissedRange::Item{index, reason});
}

void SimulationVideoTrace::QueueTrace::record(quint16 frameId, qsizetype bytes,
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

QJsonObject SimulationVideoTrace::QueueTrace::summary(const video::HevcStreamStatus &last) const
{
    return {{"accepted", accepted}, {"rejected", rejected}, {"firstRejection", firstRejection},
            {"peakFrames", peakFrames}, {"peakBytes", peakBytes},
            {"clearedOnError", qint64(last.clearedOnError)}, {"clearedOnStop", qint64(last.clearedOnStop)},
            {"decoded", qint64(last.decodedFrames)}, {"delivered", delivered}, {"undelivered", undelivered}};
}

void SimulationVideoTrace::DisplayTiming::record(Clock::time_point now, int output)
{
    if (previous) {
        const auto gap = now - *previous;
        ++intervals;
        elapsed += gap;
        if (gap > LongInterval) {
            ++over100Ms;
        }
        // 间隔并列时保留最早的一对。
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

QJsonObject SimulationVideoTrace::timingSummary() const
{
    const auto &timing = timingAtLastInput_;
    const qint64 elapsedNs = std::chrono::duration_cast<std::chrono::nanoseconds>(timing.elapsed).count();
    QJsonObject data{{"intervals", timing.intervals}, {"elapsedNs", elapsedNs},
        {"over100ms", timing.over100Ms},
        {"maxGapMs", std::chrono::duration<double, std::milli>(timing.maxGap).count()}};
    if (extendedTrace()) {
        // 间隔和端点均截止最后一次入队，排空画面仍计入交付总数。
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
    return data;
}

void SimulationVideoTrace::finish(const video::HevcStreamStatus &last, const Log &log)
{
    hashWorker_.waitForDone();
    writeSamples(last, log);
    log(QStringLiteral("video.decode_queue"), QJsonDocument(queueTrace_.summary(last)));
    queueTrace_ = {};
    const auto timing = timingSummary();
    traceOrigin_ = {};
    log(QStringLiteral("video.display_timing"), QJsonDocument(timing));
    displayTiming_ = {};
    timingAtLastInput_ = {};
}

} // namespace rm27::client
