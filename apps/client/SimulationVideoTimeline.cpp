#include "SimulationVideoTimeline.h"

#include <QCryptographicHash>
#include <QJsonObject>
#include <QtEndian>
#include <algorithm>

namespace rm27::client {

SimulationVideoTimeline::SimulationVideoTimeline() : inputs_(Limit), pictures_(Limit)
{
    static_assert(2 * sizeof(Sample) * Limit <= 12 * 1024 * 1024);
}

void SimulationVideoTimeline::Sample::setContent(quint32 firstValue, quint32 secondValue, const QByteArray &sha256)
{
    if (sha256.size() == qsizetype(digest.size())) {
        first = firstValue;
        second = secondValue;
        std::copy_n(sha256.constData(), digest.size(), digest.begin());
    }
}

SimulationVideoTimeline::Sample *SimulationVideoTimeline::input(qint64 index)
{
    return index > 0 && index <= Limit ? &inputs_[index - 1] : nullptr;
}

SimulationVideoTimeline::Sample *SimulationVideoTimeline::picture(qint64 index)
{
    return index > 0 && index <= Limit ? &pictures_[index - 1] : nullptr;
}

namespace {

// 5 字节大端偏移量可控制日志大小。全 1 表示未交付，不能当成零延迟。
constexpr int OffsetBytes = 5;
constexpr qint64 MissingOffset = (qint64(1) << (8 * OffsetBytes)) - 1;

qint64 timeOffsetNs(qint64 timeNs, qint64 &originNs, qint64 &previousNs, bool input, bool &valid)
{
    if (timeNs < 0) {
        if (input || timeNs != -1) {
            valid = false;
        }
        return MissingOffset;
    }
    if (originNs < 0) {
        originNs = timeNs;
    }
    const qint64 deltaNs = timeNs - originNs;
    const bool ordered = timeNs >= previousNs && deltaNs >= 0 && deltaNs < MissingOffset;
    previousNs = timeNs;
    if (!ordered) {
        valid = false;
    }
    return ordered ? deltaNs : MissingOffset;
}

void appendDigest(QCryptographicHash &hash, quint32 index, const SimulationVideoTimeline::Sample &sample)
{
    // 序号、两个元数据字段和完整时刻按大端写入，避免依赖本机结构体布局。
    char fields[20];
    qToBigEndian(index, fields);
    qToBigEndian(sample.first, fields + 4);
    qToBigEndian(sample.second, fields + 8);
    qToBigEndian(sample.timeNs, fields + 12);
    hash.addData(QByteArrayView(fields, sizeof(fields)));
    hash.addData(QByteArrayView(sample.digest.data(), sample.digest.size()));
}

int writeBatches(std::vector<SimulationVideoTimeline::Sample> &samples, qint64 total, bool input,
                 const SimulationVideoTimeline::Log &log, bool &valid)
{
    constexpr int Batch = SimulationVideoTimeline::Batch;
    const int count = int(std::min<qint64>(total, SimulationVideoTimeline::Limit));
    qint64 previousNs = 0;
    for (int base = 0; base < count; base += Batch) {
        const int end = std::min(base + Batch, count);
        QByteArray offsets;
        offsets.reserve(OffsetBytes * (end - base));
        QCryptographicHash hash(QCryptographicHash::Sha256);
        hash.addData(input ? "I" : "P");
        qint64 originNs = -1;
        for (int i = base; i < end; ++i) {
            auto &sample = samples[i];
            const auto offsetNs = timeOffsetNs(sample.timeNs, originNs, previousNs, input, valid);
            if (!sample.second || (!input && !sample.first)) {
                valid = false;
            }
            char bytes[sizeof(offsetNs)];
            qToBigEndian(offsetNs, bytes);
            offsets.append(bytes + sizeof(bytes) - OffsetBytes, OffsetBytes);
            appendDigest(hash, quint32(i + 1), sample);
            sample = {};
        }
        const QJsonObject block{{"first", base + 1}, {"baseNs", qMax<qint64>(originNs, 0)},
            {"offsets", QString::fromLatin1(offsets.toBase64())},
            {"sha256", QString::fromLatin1(hash.result().toHex())}};
        log(input ? QStringLiteral("video.timeline_inputs") : QStringLiteral("video.timeline_frames"),
            QJsonDocument(block));
    }
    return count;
}

} // namespace

void SimulationVideoTimeline::writeAndClear(qint64 inputs, qint64 pictures, const Log &log)
{
    bool valid = true;
    const int inputCount = writeBatches(inputs_, inputs, true, log, valid);
    const int pictureCount = writeBatches(pictures_, pictures, false, log, valid);
    const QJsonObject summary{{"limit", Limit}, {"batch", Batch}, {"inputs", inputCount}, {"pictures", pictureCount},
        {"omittedInputs", inputs - inputCount}, {"omittedPictures", pictures - pictureCount},
        {"complete", valid && inputCount == inputs && pictureCount == pictures}};
    log(QStringLiteral("video.timeline_trace"), QJsonDocument(summary));
}

} // namespace rm27::client
