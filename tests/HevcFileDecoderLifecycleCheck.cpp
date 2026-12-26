#include "video/HevcFileDecoder.h"
#include <QDir>
#include <QFile>
#include <QSemaphore>
#include <QTemporaryDir>
#include <QTest>
#include <atomic>
#include <memory>
#include <utility>

using rm27::video::DecodedVideoFrame;
using rm27::video::HevcFileDecoder;

class HevcFileDecoderLifecycleCheck final : public QObject {
    Q_OBJECT
private slots:
    void initTestCase();
    void retainedFramesAndReuse();
    void ownerStopsWhileDelivering();
    void destructorJoinsActiveCallback();

private:
    QTemporaryDir directory_;
    QString clip_;
};

void HevcFileDecoderLifecycleCheck::initTestCase()
{
    const auto ffmpegDir = qgetenv("RM27_TEST_FFMPEG_DIR");
    if (!ffmpegDir.isEmpty())
        QVERIFY(qputenv("PATH", ffmpegDir + QDir::listSeparator().toLatin1() + qgetenv("PATH")));

    // Eight synthetic white 32x32 frames, encoded with libx265 (no B frames or SEI).
    // Keep the lifecycle test independent of an encoder and of previously generated clips.
    const auto bytes = QByteArray::fromHex(
        "0000000140010c01ffff01600000030090000003000003001e928090"
        "0000000142010101600000030090000003000003001ea042085964ab932bc05a020000030002000003007810"
        "000000014401c173d0890000012801af0a60f1e5f4aeeed5b0"
        "000000010201d0097e10c614c0fbac000000010201d011ffd443061440fbac"
        "000000010201d0189ffdc4301851fbac000000010201d0209ffdc4301853fbac"
        "000000010201d0289ffdc4301851fbac000000010201d0309ffdc4301853fbac"
        "000000010201d0389ffdc4301851fbac");
    QVERIFY(directory_.isValid());
    clip_ = directory_.filePath("eight.hevc");
    QFile file(clip_);
    QVERIFY(file.open(QIODevice::WriteOnly));
    QCOMPARE(file.write(bytes), bytes.size());
}

void HevcFileDecoderLifecycleCheck::retainedFramesAndReuse()
{
    HevcFileDecoder decoder;
    QList<QByteArray> held;
    QList<bool> shared;
    QList<quintptr> storage;
    const auto collect = [&](DecodedVideoFrame frame) {
        shared.append(!frame.pixels.isDetached());
        storage.append(reinterpret_cast<quintptr>(frame.pixels.constData()));
        held.append(std::move(frame.pixels));
        // Keep the first four alive into frame 5. Then release exactly one.
        if (frame.index == 5)
            held[1].clear();
    };
    QVERIFY(decoder.start(clip_, collect));
    const auto complete = decoder.waitForFinished();
    QVERIFY2(complete.error.isEmpty(), qPrintable(complete.error));
    QVERIFY(complete.diagnostic.isEmpty());
    QCOMPARE(complete.frames, 8);
    QCOMPARE(held.size(), 8);
    // A retained slot shares its bytes with the reader. With no free slot,
    // return a normal owned picture without waiting or growing the cache.
    QCOMPARE(shared, (QList<bool>{true, true, true, true, false, true, false, false}));
    QCOMPARE(storage.at(5), storage.at(1));
    const QByteArray white = QByteArray(1024, char(235)) + QByteArray(512, char(128));
    for (int i = 0; i < held.size(); ++i) {
        if (i == 1)
            continue;
        QVERIFY(held[i].isDetached()); // No cache references survive decoder shutdown.
        QCOMPARE(held.at(i), white);
        for (int j = i + 1; j < held.size(); ++j) {
            if (j != 1)
                QVERIFY(storage.at(i) != storage.at(j));
        }
    }

    // A fresh segment with an immediate consumer needs only one block.
    storage.clear();
    bool ownedByReader = true;
    QVERIFY(decoder.start(clip_, [&](DecodedVideoFrame frame) {
        ownedByReader = ownedByReader && !frame.pixels.isDetached();
        storage.append(reinterpret_cast<quintptr>(frame.pixels.constData()));
    }));
    const auto replay = decoder.waitForFinished();
    QVERIFY2(replay.error.isEmpty(), qPrintable(replay.error));
    QCOMPARE(replay.frames, 8);
    QCOMPARE(storage.size(), 8);
    QVERIFY(ownedByReader);
    for (const auto address : std::as_const(storage))
        QCOMPARE(address, storage.first());
    QCOMPARE(held.first(), white);
}

