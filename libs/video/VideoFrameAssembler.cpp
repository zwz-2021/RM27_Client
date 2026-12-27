#include "video/VideoFrameAssembler.h"

#include <algorithm>
#include <iterator>

namespace rm27::video {

void VideoFrameAssembler::removePending(PendingIterator frame)
{
    stats_.bufferedBytes -= frame->receivedBytes;
    stats_.bufferedFragments -= static_cast<int>(frame->fragments.size());
    --stats_.pendingFrames;
    pending_.erase(frame);
}

void VideoFrameAssembler::remember(const FrameKey &key, qint64 nowMs)
{
    if (recent_.size() == MaxRecentFrames) {
        recent_.pop_front();
    }
    recent_.push_back({key, nowMs + FrameTimeoutMs});
}

bool VideoFrameAssembler::expire(qint64 nowMs)
{
    while (!recent_.empty() && recent_.front().untilMs <= nowMs) {
        recent_.pop_front();
    }
    bool changed = false;
    while (!pending_.empty() && pending_.front().deadlineMs <= nowMs) {
        remember(pending_.front().key, nowMs);
        removePending(pending_.begin());
        ++stats_.timeoutFrames;
        changed = true;
    }
    return changed;
}

std::optional<qint64> VideoFrameAssembler::nextDeadlineMs() const
{
    if (pending_.empty()) {
        return std::nullopt;
    }
    return pending_.front().deadlineMs;
}

void VideoFrameAssembler::reset()
{
    pending_.clear();
    recent_.clear();
    completedCopies_ = {};
    stats_ = {};
}

std::optional<QByteArray> VideoFrameAssembler::accept(const QString &sourceAddress, quint16 sourcePort,
                                                     const UdpVideoHeader &header, QByteArrayView payload,
                                                     qint64 nowMs)
{
    expire(nowMs);
    const FrameKey key{sourceAddress, sourcePort, header.frameId};
    if (std::any_of(recent_.begin(), recent_.end(), [&](const Closed &entry) { return entry.key == key; })) {
        ++stats_.ignoredLateFragments;
        return std::nullopt;
    }
    auto frame = std::find_if(pending_.begin(), pending_.end(),
                              [&](const Pending &entry) { return entry.key == key; });
    const auto drop = [&](quint64 &counter) {
        if (frame != pending_.end()) {
            removePending(frame);
        }
        ++counter;
        remember(key, nowMs);
        return std::nullopt;
    };
    if (frame != pending_.end() && frame->declaredBytes != header.frameBytes) {
        return drop(stats_.conflictFrames);
    }
    if (!header.acceptsPayload(payload.size())) {
        return drop(stats_.conflictFrames);
    }
    if (header.frameBytes > MaxFrameBytes) {
        return drop(stats_.limitFrames);
    }
    if (frame == pending_.end()) {
        if (stats_.pendingFrames == MaxPendingFrames) {
            return drop(stats_.limitFrames);
        }
        pending_.push_back({key, header.frameBytes, nowMs + FrameTimeoutMs, 0, {}});
        frame = std::prev(pending_.end());
        ++stats_.pendingFrames;
    }

    switch (storeFragment(*frame, header.fragmentIndex, payload)) {
    case FragmentResult::Conflict:
        return drop(stats_.conflictFrames);
    case FragmentResult::OverBudget:
        return drop(stats_.limitFrames);
    case FragmentResult::Duplicate:
        ++stats_.duplicateFragments;
        return std::nullopt;
    case FragmentResult::Stored:
        break;
    }

    // 单片也可能直接完成，在释放在途缓存前计入峰值。
    updatePeaks(*frame);
    if (frame->receivedBytes != static_cast<int>(frame->declaredBytes)) {
        return std::nullopt;
    }

    auto bytes = concatenate(*frame);
    removePending(frame);
    remember(key, nowMs);
    ++stats_.completedFrames;
    return bytes;
}

VideoFrameAssembler::FragmentResult VideoFrameAssembler::storeFragment(
    Pending &frame, quint16 index, QByteArrayView payload)
{
    auto &fragments = frame.fragments;
    const auto existing = fragments.find(index);
    if (existing != fragments.end()) {
        return QByteArrayView(existing->second) == payload
            ? FragmentResult::Duplicate : FragmentResult::Conflict;
    }

    const int payloadBytes = static_cast<int>(payload.size());
    const int nextBytes = frame.receivedBytes + payloadBytes;
    const int declaredBytes = static_cast<int>(frame.declaredBytes);
    const int fragmentCount = static_cast<int>(fragments.size()) + 1;
    // 通信第 2 章未约定首片从几开始。限制的是片数，不能把绝对序号当成片数。
    const int lowestIndex = fragments.empty() ? index : std::min(fragments.begin()->first, index);
    const int highestIndex = fragments.empty() ? index : std::max(fragments.rbegin()->first, index);
    const int span = highestIndex - lowestIndex + 1;
    if (span > MaxFragmentsPerFrame) {
        return FragmentResult::OverBudget;
    }

    // 实收区间内每个缺号至少占 1 字节。总长相等但中间缺片也不能交付。
    const int missingFragments = span - fragmentCount;
    if (nextBytes + missingFragments > declaredBytes) {
        return FragmentResult::Conflict;
    }
    const int slotsLeft = MaxFragmentsPerFrame - fragmentCount;
    if (nextBytes + slotsLeft * MaxFragmentBytes < declaredBytes
        || stats_.bufferedBytes + payloadBytes > MaxBufferedBytes
        || stats_.bufferedFragments == MaxBufferedFragments) {
        return FragmentResult::OverBudget;
    }

    fragments.emplace(index, QByteArray(payload.data(), payloadBytes));
    frame.receivedBytes = nextBytes;
    stats_.bufferedBytes += payloadBytes;
    ++stats_.bufferedFragments;
    return FragmentResult::Stored;
}

void VideoFrameAssembler::updatePeaks(const Pending &frame)
{
    auto &peaks = stats_.peaks;
    peaks.frameBytes = std::max(peaks.frameBytes, frame.receivedBytes);
    peaks.frameFragments = std::max(peaks.frameFragments, static_cast<int>(frame.fragments.size()));
    peaks.pendingFrames = std::max(peaks.pendingFrames, stats_.pendingFrames);
    peaks.bufferedBytes = std::max(peaks.bufferedBytes, stats_.bufferedBytes);
    peaks.bufferedFragments = std::max(peaks.bufferedFragments, stats_.bufferedFragments);
}

QByteArray VideoFrameAssembler::concatenate(const Pending &frame)
{
    // 仅按实收长度分配，绝不直接信任线上声明的总长。
    QByteArray temporary;
    QByteArray *bytes = &temporary;
    if (frame.receivedBytes <= CopyLimitBytes) {
        for (auto &copy : completedCopies_) {
            if (copy.isEmpty() || copy.isDetached()) {
                bytes = &copy;
                break;
            }
        }
    }
    bytes->resize(0);
    bytes->reserve(frame.receivedBytes);
    for (const auto &fragment : frame.fragments) {
        bytes->append(fragment.second);
    }
    return *bytes;
}

} // namespace rm27::video
