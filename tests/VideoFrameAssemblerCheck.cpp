#include "video/VideoFrameAssembler.h"
#include <QTest>
#include <algorithm>

using rm27::video::UdpVideoHeader;
using rm27::video::VideoFrameAssembler;

namespace {
const QString Local = QStringLiteral("127.0.0.1");
constexpr quint16 Port = 40234;

void comparePeaks(const VideoFrameAssembler &frames, int frameBytes, int frameFragments,
                  int pendingFrames, int bufferedBytes, int bufferedFragments)
{
    const auto &peaks = frames.stats().peaks;
    QCOMPARE(peaks.frameBytes, frameBytes);
    QCOMPARE(peaks.frameFragments, frameFragments);
    QCOMPARE(peaks.pendingFrames, pendingFrames);
    QCOMPARE(peaks.bufferedBytes, bufferedBytes);
    QCOMPARE(peaks.bufferedFragments, bufferedFragments);
}
}

class VideoFrameAssemblerCheck final : public QObject {
    Q_OBJECT
private slots:
    void reversedFragmentsAndWrap();
    void completedCopyLifetime();
    void endpointIsolation();
    void conflicts();
    void deadlinesAndReset();
    void independentPeaks();
    void frameAndMetadataLimits();
    void totalByteBudget();
};

void VideoFrameAssemblerCheck::reversedFragmentsAndWrap()
{
    VideoFrameAssembler frames;
    const QByteArray original = QByteArray::fromHex("0000000126010080ff201a");
    QByteArray tail = original.mid(8);
    QVERIFY(!frames.accept(Local, Port, {65535, 2, 11}, tail, 0));
    QVERIFY(!frames.accept(Local, Port, {65535, 2, 11}, tail, 1));
    tail.fill('x'); // 模拟下一个包覆盖接收缓存。
    QVERIFY(!frames.accept(Local, Port, {0, 1, 3}, "YZ", 2));
    QVERIFY(!frames.accept(Local, Port, {65535, 0, 11}, original.first(3), 3));
    const auto complete = frames.accept(Local, Port, {65535, 1, 11}, original.mid(3, 5), 4);
    QVERIFY(complete);
    QCOMPARE(*complete, original);
    const auto wrapped = frames.accept(Local, Port, {0, 0, 3}, "X", 5);
    QVERIFY(wrapped);
    QCOMPARE(*wrapped, QByteArray("XYZ"));
    QVERIFY(!frames.accept(Local, Port, {0, 0, 3}, "X", 6));
    QCOMPARE(frames.stats().completedFrames, 2ULL);
    QCOMPARE(frames.stats().duplicateFragments, 1ULL);
    QCOMPARE(frames.stats().ignoredLateFragments, 1ULL);
    QCOMPARE(frames.stats().droppedFrames(), 0ULL);
    QCOMPARE(frames.stats().bufferedBytes, 0);
    QCOMPARE(frames.stats().bufferedFragments, 0);
    QVERIFY(!frames.nextDeadlineMs());
    comparePeaks(frames, 11, 3, 2, 13, 4);
}