void HevcFileDecoderLifecycleCheck::ownerStopsWhileDelivering()
{
    QSemaphore firstFrame, resume;
    std::atomic_int callbacks{0}, rejectedCallbacks{0};
    HevcFileDecoder decoder;
    QVERIFY(decoder.start(clip_, [&](DecodedVideoFrame frame) {
        ++callbacks;
        if (frame.index == 1) {
            firstFrame.release();
            resume.acquire();
        }
    }));
    // Release the callback even on a failed assertion so teardown can always join it.
    const bool startedDelivery = firstFrame.tryAcquire(1, 5000);
    const bool replaced = decoder.start(clip_, [&](DecodedVideoFrame) { ++rejectedCallbacks; });
    decoder.requestStop();
    decoder.requestStop();
    resume.release();
    const auto stopped = decoder.waitForFinished();
    QVERIFY(startedDelivery);
    QVERIFY(!replaced);
    QVERIFY(stopped.stopped);
    QVERIFY2(stopped.error.isEmpty(), qPrintable(stopped.error));
    QCOMPARE(stopped.frames, 1);

    int reopenedCallbacks = 0;
    QVERIFY(decoder.start(clip_, [&](DecodedVideoFrame) { ++reopenedCallbacks; }));
    const auto reopened = decoder.waitForFinished();
    QVERIFY2(reopened.error.isEmpty(), qPrintable(reopened.error));
    QVERIFY2(reopened.diagnostic.isEmpty(), qPrintable(reopened.diagnostic));
    QVERIFY(!reopened.stopped);
    QCOMPARE(reopened.frames, 8);
    QCOMPARE(reopenedCallbacks, 8);
    QCOMPARE(callbacks.load(), 1);
    QCOMPARE(rejectedCallbacks.load(), 0);
}

void HevcFileDecoderLifecycleCheck::destructorJoinsActiveCallback()
{
    struct Delivery {
        QSemaphore firstFrame, resume, workerFinished;
        QByteArray retainedPixels;
    };
    // Keep the observations valid even if a broken implementation lets a callback escape.
    const auto delivery = std::make_shared<Delivery>();
    auto decoder = std::make_unique<HevcFileDecoder>();
    QVERIFY(decoder->start(clip_, [delivery](DecodedVideoFrame frame) {
        if (frame.index == 1) {
            QObject::connect(QThread::currentThread(), &QThread::finished,
                             [delivery] { delivery->workerFinished.release(); });
            delivery->retainedPixels = std::move(frame.pixels);
            delivery->firstFrame.release();
            delivery->resume.acquire();
        }
    }));
    const bool startedDelivery = delivery->firstFrame.tryAcquire(1, 5000);
    delivery->resume.release();
    decoder.reset();
    QVERIFY(startedDelivery);
    // No callback can run after the destructor returns, independently of scheduling.
    QVERIFY(delivery->workerFinished.tryAcquire());
    // White in this limited-range 8-bit YUV420p fixture (32x32 Y, then two 16x16 planes).
    QCOMPARE(delivery->retainedPixels, QByteArray(1024, char(235)) + QByteArray(512, char(128)));
}

QTEST_GUILESS_MAIN(HevcFileDecoderLifecycleCheck)
#include "HevcFileDecoderLifecycleCheck.moc"
