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

void SimulationVideoTimeline::Sample::setContent(quint32 a, quint32 b, const QByteArray &sha256)
{
    if (sha256.size() == qsizetype(digest.size())) {
        first = a;
        second = b;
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

void SimulationVideoTimeline::writeAndClear(qint64 inputs, qint64 pictures, const Log &log)
{
    // Five big-endian bytes per offset keep both sequences under the log
    // budget. An all-ones offset denotes no delivery, never a zero delay.
    constexpr qint64 missing = (qint64(1) << 40) - 1;
    bool valid = true;
    const auto write = [&](std::vector<Sample> &samples, qint64 total, bool input) {
        const int count = int(std::min<qint64>(total, Limit));
        qint64 previous = 0;
        for (int base = 0; base < count; base += Batch) {
            const int end = std::min(base + Batch, count);
            QByteArray offsets;
            offsets.reserve(5 * (end - base));
            QCryptographicHash hash(QCryptographicHash::Sha256);
            hash.addData(input ? "I" : "P");
            qint64 origin = -1;
            for (int i = base; i < end; ++i) {
                auto &sample = samples[i];
                const qint64 time = sample.timeNs;
                qint64 delta = missing;
                if (time >= 0) {
                    if (origin < 0)
                        origin = time;
                    delta = time - origin;
                    if (time < previous || delta >= missing || delta < 0) {
                        valid = false;
                        delta = missing;
                    }
                    previous = time;
                } else if (input || time != -1) {
                    valid = false;
                }
                if (!sample.second || (!input && !sample.first))
                    valid = false;
                char bytes[8];
                qToBigEndian(delta, bytes);
                offsets.append(bytes + 3, 5);
                // Bind order, metadata and the full timestamp to the content.
                // No native struct layout or host endianness enters the hash.
                char fields[20];
                qToBigEndian(quint32(i + 1), fields);
                qToBigEndian(sample.first, fields + 4);
                qToBigEndian(sample.second, fields + 8);
                qToBigEndian(time, fields + 12);
                hash.addData(QByteArrayView(fields, sizeof(fields)));
                hash.addData(QByteArrayView(sample.digest.data(), sample.digest.size()));
                sample = {};
            }
            const QJsonObject block{{"first", base + 1}, {"baseNs", qMax<qint64>(origin, 0)},
                {"offsets", QString::fromLatin1(offsets.toBase64())},
                {"sha256", QString::fromLatin1(hash.result().toHex())}};
            log(input ? QStringLiteral("video.timeline_inputs") : QStringLiteral("video.timeline_frames"),
                QJsonDocument(block));
        }
        return count;
    };
    const int ni = write(inputs_, inputs, true);
    const int nf = write(pictures_, pictures, false);
    const QJsonObject summary{{"limit", Limit}, {"batch", Batch}, {"inputs", ni}, {"pictures", nf},
        {"omittedInputs", inputs - ni}, {"omittedPictures", pictures - nf},
        {"complete", valid && ni == inputs && nf == pictures}};
    log(QStringLiteral("video.timeline_trace"), QJsonDocument(summary));
}

} // namespace rm27::client
