// Offline Windows probe. Use the same worker, QProcess input and bounded local
// pixel pipe as the client. Neither a socket receiver nor a display is involved.
#include "video/HevcStreamDecoder.h"

#include <QCoreApplication>
#include <QCryptographicHash>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QScopeGuard>
#include <QtEndian>
#include <QtCore/qt_windows.h>
#include <bcrypt.h>
#include <array>
#include <chrono>
#include <cstdio>
#include <stdexcept>
#include <vector>

using namespace rm27::video;
using namespace std::chrono_literals;
using Clock = std::chrono::steady_clock;

namespace {
constexpr int PlanBytes = 48;
constexpr int MaxFrames = 131072;
constexpr qint64 Second = 1000000000;

// Input and decoded picture columns are independent sequences. A worker
// never writes an input field. The owner reads output only after join.
struct Row {
    qint64 begin = 0, end = 0, queuedBytes = 0;
    int queuedFrames = 0;
    qint64 output = 0;
    std::array<unsigned char, 32> pixels{};
};

int fail(const char *reason, int ordinal = 0)
{
    std::fprintf(stderr, "%s (ordinal %d)\n", reason, ordinal);
    return 1;
}

bool writeRows(const std::vector<Row> &rows)
{
    QFile out("timing.csv");
    if (!out.open(QIODevice::WriteOnly | QIODevice::NewOnly))
        return false;
    QByteArray data("ordinal,begin_ns,end_ns,queued_frames,queued_bytes,output_ns,sha256\n");
    int index = 0;
    for (const auto &r : rows) {
        data += QByteArray::number(++index) + ',' + QByteArray::number(r.begin) + ','
              + QByteArray::number(r.end) + ',' + QByteArray::number(r.queuedFrames) + ','
              + QByteArray::number(r.queuedBytes) + ',' + QByteArray::number(r.output) + ','
              + QByteArray(reinterpret_cast<const char *>(r.pixels.data()), r.pixels.size()).toHex() + '\n';
        if (data.size() >= 65536) {
            if (out.write(data) != data.size())
                return false;
            data.clear();
        }
    }
    return out.write(data) == data.size() && out.flush();
}

bool hashPixels(BCRYPT_ALG_HANDLE algorithm, const QByteArray &input, Row &r)
{
    BCRYPT_HASH_HANDLE hash = nullptr;
    if (BCryptCreateHash(algorithm, &hash, nullptr, 0, nullptr, 0, 0) != 0)
        return false;
    const auto guard = qScopeGuard([&] { BCryptDestroyHash(hash); });
    auto *data = reinterpret_cast<PUCHAR>(const_cast<char *>(input.constData()));
    return BCryptHashData(hash, data, ULONG(input.size()), 0) == 0
        && BCryptFinishHash(hash, r.pixels.data(), ULONG(r.pixels.size()), 0) == 0;
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    if (app.arguments().size() != 2)
        return fail("Expected one HEVC file");
    QFile planFile("input-plan.bin"), source(app.arguments().at(1));
    if (!planFile.open(QIODevice::ReadOnly) || !source.open(QIODevice::ReadOnly))
        return fail("Missing plan or HEVC input");
    const auto plan = planFile.read(MaxFrames * PlanBytes + 1);
    if (plan.isEmpty() || plan.size() % PlanBytes || plan.size() != planFile.size())
        return fail("Invalid plan length");
    const int count = int(plan.size() / PlanBytes);
    qint64 total = 0;
    quint64 previous = 0;
    for (int i = 0; i < count; ++i) {
        const auto *p = plan.constData() + i * PlanBytes;
        const auto delay = qFromBigEndian<quint64>(p + 4);
        const auto size = qFromBigEndian<quint32>(p + 12);
        total += size;
        if (qFromBigEndian<quint32>(p) != quint32(i + 1) || !size || size > HevcStreamDecoder::MaxAccessUnitBytes
            || total > 2LL * 1024 * 1024 * 1024 || (!i && delay) || delay < previous
            || delay - previous >= Second || delay >= 1805 * Second)
            return fail("Invalid plan record", i + 1);
        previous = delay;
    }
    if (source.size() != total)
        return fail("Different input length");

    BCRYPT_ALG_HANDLE algorithm = nullptr;
    if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) != 0)
        return fail("Cannot open pixel hash provider");
    const auto guard = qScopeGuard([&] { BCryptCloseAlgorithmProvider(algorithm, 0); });
    const HANDLE timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                                TIMER_MODIFY_STATE | SYNCHRONIZE);
    if (!timer)
        return fail("Cannot create high resolution replay timer");
    const auto closeTimer = qScopeGuard([&] { CloseHandle(timer); });

    // Allocate and initialize all evidence before the first scheduled submit.
    std::vector<Row> rows(static_cast<size_t>(count));
    const auto epoch = Clock::now();
    const auto now = [&] {
        return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - epoch).count();
    };
    int outputs = 0;
    HevcStreamDecoder decoder;
    if (!decoder.start([&](DecodedVideoFrame picture) {
            const auto at = now();
            if (outputs >= count || picture.index != outputs + 1 || picture.width != 1920
                || picture.height != 1080 || picture.pixels.size() != 1920 * 1080 * 3 / 2)
                throw std::runtime_error("Unexpected decoded picture");
            auto &row = rows[outputs++];
            row.output = at;
            if (!hashPixels(algorithm, picture.pixels, row))
                throw std::runtime_error("Cannot hash decoded pixels");
        }))
        return fail("Decoder failed to start");

    std::puts("ready");
    std::fflush(stdout);
    if (std::getchar() != 'G')
        return fail("Missing start signal");

    Clock::time_point first;
    for (int i = 0; i < count; ++i) {
        const auto *p = plan.constData() + i * PlanBytes;
        const auto size = qFromBigEndian<quint32>(p + 12);
        const auto frame = source.read(size);
        if (frame.size() != size || QCryptographicHash::hash(frame, QCryptographicHash::Sha256)
                != QByteArrayView(p + 16, 32))
            return fail("Different compressed input", i + 1);
        if (i) {
            const auto due = first + std::chrono::nanoseconds(qFromBigEndian<quint64>(p + 4));
            // An early wake must never advance the recorded input schedule.
            for (;;) {
                const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(due - Clock::now()).count();
                if (ns <= 0)
                    break;
                LARGE_INTEGER relative;
                relative.QuadPart = -((ns + 99) / 100);
                if (!SetWaitableTimer(timer, &relative, 0, nullptr, nullptr, FALSE)
                    || WaitForSingleObject(timer, 2000) != WAIT_OBJECT_0)
                    return fail("Input scheduling error", i + 1);
            }
        }
        const auto state = decoder.status();
        if (!state.error.isEmpty() || !state.diagnostic.isEmpty())
            return fail("Decode error during playback", i + 1);
        auto &row = rows[i];
        HevcSubmission observation;
        row.begin = now();
        if (!decoder.submit(frame, &observation))
            return fail("Rejected input", i + 1);
        const auto end = Clock::now();
        row.end = std::chrono::duration_cast<std::chrono::nanoseconds>(end - epoch).count();
        row.queuedFrames = observation.pendingFrames;
        row.queuedBytes = observation.pendingBytes;
        if (!i) {
            first = end;
            std::puts("started");
            std::fflush(stdout);
        }
    }
    if (!source.atEnd() || source.error() != QFileDevice::NoError)
        return fail("Unexpected input tail");
    const auto deadline = Clock::now() + 15s;
    for (;;) {
        const auto state = decoder.status();
        if (!state.error.isEmpty() || !state.diagnostic.isEmpty())
            return fail("Error during drain");
        if (state.phase == HevcStreamPhase::Idle && !state.pendingFrames && state.decodedFrames == quint64(count))
            break;
        if (Clock::now() >= deadline)
            return fail("Drain timed out");
        QThread::msleep(2);
    }
    const auto stopped = decoder.stop();
    const auto finished = now();
    if (outputs != count || stopped.decodedFrames != quint64(count) || stopped.droppedFrames
        || stopped.pendingFrames || stopped.pendingBytes || stopped.clearedOnError || stopped.clearedOnStop
        || !stopped.error.isEmpty() || !stopped.diagnostic.isEmpty())
        return fail("Incomplete decode", outputs);
    if (!writeRows(rows))
        return fail("Cannot save timing");
    const QJsonObject summary{{"inputs", count}, {"outputs", outputs}, {"finishedNs", qint64(finished)},
                              {"pid", app.applicationPid()}};
    std::puts(QJsonDocument(summary).toJson(QJsonDocument::Compact).constData());
    return 0;
}
