#include "SimulationVideoDecode.h"
#include "transport/UdpVideoReceiver.h"
#include <QDir>
#include <QEvent>
#include <QJsonArray>
#include <QJsonDocument>
#include <QScopeGuard>
#include <QTemporaryDir>
#include <QTest>
#include <functional>

using rm27::client::SimulationVideoDecode;
using rm27::transport::UdpVideoReceiver;

namespace {
using Clock = std::chrono::steady_clock;
using Trace = SimulationVideoDecode::Trace;

// Three independently decodable 32x32 YUV420p frames with Y=32,128,224 and U=V=128.
// Encoded from those uniform planes with libx265 lossless=1:keyint=1:info=0.
void sendThreePictures(UdpVideoReceiver &receiver)
{
    const auto headers = QByteArray::fromHex(
        "0000000140010c01ffff0408000003009fa80000030000ffba0240"
        "000000014201010408000003009fa80000030000ffa04208596eae4cae6808000003000800000300c840"
        "000000014401c1718912");
    quint16 id = 0;
    for (const auto picture : {
             "0000012801af05b8182eb0d219ffff9bff35fcb7e3bdef7bdef7bdff7fdff7fdff7fdff7fff0883317ad406baaa90660",
             "0000012801af05b872ae7f80",
             "0000012801af05a8182eb0d11a00ff9bff35fcb7e3bdef7bdef7bdff7fdff7fdff7fdff7fff0883317ad406baaa90660"}) {
        receiver.frameAssembled(++id, headers + QByteArray::fromHex(picture), QStringLiteral("127.0.0.1"), 1, Clock::now());
    }
}

class HoldFirstDelivery : public QObject {
public:
    std::function<void()> beforeDispatch;
    int wakeups = 0;

protected:
    bool eventFilter(QObject *, QEvent *event) override
    {
        if (event->type() == QEvent::MetaCall && ++wakeups == 1)
            beforeDispatch();
        return false;
    }
};
} // namespace

class SimulationFrameDeliveryCheck : public QObject {
    Q_OBJECT
private slots:
    void initTestCase()
    {
        const auto ffmpegDir = qgetenv("RM27_TEST_FFMPEG_DIR");
        if (!ffmpegDir.isEmpty())
            QVERIFY(qputenv("PATH", ffmpegDir + QDir::listSeparator().toLatin1() + qgetenv("PATH")));
    }

    void delayedDelivery_data()
    {
        QTest::addColumn<bool>("restart");
        QTest::newRow("only the latest of three frames reaches the sink") << false;
        QTest::newRow("stop and reopen before the pending delivery") << true;
    }

    void delayedDelivery()
    {
        QFETCH(bool, restart);
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, restart ? Trace::Prefix : Trace::Off);
        QList<QJsonValue> deliveries;
        connect(&decode, &SimulationVideoDecode::logRecord, this,
                [&](const QString &, const QString &event, const QString &detail) {
            if (event == QStringLiteral("video.decode_frame"))
                deliveries.append(QJsonDocument::fromJson(detail.toUtf8()).object().value("presentedNs"));
        });
        QVideoSink sink;
        decode.setVideoSink(&sink);
        int displayed = 0;
        connect(&sink, &QVideoSink::videoFrameChanged, this, [&](const QVideoFrame &frame) {
            if (frame.isValid())
                ++displayed;
        });
        QString status, rate, presentationRate;
        auto healthState = rm27::video::VideoReceiveState::Stopped;
        connect(&decode, &SimulationVideoDecode::receiveHealthChanged, this,
                [&](const rm27::video::VideoReceiveHealth &health) { healthState = health.state; });
        QStringList rateChanges;
        connect(&decode, &SimulationVideoDecode::statusChanged, this, [&](const QString &text) { status = text; });
        connect(&decode, &SimulationVideoDecode::decodeRateChanged, this, [&](const QString &text) {
            rate = text;
            if (rateChanges.isEmpty() || rateChanges.back() != text)
                rateChanges.append(text);
        });
        connect(&decode, &SimulationVideoDecode::presentationRateChanged, this,
                [&](const QString &text) { presentationRate = text; });
        const auto loopback = QStringLiteral("127.0.0.1");
        QVERIFY(receiver.start(loopback, 0, true));
        const auto zero = QStringLiteral("最近 1 秒解码输出：0 帧/秒");
        const auto one = QStringLiteral("最近 1 秒解码输出：1 帧/秒");
        const auto two = QStringLiteral("最近 1 秒解码输出：2 帧/秒");
        const auto stopped = QStringLiteral("最近 1 秒解码输出：—");
        const auto presentationZero = QStringLiteral("最近 1 秒控件交付：0 帧/秒");
        const auto presentationOne = QStringLiteral("最近 1 秒控件交付：1 帧/秒");
        const auto presentationStopped = QStringLiteral("最近 1 秒控件交付：—");
        QCOMPARE(rate, zero);
        QCOMPARE(presentationRate, presentationZero);
        const auto waitingSnapshot = decode.diagnosticSnapshot();
        QCOMPARE(waitingSnapshot["state"].toString(), QStringLiteral("waiting"));
        QCOMPARE(decode.receiveHealth().state, rm27::video::VideoReceiveState::Waiting);
        QCOMPARE(healthState, rm27::video::VideoReceiveState::Waiting);
        QCOMPARE(waitingSnapshot["decoded_frames_last_second"].toString(), QStringLiteral("0"));
        QVERIFY(waitingSnapshot["width"].isNull());