void VideoFrameAssemblerCheck::completedCopyLifetime()
{
    VideoFrameAssembler frames;
    auto first = frames.accept(Local, Port, {1, 0, 8}, "ABCDEFGH", 0);
    const auto second = frames.accept(Local, Port, {2, 0, 3}, "123", 0);
    // 两份缓存仍有读者，第三帧须单独分配。
    const auto third = frames.accept(Local, Port, {3, 0, 3}, "xyz", 0);
    QVERIFY(first && second && third);
    QVERIFY(!first->isDetached() && !second->isDetached() && third->isDetached());
    QCOMPARE(*first, QByteArray("ABCDEFGH"));
    const void *slot = first->constData();
    first.reset();
    QVERIFY(!frames.accept(Local, Port, {4, 1, 4}, "34", 0));
    const auto reused = frames.accept(Local, Port, {4, 0, 4}, "12", 0);
    QVERIFY(reused && !reused->isDetached());
    QCOMPARE(static_cast<const void *>(reused->constData()), slot);
    QCOMPARE(*reused, QByteArray("1234"));
    QCOMPARE(*second, QByteArray("123"));
    QCOMPARE(*third, QByteArray("xyz"));
    QCOMPARE(frames.stats().completedFrames, 4ULL);
    comparePeaks(frames, 8, 2, 1, 8, 2);
    frames.reset();
    QVERIFY(reused->isDetached() && second->isDetached());
    QCOMPARE(*reused, QByteArray("1234"));
    comparePeaks(frames, 0, 0, 0, 0, 0);

    constexpr int limitBytes = 256 * 1024;
    for (int payloadBytes : {limitBytes + 1, limitBytes}) {
        const QByteArray payload(payloadBytes, 'Q');
        std::optional<QByteArray> result;
        for (int offsetBytes = 0; offsetBytes < payloadBytes; offsetBytes += 1392) {
            QVERIFY(!result);
            const auto fragment = QByteArrayView(payload).sliced(offsetBytes, std::min(1392, payloadBytes - offsetBytes));
            result = frames.accept(Local, Port, {1, quint16(offsetBytes / 1392), quint32(payloadBytes)}, fragment, 0);
        }
        QVERIFY(result && *result == payload);
        QCOMPARE(result->isDetached(), payloadBytes > limitBytes);
        if (payloadBytes <= limitBytes) QVERIFY(result->capacity() <= limitBytes);
        frames.reset();
        QVERIFY(result->isDetached());
    }
}

void VideoFrameAssemblerCheck::endpointIsolation()
{
    VideoFrameAssembler frames;
    const QString secondIp = QStringLiteral("127.0.0.2");
    QVERIFY(!frames.accept(Local, Port, {7, 0, 2}, "A", 0));
    QVERIFY(!frames.accept(Local, Port + 1, {7, 1, 2}, "D", 0));
    QVERIFY(!frames.accept(secondIp, Port, {7, 1, 2}, "F", 0));
    QCOMPARE(frames.stats().pendingFrames, 3);
    const auto first = frames.accept(Local, Port, {7, 1, 2}, "B", 0);
    const auto second = frames.accept(Local, Port + 1, {7, 0, 2}, "C", 0);
    const auto third = frames.accept(secondIp, Port, {7, 0, 2}, "E", 0);
    QVERIFY(first && second && third);
    QCOMPARE(*first, QByteArray("AB"));
    QCOMPARE(*second, QByteArray("CD"));
    QCOMPARE(*third, QByteArray("EF"));
    comparePeaks(frames, 2, 2, 3, 4, 4);
}

void VideoFrameAssemblerCheck::conflicts()
{
    VideoFrameAssembler frames;
    QVERIFY(!frames.accept(Local, Port, {11, 0, 3}, "A", 0));
    QVERIFY(!frames.accept(Local, Port, {11, 1, 4}, "BC", 0)); // 声明总长冲突。
    QVERIFY(!frames.accept(Local, Port, {11, 1, 3}, "BC", 0)); // 丢弃后的迟到片。
    QVERIFY(!frames.accept(Local, Port, {12, 0, 3}, "A", 0));
    QVERIFY(!frames.accept(Local, Port, {12, 0, 3}, "X", 0)); // 同片异值。
    QVERIFY(!frames.accept(Local, Port, {13, 0, 3}, "AB", 0));
    QVERIFY(!frames.accept(Local, Port, {13, 1, 3}, "CD", 0)); // 总长超出声明。
    QVERIFY(!frames.accept(Local, Port, {14, 0, 2}, "A", 0));
    QVERIFY(!frames.accept(Local, Port, {14, 2, 2}, "Z", 0)); // 缺号必须至少占 1 字节。
    QVERIFY(!frames.accept(Local, Port, {15, 0, 1}, "AB", 0)); // 单片即超出声明。
    QCOMPARE(frames.stats().conflictFrames, 5ULL);
    comparePeaks(frames, 2, 1, 1, 2, 1);
    QCOMPARE(frames.stats().ignoredLateFragments, 1ULL);
    QCOMPARE(frames.stats().completedFrames, 0ULL);
    QCOMPARE(frames.stats().pendingFrames, 0);
    QCOMPARE(frames.stats().bufferedBytes, 0);
}

