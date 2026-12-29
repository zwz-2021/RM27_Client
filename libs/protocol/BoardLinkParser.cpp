#include "BoardLinkParser.h"

#include "domain/CustomControl.h"

#include <limits>

namespace rm27::protocol {
namespace {

// board_link_send：头、数据长度、序号、原始数据、尾。长度不含这四个单字节字段。
constexpr int dataOffset = 3;
constexpr int frameOverhead = dataOffset + 1;
constexpr int maxFrameBytes = std::numeric_limits<quint8>::max() + frameOverhead;

quint8 byteAt(QByteArrayView bytes, qsizetype at)
{
    return static_cast<quint8>(bytes[at]);
}

quint8 nextSequence(quint8 sequence)
{
    return static_cast<quint8>(sequence + 1);
}

// 缺少 board_link.h 时只在边界、长度和递增序号同时吻合后锁定。数据区可含任意头尾字节。
std::optional<BoardLinkMarkers> detectAt(QByteArrayView bytes)
{
    BoardLinkMarkers markers{};
    quint8 expected = 0;
    for (int i = 0; i < BoardLinkParser::identificationFrames; ++i) {
        if (bytes.size() <= frameOverhead) {
            return {};
        }
        const int length = byteAt(bytes, 1);
        const int frameBytes = length + frameOverhead;
        if (!length || bytes.size() < frameBytes) {
            return {};
        }
        const quint8 header = byteAt(bytes, 0);
        const quint8 sequence = byteAt(bytes, 2);
        const quint8 tail = byteAt(bytes, frameBytes - 1);
        if (i == 0) {
            markers = {header, tail};
        } else if (header != markers.header || tail != markers.tail || sequence != expected) {
            return {};
        }
        expected = nextSequence(sequence);
        bytes = bytes.sliced(frameBytes);
    }
    return markers;
}

} // namespace

BoardLinkParser::BoardLinkParser(std::optional<BoardLinkMarkers> markers)
    : markers_(markers)
{
}

void BoardLinkParser::discardPartial()
{
    buffer_.clear();
}

void BoardLinkParser::resetSequence()
{
    previousSequence_.reset();
}

bool BoardLinkParser::identifyMarkers()
{
    constexpr int minBytes = identificationFrames * (frameOverhead + 1);
    const QByteArrayView bytes(buffer_);
    for (qsizetype pos = 0; pos + minBytes <= bytes.size(); ++pos) {
        if (const auto candidate = detectAt(bytes.sliced(pos))) {
            markers_ = candidate;
            buffer_.remove(0, pos);
            return true;
        }
    }
    // 只有不足一组的尾部可能与下一段拼出候选，噪声和永久错波特率也有内存上限。
    constexpr int keepBytes = identificationFrames * maxFrameBytes - 1;
    if (buffer_.size() > keepBytes) {
        buffer_.remove(0, buffer_.size() - keepBytes);
    }
    return false;
}

void BoardLinkParser::accept(QByteArrayView frame, BoardLinkBatch &batch)
{
    const int length = byteAt(frame, 1);
    if (length > domain::customControlMaxDataBytes) {
        ++batch.oversized;
        batch.lastOversizedBytes = length;
        batch.data.clear();
        return;
    }
    const quint8 sequence = byteAt(frame, 2);
    if (previousSequence_) {
        if (sequence == *previousSequence_) {
            ++batch.duplicates;
            return;
        }
        if (sequence != nextSequence(*previousSequence_)) {
            ++batch.sequenceJumps;
        }
    }
    previousSequence_ = sequence;
    ++batch.accepted;
    batch.sequence = sequence;
    // 只交付数据段。官方 0x0311 的帧头、命令码和校验由图传链路生成。
    batch.data = QByteArray(frame.data() + dataOffset, length);
}

BoardLinkBatch BoardLinkParser::feed(QByteArrayView bytes)
{
    BoardLinkBatch batch;
    buffer_.append(bytes);
    if (!markers_ && !identifyMarkers()) {
        return batch;
    }

    const QByteArrayView pending(buffer_);
    qsizetype pos = 0;
    while (pos < pending.size()) {
        if (byteAt(pending, pos) != markers_->header) {
            ++pos;
            continue;
        }
        const auto remaining = pending.sliced(pos);
        if (remaining.size() < 2) {
            break;
        }
        const int length = byteAt(remaining, 1);
        const int frameBytes = length + frameOverhead;
        if (length && remaining.size() < frameBytes) {
            break;
        }
        if (!length || byteAt(remaining, frameBytes - 1) != markers_->tail) {
            ++batch.malformed;
            batch.data.clear();
            // 与板端状态机一致，坏尾可能是下一帧的头。不能把坏帧数据中的相似片段当作指令。
            pos += length ? frameBytes - 1 : 1;
            continue;
        }
        // 超长也按完整边界消费，不能截断或把载荷中的字节当作新控制指令。
        accept(remaining.first(frameBytes), batch);
        pos += frameBytes;
    }
    buffer_.remove(0, pos);
    return batch;
}

} // namespace rm27::protocol