        bool firstOutput = false;
        bool drained = false;
        bool reopened = false;
        bool stoppedRateCleared = false;
        QString rateBeforeReopen;
        QString historyBeforeReopen;
        QString presentationBeforeRelease;
        QJsonObject snapshotBeforeRelease;
        int displayedBeforeRelease = -1;
        HoldFirstDelivery gate;
        gate.beforeDispatch = [&] {
            // Keep GUI delivery blocked while the decoder first outputs one picture,
            // then drains the final two after input has been quiet for one second.
            // The first picture has left the rate window when those two arrive.
            firstOutput = QTest::qWaitFor([&] {
                return status.contains(QStringLiteral("已解码 1 帧")) && rate == one;
            }, 2000);
            drained = QTest::qWaitFor([&] {
                return status.contains(QStringLiteral("等待输入 · 已解码 3 帧")) && rate == two;
            }, 5000);
            rateBeforeReopen = rate;
            historyBeforeReopen = rateChanges.join(';');
            displayedBeforeRelease = displayed;
            presentationBeforeRelease = presentationRate;
            snapshotBeforeRelease = decode.diagnosticSnapshot();
            if (restart) {
                receiver.stop();
                stoppedRateCleared = rate == stopped && presentationRate == presentationStopped;
                rateChanges.clear();
                reopened = receiver.start(loopback, 0, true);
            }
        };
        decode.installEventFilter(&gate);
        sendThreePictures(receiver);
        QTRY_VERIFY_WITH_TIMEOUT(gate.wakeups > 0, 7000);
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall);
        const auto evidence = status + QStringLiteral(" | rate history: ") + historyBeforeReopen;
        QVERIFY2(firstOutput, qPrintable(evidence));
        QVERIFY2(drained, qPrintable(evidence));
        QCOMPARE(rateBeforeReopen, two);
        QCOMPARE(displayedBeforeRelease, 0);
        QCOMPARE(presentationBeforeRelease, presentationZero);
        QCOMPARE(snapshotBeforeRelease["decoded_frames_total"].toString(), QStringLiteral("3"));
        QCOMPARE(snapshotBeforeRelease["decoded_frames_last_second"].toString(), QStringLiteral("2"));
        QCOMPARE(snapshotBeforeRelease["presented_frames_last_second"].toString(), QStringLiteral("0"));
        QVERIFY(!snapshotBeforeRelease["has_frame"].toBool());
        QCOMPARE(gate.wakeups, 1);
        if (restart) {
            // All three decoded while the GUI was blocked. Even the latest
            // pending frame was discarded on stop, before reaching the sink.
            QCOMPARE(deliveries.size(), 3);
            for (const auto &time : deliveries)
                QVERIFY(time.isNull());
            deliveries.clear();
            QVERIFY(reopened);
            QVERIFY(stoppedRateCleared);
            QCOMPARE(displayed, 0);
            QVERIFY(!sink.videoFrame().isValid());
            QCOMPARE(decode.displayStatus(), QStringLiteral("等待模拟画面"));
            QCOMPARE(rate, zero);
            QCOMPARE(presentationRate, presentationZero);
            // Dispatching the old GUI wakeup cannot count a new decoder output.
            QTest::qWait(1100);
            for (const auto &text : rateChanges)
                QCOMPARE(text, zero);
            QCOMPARE(presentationRate, presentationZero);
            sendThreePictures(receiver);
            QVERIFY2(QTest::qWaitFor([&] {
                return status.contains(QStringLiteral("已解码 1 帧")) && rate == one;
            }, 5000), qPrintable(status + QStringLiteral(" | rate history: ") + rateChanges.join(';')));
            QVERIFY2(QTest::qWaitFor([&] {
                return status.contains(QStringLiteral("等待输入 · 已解码 3 帧")) && rate == two;
            }, 5000), qPrintable(status + QStringLiteral(" | rate history: ") + rateChanges.join(';')));
        } else {
            QCOMPARE(displayed, 1);
            QCOMPARE(rate, two); // Both drained outputs count even though the sink receives only the final picture.
            QTRY_COMPARE_WITH_TIMEOUT(presentationRate, presentationOne, 500);
            auto frame = sink.videoFrame();
            QCOMPARE(frame.size(), QSize(32, 32));
            QVERIFY(frame.map(QVideoFrame::ReadOnly));
            QCOMPARE(QByteArrayView(frame.bits(0), frame.mappedBytes(0)), QByteArray(1024, char(224)));
            frame.unmap();
        }
        QTRY_COMPARE_WITH_TIMEOUT(rate, zero, 2500);
        QTRY_COMPARE_WITH_TIMEOUT(presentationRate, presentationZero, 2500);
        const auto silentSnapshot = decode.diagnosticSnapshot();
        QCOMPARE(silentSnapshot["state"].toString(), QStringLiteral("stale"));
        QCOMPARE(silentSnapshot["decoded_frames_last_second"].toString(), QStringLiteral("0"));
        QCOMPARE(silentSnapshot["presented_frames_last_second"].toString(), QStringLiteral("0"));
        QVERIFY(silentSnapshot["frame_stale"].toBool());
        QCOMPARE(decode.receiveHealth().state, rm27::video::VideoReceiveState::Stale);
        QCOMPARE(healthState, rm27::video::VideoReceiveState::Stale);
        receiver.stop();
        QCOMPARE(rate, stopped);
        QCOMPARE(presentationRate, presentationStopped);
        const auto stoppedSnapshot = decode.diagnosticSnapshot();
        QCOMPARE(stoppedSnapshot["state"].toString(), QStringLiteral("stopped"));
        QCOMPARE(stoppedSnapshot["decoded_frames_total"].toString(), QStringLiteral("0"));
        QVERIFY(stoppedSnapshot["decoded_frames_last_second"].isNull());
        QVERIFY(stoppedSnapshot["presented_frames_last_second"].isNull());
        QVERIFY(!stoppedSnapshot["has_frame"].toBool());
        QCOMPARE(decode.receiveHealth().state, rm27::video::VideoReceiveState::Stopped);
        QCOMPARE(healthState, rm27::video::VideoReceiveState::Stopped);
        receiver.stop();
        QCOMPARE(rate, stopped);
        QCOMPARE(presentationRate, presentationStopped);
        QCOMPARE(deliveries.size(), restart ? 3 : 0); // Untraced playback produces no samples.
    }

    void firstSinkAndRemount()
    {
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, Trace::Off);
        QString status, decodeRate, presentationRate;
        connect(&decode, &SimulationVideoDecode::statusChanged, this, [&](const QString &text) { status = text; });
        connect(&decode, &SimulationVideoDecode::decodeRateChanged, this, [&](const QString &text) { decodeRate = text; });
        connect(&decode, &SimulationVideoDecode::presentationRateChanged, this,
                [&](const QString &text) { presentationRate = text; });
        const auto zero = QStringLiteral("最近 1 秒控件交付：0 帧/秒");
        const auto one = QStringLiteral("最近 1 秒控件交付：1 帧/秒");
        const auto stopped = QStringLiteral("最近 1 秒控件交付：—");
        QVERIFY(receiver.start(QStringLiteral("127.0.0.1"), 0, true));
        QCOMPARE(presentationRate, zero);

        // All three pictures decode while no video control exists. They must
        // not count as presentation, even after their decode window expires.
        sendThreePictures(receiver);
        QTRY_VERIFY_WITH_TIMEOUT(status.contains(QStringLiteral("等待输入 · 已解码 3 帧")), 5000);
        QTRY_COMPARE_WITH_TIMEOUT(decodeRate, QStringLiteral("最近 1 秒解码输出：0 帧/秒"), 2500);
        QCOMPARE(presentationRate, zero);

        auto sink = std::make_unique<QVideoSink>();
        decode.setVideoSink(sink.get());
        QVERIFY(sink->videoFrame().isValid());
        QTRY_COMPARE_WITH_TIMEOUT(presentationRate, one, 500);
        QCOMPARE(decodeRate, QStringLiteral("最近 1 秒解码输出：0 帧/秒"));
        const auto picture = sink->videoFrame();
        decode.setVideoSink(nullptr);
        QVERIFY(!sink->videoFrame().isValid());
        decode.setVideoSink(sink.get());
        QCOMPARE(sink->videoFrame(), picture);
        decode.setVideoSink(sink.get()); // Repeated same-sink assignment is also a no-op.
        QTest::qWait(150);
        QCOMPARE(presentationRate, one);

        // The QPointer must clear when a page's sink is destroyed. A new page
        // can reuse the cached picture without adding a second new frame.
        sink.reset();
        QVERIFY(!decode.videoSink());
        QVideoSink replacement;
        decode.setVideoSink(&replacement);
        QCOMPARE(replacement.videoFrame(), picture);
        QTest::qWait(150);
        QCOMPARE(presentationRate, one);
        QTRY_COMPARE_WITH_TIMEOUT(presentationRate, zero, 2000);
        decode.setVideoSink(nullptr);
        decode.setVideoSink(&replacement);
        QTest::qWait(150);
        QCOMPARE(presentationRate, zero);

        receiver.stop();
        QCOMPARE(presentationRate, stopped);
        QVERIFY(!replacement.videoFrame().isValid());
        decode.setVideoSink(nullptr);
        decode.setVideoSink(&replacement);
        QCOMPARE(presentationRate, stopped);
        QVERIFY(!replacement.videoFrame().isValid());
        QVERIFY(receiver.start(QStringLiteral("127.0.0.1"), 0, true));
        QCOMPARE(presentationRate, zero);
        QVERIFY(!replacement.videoFrame().isValid());
        receiver.stop();
    }

    void rejectedInputs_data()
    {
        QTest::addColumn<bool>("trace");
        QTest::newRow("disabled") << false;
        QTest::newRow("enabled") << true;
    }

    void rejectedInputs()
    {
        QFETCH(bool, trace);
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, trace ? Trace::Prefix : Trace::Off);
        QList<QJsonObject> queues;
        QList<QJsonArray> inputs;
        connect(&decode, &SimulationVideoDecode::logRecord, this,
                [&](const QString &, const QString &event, const QString &detail) {
            if (event == QStringLiteral("video.decode_queue"))
                queues.append(QJsonDocument::fromJson(detail.toUtf8()).object());
            if (event == QStringLiteral("video.input_samples")) {
                const auto data = QJsonDocument::fromJson(detail.toUtf8());
                QVERIFY(data.isArray());
                inputs.append(data.array());
            }
        });

        const auto loopback = QStringLiteral("127.0.0.1");
        QVERIFY(receiver.start(loopback, 0, true));
        const QByteArray oversized(2 * 1024 * 1024 + 1, 'x');
        receiver.frameAssembled(65535, oversized, loopback, 2345, Clock::now());
        for (int i = 0; i < 100; ++i)
            receiver.frameAssembled(i, {}, loopback, 2345, Clock::now());
        QVERIFY(queues.isEmpty());
        QCOMPARE(decode.diagnosticSnapshot()["dropped_frames_total"].toString(), QStringLiteral("101"));
        receiver.stop();
        QCOMPARE(queues.size(), trace ? 1 : 0);
        QCOMPARE(inputs.size(), trace ? 1 : 0);
        if (trace)
            QVERIFY(inputs.first().isEmpty());
        if (trace) {
            const QJsonObject first{{"attempt", 1}, {"frameId", 65535}, {"bytes", oversized.size()},
                {"reason", "too_large"}, {"pendingFrames", 0}, {"pendingBytes", 0}};
            const QJsonObject expected{{"accepted", 0}, {"rejected", 101}, {"firstRejection", first},
                {"peakFrames", 0}, {"peakBytes", 0}, {"clearedOnError", 0}, {"clearedOnStop", 0},
                {"decoded", 0}, {"delivered", 0}, {"undelivered", 0}};
            QCOMPARE(queues.first(), expected);
        }

        // Missing FFmpeg clears an accepted input. Only the next attempt
        // is rejected, even though the old dropped total includes both.
        QTemporaryDir empty;
        QVERIFY(empty.isValid());
        const auto path = qgetenv("PATH");
        const auto restore = qScopeGuard([&] { qputenv("PATH", path); });
        QVERIFY(qputenv("PATH", empty.path().toLocal8Bit()));
        QVERIFY(receiver.start(loopback, 0, true));
        receiver.frameAssembled(65535, "abc", loopback, 2345, Clock::now());
        QTRY_VERIFY_WITH_TIMEOUT(decode.diagnosticSnapshot()["error_present"].toBool(), 5000);
        receiver.frameAssembled(0, "test", loopback, 2345, Clock::now());
        QCOMPARE(decode.diagnosticSnapshot()["dropped_frames_total"].toString(), QStringLiteral("2"));
        receiver.stop();
        QCOMPARE(queues.size(), trace ? 2 : 0);
        QCOMPARE(inputs.size(), trace ? 2 : 0);
        if (trace) {
            QCOMPARE(inputs.last().size(), 1);
            auto sample = inputs.last().first().toObject();
            QVERIFY(sample.take("assembledNs").toInteger(-1) >= 0);
            const QJsonObject abc{{"index", 1}, {"frameId", 65535}, {"bytes", 3},
                {"sha256", QStringLiteral("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")}};
            QCOMPARE(sample, abc);
            const QJsonObject first{{"attempt", 2}, {"frameId", 0}, {"bytes", 4},
                {"reason", "decoder_error"}, {"pendingFrames", 0}, {"pendingBytes", 0}};
            const QJsonObject expected{{"accepted", 1}, {"rejected", 1}, {"firstRejection", first},
                {"peakFrames", 1}, {"peakBytes", 3}, {"clearedOnError", 1}, {"clearedOnStop", 0},
                {"decoded", 0}, {"delivered", 0}, {"undelivered", 0}};
            QCOMPARE(queues.last(), expected);
        }
    }

    void inputEvidence()
    {
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, Trace::Prefix);
        QList<QJsonArray> samples;
        connect(&decode, &SimulationVideoDecode::logRecord, this,
                [&](const QString &, const QString &event, const QString &detail) {
            if (event == QStringLiteral("video.input_samples"))
                samples.append(QJsonDocument::fromJson(detail.toUtf8()).array());
        });

        const auto loopback = QStringLiteral("127.0.0.1");
        const auto before = Clock::now();
        QVERIFY(receiver.start(loopback, 0, true));
        const auto first = Clock::now();
        QTest::qWait(25); // The assembled timestamp must survive a delayed receiver callback.
        receiver.frameAssembled(65535, QByteArray::fromHex("00ff7e"), loopback, 3210, first);
        receiver.frameAssembled(1, "other", loopback, 9876, first + std::chrono::milliseconds(1));
        receiver.frameAssembled(2, {}, loopback, 3210, first + std::chrono::milliseconds(2));
        receiver.frameAssembled(0, "abc", loopback, 3210, first + std::chrono::milliseconds(3));
        const auto snapshot = decode.diagnosticSnapshot();
        QCOMPARE(snapshot["other_source_frames_total"].toString(), QStringLiteral("1"));
        QCOMPARE(snapshot["dropped_frames_total"].toString(), QStringLiteral("1"));
        QVERIFY(!QJsonDocument(snapshot).toJson().contains("assembledNs"));
        QVERIFY(samples.isEmpty());
        receiver.stop();
        QCOMPARE(samples.size(), 1);
        QCOMPARE(samples.first().size(), 2);
        const auto a = samples.first().at(0).toObject();
        const auto b = samples.first().at(1).toObject();
        const auto start = a["assembledNs"].toInteger(-1);
        QVERIFY(start >= 0 && start <= std::chrono::duration_cast<std::chrono::nanoseconds>(first - before).count());
        QCOMPARE(b["assembledNs"].toInteger(-1) - start, 3'000'000);
        QCOMPARE(a["index"].toInteger(-1), 1);
        QCOMPARE(a["frameId"].toInteger(-1), 65535);
        QCOMPARE(a["bytes"].toInteger(-1), 3);
        QCOMPARE(a["sha256"].toString(), QStringLiteral("3cd0a1300d20d8d433a93b8968ec5e291fed0dafba29b29a2a238104d350b36a"));
        QCOMPARE(b["index"].toInteger(-1), 2);
        QCOMPARE(b["frameId"].toInteger(-1), 0);

        const auto again = Clock::now();
        QVERIFY(receiver.start(loopback, 0, true));
        sendThreePictures(receiver);
        const auto until = Clock::now();
        receiver.stop();
        QCOMPARE(samples.size(), 2);
        QCOMPARE(samples.last().size(), 3);
        const auto reopened = samples.last().first().toObject();
        QCOMPARE(reopened["index"].toInteger(-1), 1);
        QCOMPARE(reopened["frameId"].toInteger(-1), 1);
        const auto ns = reopened["assembledNs"].toInteger(-1);
        QVERIFY(ns >= 0 && ns <= std::chrono::duration_cast<std::chrono::nanoseconds>(until - again).count());
    }

    void replayTrace()
    {
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, Trace::Replay);
        QVideoSink sink;
        QList<QJsonArray> inputs, pictures;
        QList<QJsonObject> summaries;
        connect(&decode, &SimulationVideoDecode::logRecord, this,
                [&](const QString &, const QString &event, const QString &detail) {
            if (event == QStringLiteral("video.replay_inputs"))
                inputs.append(QJsonDocument::fromJson(detail.toUtf8()).array());
            if (event == QStringLiteral("video.replay_frames"))
                pictures.append(QJsonDocument::fromJson(detail.toUtf8()).array());
            if (event == QStringLiteral("video.replay_trace"))
                summaries.append(QJsonDocument::fromJson(detail.toUtf8()).object());
        });

        const auto loopback = QStringLiteral("127.0.0.1");
        QVERIFY(receiver.start(loopback, 0, true));
        const auto keys = decode.diagnosticSnapshot().keys();
        for (const int triplets : {9, 9, 4}) {
            for (int i = 0; i < triplets; ++i)
                sendThreePictures(receiver);
            QTRY_COMPARE_WITH_TIMEOUT(decode.diagnosticSnapshot()["pending_frames"].toInteger(-1), 0, 5000);
        }
        QTRY_COMPARE_WITH_TIMEOUT(decode.diagnosticSnapshot()["decoded_frames_total"].toString(),
                                  QStringLiteral("66"), 5000);
        QTRY_COMPARE_WITH_TIMEOUT(decode.diagnosticSnapshot()["phase"].toString(), QStringLiteral("idle"), 5000);
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall);
        QCOMPARE(decode.diagnosticSnapshot().keys(), keys);
        QVERIFY(!QJsonDocument(decode.diagnosticSnapshot()).toJson().contains("sha256"));
        // No sink until all 66 frames drain. Only the latest one can be presented.
        decode.setVideoSink(&sink);
        QVERIFY(sink.videoFrame().isValid());
        QVERIFY(inputs.isEmpty() && pictures.isEmpty() && summaries.isEmpty());
        receiver.stop();
        QCOMPARE(summaries.size(), 1);
        const QJsonObject full{{"limit", 4096}, {"inputs", 66}, {"pictures", 66},
                               {"omittedInputs", 0}, {"omittedPictures", 0}};
        QCOMPARE(summaries[0], full);
        QCOMPARE(inputs.size(), 2);
        QCOMPARE(pictures.size(), 2);
        QCOMPARE(inputs[0].size(), 32);
        QCOMPARE(pictures[0].size(), 32);
        QCOMPARE(inputs[1].size(), 2);
        QCOMPARE(pictures[1].size(), 2);
        for (int i = 0; i < 34; ++i) {
            const auto input = inputs.at(i / 32).at(i % 32).toObject();
            const auto frame = pictures.at(i / 32).at(i % 32).toObject();
            QCOMPARE(input["index"].toInteger(-1), i + 33);
            QCOMPARE(frame["index"].toInteger(-1), i + 33);
            QCOMPARE(input["frameId"].toInteger(-1), (i + 32) % 3 + 1);
            QVERIFY(input["assembledNs"].toInteger(-1) >= 0);
            if (i < 33)
                QVERIFY(frame["presentedNs"].isNull());
            else
                QVERIFY(frame["presentedNs"].toInteger(-1) >= input["assembledNs"].toInteger());
        }

        QVERIFY(receiver.start(loopback, 0, true));
        receiver.frameAssembled(12, {}, loopback, 1, Clock::now());
        receiver.stop();
        QCOMPARE(summaries.size(), 2);
        const QJsonObject empty{{"limit", 4096}, {"inputs", 0}, {"pictures", 0},
                                {"omittedInputs", 0}, {"omittedPictures", 0}};
        QCOMPARE(summaries[1], empty);
        QCOMPARE(inputs.size(), 2);
        QCOMPARE(pictures.size(), 2);
    }

    void tracedDeliveries()
    {
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, Trace::Prefix);
        QVideoSink sink;
        QList<QJsonObject> timings, queues;
        QList<QJsonValue> deliveries;
        QList<Clock::time_point> assembled, callbacks;
        QList<int> luma;
        QList<QVideoFrame> retained;
        QList<int> retainedLuma;
        qint64 firstInputNs = -1;
        connect(&receiver, &UdpVideoReceiver::frameAssembled, this,
                [&](quint16, const QByteArray &, const QString &, quint16, Clock::time_point at) {
            assembled.append(at);
        });
        connect(&sink, &QVideoSink::videoFrameChanged, this, [&](QVideoFrame frame) {
            if (!frame.isValid())
                return;
            callbacks.append(Clock::now());
            QVERIFY(frame.map(QVideoFrame::ReadOnly));
            luma.append(frame.bits(0)[0]);
            frame.unmap();
            retained.append(frame);
            retainedLuma.append(luma.last());
        });
        // Express the independent sink observations on the input log's clock.
        const auto relativeNs = [&](Clock::time_point at) {
            return firstInputNs + std::chrono::duration_cast<std::chrono::nanoseconds>(at - assembled.first()).count();
        };
        // Hashes of the three original YUV planes in sendThreePictures.
        const QStringList pixels{
            QStringLiteral("af59235558fc2ea32b134c33df59ad56311392c80cbc0e2cdcaf8c1be376f808"),
            QStringLiteral("9b597b9297048e5384369c82edb61b3bb5d3b847d2286c45b8a55afe4f813c0a"),
            QStringLiteral("7eef24715e976f330facbe74a9e8f2f03fcc21df58ee52c333af8a328e492b45")};
        QStringList traced;
        connect(&decode, &SimulationVideoDecode::logRecord, this,
                [&](const QString &, const QString &event, const QString &detail) {
            if (event == QStringLiteral("video.decode_frame")) {
                const auto data = QJsonDocument::fromJson(detail.toUtf8()).object();
                QCOMPARE(data["index"].toInteger(), traced.size() + 1);
                traced.append(data["sha256"].toString());
                deliveries.append(data["presentedNs"]);
            } else if (event == QStringLiteral("video.input_samples")) {
                const auto samples = QJsonDocument::fromJson(detail.toUtf8()).array();
                QVERIFY(!samples.isEmpty());
                firstInputNs = samples.first().toObject()["assembledNs"].toInteger(-1);
            } else if (event == QStringLiteral("video.decode_queue")) {
                queues.append(QJsonDocument::fromJson(detail.toUtf8()).object());
            } else if (event == QStringLiteral("video.display_timing")) {
                timings.append(QJsonDocument::fromJson(detail.toUtf8()).object());
            }
        });
        const auto loopback = QStringLiteral("127.0.0.1");
        QVERIFY(receiver.start(loopback, 0, true));
        sendThreePictures(receiver);
        const auto drained = [&](int count) {
            const auto snapshot = decode.diagnosticSnapshot();
            return snapshot["phase"].toString() == QStringLiteral("idle")
                && snapshot["decoded_frames_total"].toString() == QString::number(count);
        };
        QTRY_VERIFY_WITH_TIMEOUT(drained(3), 5000);
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall);

        // Only the first attachment delivers a new picture. A remount cannot
        // add a sample or hide the gap since that first delivery.
        const auto beforeMount = Clock::now();
        decode.setVideoSink(&sink);
        const auto first = sink.videoFrame();
        QVERIFY(first.isValid());
        QTest::qWait(120);
        decode.setVideoSink(nullptr);
        decode.setVideoSink(&sink);
        QCOMPARE(sink.videoFrame(), first);
        const auto detach = connect(&sink, &QVideoSink::videoFrameChanged, this, [&](const QVideoFrame &frame) {
            if (frame.isValid())
                decode.setVideoSink(nullptr);
        });
        const auto beforeSecond = Clock::now();
        sendThreePictures(receiver);
        QTRY_VERIFY_WITH_TIMEOUT(!decode.videoSink(), 5000);
        disconnect(detach);

        // The second picture counted before its callback detached the sink.
        // Accept more input to snapshot that interval, then deliver a third
        // picture after input has ended. It still has a delivery time but
        // falls outside the receiving-only interval summary.
        sendThreePictures(receiver);
        QTRY_VERIFY_WITH_TIMEOUT(drained(9), 5000);
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall);
        const auto beforeLast = Clock::now();
        decode.setVideoSink(&sink);
        QVERIFY(sink.videoFrame().isValid());
        QVERIFY(sink.videoFrame() != first);
        receiver.stop();
        QCOMPARE(queues.size(), 1);
        const auto input = queues.first();
        QCOMPARE(input["accepted"].toInteger(-1), 9);
        QCOMPARE(input["rejected"].toInteger(-1), 0);
        QVERIFY(input["firstRejection"].isNull());
        QCOMPARE(input["decoded"].toInteger(-1), 9);
        QCOMPARE(input["delivered"].toInteger(-1), 3);
        QCOMPARE(input["undelivered"].toInteger(-1), 6);
        QCOMPARE(timings.size(), 1);
        QCOMPARE(traced, pixels + pixels + pixels);
        traced.clear();
        const auto timing = timings.first();
        QCOMPARE(timing["intervals"].toInteger(), 1);
        QCOMPARE(timing["over100ms"].toInteger(), 1);
        const auto elapsed = timing["elapsedNs"].toInteger();
        QVERIFY(elapsed > 100'000'000);
        QCOMPARE(timing["maxGapMs"].toDouble(), elapsed / 1e6);

        QCOMPARE(assembled.size(), 9);
        QVERIFY(firstInputNs >= 0);
        QCOMPARE(callbacks.size(), 4);
        QCOMPARE(luma.size(), 4);
        QCOMPARE(luma[0], 224);
        QCOMPARE(luma[1], 224); // Same picture on remount.
        QCOMPARE(luma[3], 224);
        // The detach callback saw one of the middle three pictures. Identify
        // it from the sink's actual pixels even if GUI wakeups coalesced.
        const int middle = QList<int>{32, 128, 224}.indexOf(luma[2]);
        QVERIFY(middle >= 0);
        const int second = 3 + middle;
        QCOMPARE(deliveries.size(), 9);
        for (int i = 0; i < deliveries.size(); ++i) {
            if (i != 2 && i != second && i != 8)
                QVERIFY(deliveries[i].isNull());
        }
        const auto firstNs = deliveries[2].toInteger(-1);
        const auto secondNs = deliveries[second].toInteger(-1);
        const auto lastNs = deliveries[8].toInteger(-1);
        QVERIFY(relativeNs(beforeMount) <= firstNs && firstNs <= relativeNs(callbacks[0]));
        QVERIFY(relativeNs(beforeSecond) <= secondNs && secondNs <= relativeNs(callbacks[2]));
        QVERIFY(relativeNs(beforeLast) <= lastNs && lastNs <= relativeNs(callbacks[3]));
        QCOMPARE(secondNs - firstNs, elapsed);

        // New input after reopening must not capture a previous session's gap.
        deliveries.clear();
        assembled.clear();
        callbacks.clear();
        firstInputNs = -1;
        decode.setVideoSink(nullptr);
        QVERIFY(receiver.start(loopback, 0, true));
        sendThreePictures(receiver);
        QTRY_VERIFY_WITH_TIMEOUT(drained(3), 5000);
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall);
        const auto beforeReopenMount = Clock::now();
        decode.setVideoSink(&sink);
        QVERIFY(sink.videoFrame().isValid());
        sendThreePictures(receiver);
        receiver.stop();
        QCOMPARE(callbacks.size(), 1);
        QCOMPARE(assembled.size(), 6);
        QVERIFY(firstInputNs >= 0);
        QCOMPARE(deliveries.size(), traced.size());
        QVERIFY(deliveries.size() >= 3);
        const auto reopenedNs = deliveries[2].toInteger(-1);
        QVERIFY(relativeNs(beforeReopenMount) <= reopenedNs && reopenedNs <= relativeNs(callbacks.first()));
        for (int i = 0; i < deliveries.size(); ++i) {
            if (i != 2)
                QVERIFY(deliveries[i].isNull());
        }
        QCOMPARE(queues.size(), 2);
        const auto reopened = queues.last();
        QCOMPARE(reopened["accepted"].toInteger(-1), 6);
        QCOMPARE(reopened["decoded"].toInteger(-1), traced.size());
        QCOMPARE(reopened["delivered"].toInteger(-1), 1);
        QCOMPARE(reopened["undelivered"].toInteger(-1), traced.size() - 1);
        QCOMPARE(timings.size(), 2);
        QVERIFY(traced.size() >= 3 && traced.size() <= 6);
        QCOMPARE(traced, (pixels + pixels).mid(0, traced.size()));
        QCOMPARE(timings.last()["intervals"].toInteger(-1), 0);
        QCOMPARE(timings.last()["elapsedNs"].toInteger(-1), 0);
        QCOMPARE(timings.last()["over100ms"].toInteger(-1), 0);
        QCOMPARE(timings.last()["maxGapMs"].toDouble(-1), 0.0);

        // Copies held by the sink must outlive the pixel pipe, the hash work,
        // later pictures, a detach/remount and the next reception.
        QCOMPARE(retained.size(), 5);
        for (int i = 0; i < retained.size(); ++i) {
            auto &frame = retained[i];
            QVERIFY(!frame.map(QVideoFrame::ReadWrite));
            QVERIFY(!frame.map(QVideoFrame::WriteOnly));
            QVERIFY(frame.map(QVideoFrame::ReadOnly));
            QCOMPARE(frame.planeCount(), 3);
            QCOMPARE(QByteArrayView(frame.bits(0), frame.mappedBytes(0)), QByteArray(1024, char(retainedLuma.at(i))));
            for (int plane : {1, 2})
                QCOMPARE(QByteArrayView(frame.bits(plane), frame.mappedBytes(plane)), QByteArray(256, char(128)));
            frame.unmap();
        }
    }

    void synchronousSinkChanges()
    {
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, Trace::Prefix);
        QList<int> deliveredIndices;
        connect(&decode, &SimulationVideoDecode::logRecord, this,
                [&](const QString &, const QString &event, const QString &detail) {
            if (event == QStringLiteral("video.decode_frame")) {
                const auto data = QJsonDocument::fromJson(detail.toUtf8()).object();
                if (data["presentedNs"].toInteger(-1) >= 0)
                    deliveredIndices.append(data["index"].toInt());
            }
        });
        QString status, presentationRate;
        connect(&decode, &SimulationVideoDecode::statusChanged, this, [&](const QString &text) { status = text; });
        connect(&decode, &SimulationVideoDecode::presentationRateChanged, this,
                [&](const QString &text) { presentationRate = text; });
        const auto zero = QStringLiteral("最近 1 秒控件交付：0 帧/秒");
        const auto one = QStringLiteral("最近 1 秒控件交付：1 帧/秒");
        const auto stopped = QStringLiteral("最近 1 秒控件交付：—");
        const auto loopback = QStringLiteral("127.0.0.1");
        QVERIFY(receiver.start(loopback, 0, true));
        sendThreePictures(receiver);
        QTRY_VERIFY_WITH_TIMEOUT(status.contains(QStringLiteral("等待输入 · 已解码 3 帧")), 5000);
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall);

        QVideoSink sink;
        int delivered = 0;
        const auto detach = connect(&sink, &QVideoSink::videoFrameChanged, this, [&](const QVideoFrame &frame) {
            if (frame.isValid()) {
                ++delivered;
                decode.setVideoSink(nullptr);
            }
        });
        decode.setVideoSink(&sink);
        QCOMPARE(delivered, 1);
        QVERIFY(!decode.videoSink());
        QVERIFY(!sink.videoFrame().isValid());
        // A sink that unmounts while handling a valid frame still received it.
        QTRY_COMPARE_WITH_TIMEOUT(presentationRate, one, 500);
        disconnect(detach);
        decode.setVideoSink(&sink);
        QVERIFY(sink.videoFrame().isValid());
        QTest::qWait(150);
        QCOMPARE(presentationRate, one);
        QTRY_COMPARE_WITH_TIMEOUT(presentationRate, zero, 2000);

        bool reopened = false;
        bool stoppedCleared = false;
        bool changedSession = false;
        const auto restart = connect(&sink, &QVideoSink::videoFrameChanged, this, [&](const QVideoFrame &frame) {
            if (!frame.isValid() || changedSession)
                return;
            changedSession = true;
            receiver.stop();
            stoppedCleared = presentationRate == stopped;
            reopened = receiver.start(loopback, 0, true);
        });
        // Stop/reopen synchronously inside the first NEW frame delivery. Its
        // pre-notification count belongs to the old session and must be cleared.
        sendThreePictures(receiver);
        QTRY_VERIFY_WITH_TIMEOUT(changedSession, 5000);
        QVERIFY(reopened);
        QVERIFY(stoppedCleared);
        QCOMPARE(deliveredIndices.size(), 2);
        QCOMPARE(deliveredIndices.first(), 3);
        QVERIFY(deliveredIndices.last() >= 4 && deliveredIndices.last() <= 6);
        QVERIFY(!sink.videoFrame().isValid());
        QCOMPARE(presentationRate, zero);
        disconnect(restart);
        QTest::qWait(1100);
        QCOMPARE(presentationRate, zero);
        QVERIFY(!sink.videoFrame().isValid());
        receiver.stop();
        QCOMPARE(presentationRate, stopped);
        QCOMPARE(deliveredIndices.size(), 2);
    }
};

QTEST_GUILESS_MAIN(SimulationFrameDeliveryCheck)
#include "SimulationFrameDeliveryCheck.moc"