void VideoFrameAssemblerCheck::deadlinesAndReset()
{
    VideoFrameAssembler frames;
    constexpr int deadlineMs = VideoFrameAssembler::FrameTimeoutMs;
    QVERIFY(!frames.accept(Local, Port, {7, 1, 3}, "B", 0));
    QVERIFY(!frames.accept(Local, Port, {7, 1, 3}, "B", deadlineMs - 1));
    QVERIFY(!frames.accept(Local, Port, {8, 0, 2}, "X", deadlineMs - 1));
    QVERIFY(frames.nextDeadlineMs());
    QCOMPARE(*frames.nextDeadlineMs(), deadlineMs);
    QVERIFY(!frames.expire(deadlineMs - 1));
    QVERIFY(frames.expire(deadlineMs));
    QVERIFY(!frames.expire(deadlineMs));
    QCOMPARE(frames.stats().timeoutFrames, 1ULL);
    QCOMPARE(frames.stats().pendingFrames, 1);
    QCOMPARE(frames.stats().bufferedBytes, 1);
    QVERIFY(!frames.accept(Local, Port, {7, 0, 3}, "A", deadlineMs)); // 迟到片不能重启过期帧。
    QVERIFY(frames.nextDeadlineMs());
    QCOMPARE(*frames.nextDeadlineMs(), 2 * deadlineMs - 1);
    const auto reused = frames.accept(Local, Port, {7, 0, 1}, "X", 2 * deadlineMs);
    QVERIFY(reused && *reused == "X");
    QCOMPARE(frames.stats().timeoutFrames, 2ULL);
    comparePeaks(frames, 1, 1, 2, 2, 2);
    QVERIFY(!frames.accept(Local, Port, {9, 0, 2}, "Y", 2 * deadlineMs));
    frames.reset();
    QCOMPARE(frames.stats().bufferedFragments, 0);
    QCOMPARE(frames.stats().pendingFrames, 0);
    QCOMPARE(frames.stats().completedFrames, 0ULL);
    QCOMPARE(frames.stats().droppedFrames(), 0ULL);
    QCOMPARE(frames.stats().ignoredLateFragments, 0ULL);
    QVERIFY(!frames.nextDeadlineMs());
    comparePeaks(frames, 0, 0, 0, 0, 0);
    QVERIFY(frames.accept(Local, Port, {7, 0, 1}, "Z", 0));
}

void VideoFrameAssemblerCheck::independentPeaks()
{
    VideoFrameAssembler frames;
    QVERIFY(!frames.accept(Local, Port, {0, 3, 1}, "AB", 0)); // 单片即超出声明总长。
    QVERIFY(!frames.accept(Local, Port, {1, 0, 2097153}, "X", 0));
    comparePeaks(frames, 0, 0, 0, 0, 0);

    const QByteArray single(1392, 'A');
    const auto unit = frames.accept(Local, Port, {2, 1, 1392}, single, 0);
    QVERIFY(unit && *unit == single);
    QCOMPARE(frames.stats().pendingFrames, 0);
    comparePeaks(frames, 1392, 1, 1, 1392, 1);

    // 片数与净载荷峰值可以来自不同帧。
    QVERIFY(!frames.accept(Local, Port, {3, 1, 2097152}, "BC", 1));
    QVERIFY(!frames.accept(Local, Port, {3, 1, 2097152}, "BC", 2));
    QVERIFY(!frames.accept(Local, Port, {4, 0, 3}, "D", 3));
    QVERIFY(frames.accept(Local, Port, {4, 1, 3}, "EF", 4));
    QVERIFY(!frames.accept(Local, Port, {3, 1, 2097152}, single, 5)); // 同片异值。
    comparePeaks(frames, 1392, 2, 2, 1392, 3);

    frames.reset();
    for (quint16 i = 0; i < 4095; ++i)
        QVERIFY(!frames.accept(Local, Port, {5, i, 4096}, "Z", 0));
    const auto maxParts = frames.accept(Local, Port, {5, 4095, 4096}, "Z", 0);
    QVERIFY(maxParts && *maxParts == QByteArray(4096, 'Z'));
    comparePeaks(frames, 4096, 4096, 1, 4096, 4096);
}

void VideoFrameAssemblerCheck::frameAndMetadataLimits()
{
    VideoFrameAssembler frames;
    QVERIFY(!frames.accept(Local, Port, {1, 0, 0xffffffffU}, "X", 0));
    // 片号可不从零开始，跨度超过单帧预算时才拒绝。
    QVERIFY(!frames.accept(Local, Port, {2, 0, 20000}, "A", 0));
    QVERIFY(!frames.accept(Local, Port, {2, VideoFrameAssembler::MaxFragmentsPerFrame, 20000}, "X", 0));
    QCOMPARE(frames.stats().limitFrames, 2ULL);
    QCOMPARE(frames.stats().bufferedBytes, 0);
    for (quint16 i = 0; i < VideoFrameAssembler::MaxPendingFrames; ++i)
        QVERIFY(!frames.accept(Local, Port, {quint16(10 + i), 0, 2}, "X", 0));
    QVERIFY(!frames.accept(Local, Port, {30, 0, 2}, "Y", 0));
    QCOMPARE(frames.stats().pendingFrames, VideoFrameAssembler::MaxPendingFrames);
    QCOMPARE(frames.stats().limitFrames, 3ULL);
    comparePeaks(frames, 1, 1, 8, 8, 8);
    QVERIFY(frames.accept(Local, Port, {10, 1, 2}, "Z", 0));

    frames.reset();
    constexpr int partsPerFrame = VideoFrameAssembler::MaxBufferedFragments / 4;
    for (quint16 frame = 0; frame < 4; ++frame) {
        for (quint16 i = 0; i < partsPerFrame; ++i)
            QVERIFY(!frames.accept(Local, Port, {frame, i, partsPerFrame + 1}, "Y", 0));
    }
    QCOMPARE(frames.stats().bufferedFragments, VideoFrameAssembler::MaxBufferedFragments);
    QVERIFY(!frames.accept(Local, Port, {5, 0, 2}, "Z", 0));
    QCOMPARE(frames.stats().limitFrames, 1ULL);
    QVERIFY(frames.expire(VideoFrameAssembler::FrameTimeoutMs));
    QCOMPARE(frames.stats().bufferedFragments, 0);
    QCOMPARE(frames.stats().bufferedBytes, 0);
    QCOMPARE(frames.stats().timeoutFrames, 4ULL);
    comparePeaks(frames, 2048, 2048, 4, 8192, 8192);
}

void VideoFrameAssemblerCheck::totalByteBudget()
{
    VideoFrameAssembler frames;
    constexpr quint32 frameBytes = VideoFrameAssembler::MaxFrameBytes;
    const QByteArray chunk(1392, 'Q');
    quint16 nextIndex = 0;
    for (quint16 id : {100, 101}) {
        nextIndex = 0;
        quint32 remainingBytes = frameBytes - 1;
        while (remainingBytes > 0) {
            const auto payloadBytes = std::min(remainingBytes, quint32(chunk.size()));
            QVERIFY(!frames.accept(Local, Port, {id, nextIndex++, frameBytes}, QByteArrayView(chunk).first(payloadBytes), 0));
            remainingBytes -= payloadBytes;
        }
    }
    QVERIFY(!frames.accept(Local, Port, {102, 0, 3}, "AB", 0));
    QCOMPARE(frames.stats().bufferedBytes, VideoFrameAssembler::MaxBufferedBytes);
    QVERIFY(!frames.accept(Local, Port, {102, 1, 3}, "C", 0)); // 超出 1 字节，仅丢弃帧 102。
    QCOMPARE(frames.stats().limitFrames, 1ULL);
    QCOMPARE(frames.stats().bufferedBytes, VideoFrameAssembler::MaxBufferedBytes - 2);
    comparePeaks(frames, 2097151, 1507, 3, 4194304, 3015);
    const QByteArray expected = QByteArray(frameBytes - 1, 'Q') + 'Z';
    for (quint16 id : {100, 101}) {
        const auto complete = frames.accept(Local, Port, {id, nextIndex, frameBytes}, "Z", 0);
        QVERIFY(complete);
        QCOMPARE(*complete, expected);
    }
    QCOMPARE(frames.stats().pendingFrames, 0);
    QCOMPARE(frames.stats().bufferedBytes, 0);
    QCOMPARE(frames.stats().bufferedFragments, 0);
    comparePeaks(frames, 2097152, 1508, 3, 4194304, 3015);
}

QTEST_GUILESS_MAIN(VideoFrameAssemblerCheck)
#include "VideoFrameAssemblerCheck.moc"
