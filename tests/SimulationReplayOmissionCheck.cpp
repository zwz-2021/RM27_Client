#include "SimulationVideoDecode.h"
#include "transport/UdpVideoReceiver.h"
#include <QDir>
#include <QEvent>
#include <QJsonArray>
#include <QJsonDocument>
#include <QTest>

using rm27::client::SimulationVideoDecode;
using rm27::transport::UdpVideoReceiver;

namespace {
// Self-contained 32x32 intra picture from SimulationFrameDeliveryCheck. One
// submission can produce many outputs. Their indices must not be wire IDs.
const auto picture = QByteArray::fromHex(
    "0000000140010c01ffff0408000003009fa80000030000ffba0240"
    "000000014201010408000003009fa80000030000ffa04208596eae4cae6808000003000800000300c840"
    "000000014401c1718912"
    "0000012801af05b872ae7f80");
const auto loopback = QStringLiteral("127.0.0.1");

bool drainWithoutDispatch(UdpVideoReceiver &receiver, SimulationVideoDecode &decode, int count, int total)
{
    receiver.frameAssembled(17, picture.repeated(count), loopback, 1, std::chrono::steady_clock::now());
    QDeadlineTimer deadline(5000);
    while (!deadline.hasExpired()) {
        const auto state = decode.diagnosticSnapshot();
        if (state["error_present"].toBool())
            return false;
        if (state["phase"].toString() == QStringLiteral("idle")
            && state["decoded_frames_total"].toString() == QString::number(total))
            return true;
        // Hold the GUI slot while the normal decoder continues to produce pictures.
        QTest::qSleep(5);
    }
    return false;
}
} // namespace

class SimulationReplayOmissionCheck : public QObject {
    Q_OBJECT
private slots:
    void initTestCase()
    {
        const auto dir = qgetenv("RM27_TEST_FFMPEG_DIR");
        if (!dir.isEmpty())
            QVERIFY(qputenv("PATH", dir + QDir::listSeparator().toLatin1() + qgetenv("PATH")));
    }

    void gapBeyondSamples()
    {
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, SimulationVideoDecode::Trace::Replay);
        QVideoSink sink;
        decode.setVideoSink(&sink);
        using Clock = std::chrono::steady_clock;
        QList<Clock::time_point> deliveries;
        QList<QJsonObject> timings, queues;
        connect(&sink, &QVideoSink::videoFrameChanged, this, [&](const QVideoFrame &frame) {
            if (frame.isValid())
                deliveries.append(Clock::now());
        });
        connect(&decode, &SimulationVideoDecode::logRecord, this,
                [&](const QString &, const QString &event, const QString &detail) {
            if (event == QStringLiteral("video.display_timing"))
                timings.append(QJsonDocument::fromJson(detail.toUtf8()).object());
            if (event == QStringLiteral("video.decode_queue"))
                queues.append(QJsonDocument::fromJson(detail.toUtf8()).object());
        });
        const auto dispatch = [&] { QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall); };
        QVERIFY(receiver.start(loopback, 0, true));
        QVERIFY(drainWithoutDispatch(receiver, decode, 4097, 4097));
        dispatch();
        QCOMPARE(deliveries.size(), 1);
        QVERIFY(drainWithoutDispatch(receiver, decode, 3, 4100));
        dispatch();
        QCOMPARE(deliveries.size(), 2);
        // This submission freezes the receiving window. A still longer delay
        // before the last output reaches the sink must not move the maximum.
        QVERIFY(drainWithoutDispatch(receiver, decode, 2, 4102));
        const auto gap = deliveries[1] - deliveries[0];
        const auto wait = gap - (Clock::now() - deliveries[1]);
        if (wait > Clock::duration::zero())
            QTest::qSleep(int(std::chrono::duration_cast<std::chrono::milliseconds>(wait).count()) + 10);
        dispatch();
        QCOMPARE(deliveries.size(), 3);
        QVERIFY(deliveries[2] - deliveries[1] > gap);
        receiver.stop();
        QCOMPARE(queues.size(), 1);
        QCOMPARE(queues[0]["delivered"].toInt(), 3);
        QCOMPARE(timings.size(), 1);
        const auto timing = timings[0];
        QCOMPARE(timing["intervals"].toInt(), 1);
        QCOMPARE(timing["over100ms"].toInt(), 1);
        const auto longest = timing["longest"].toObject();
        QCOMPARE(longest["interval"].toInt(), 1);
        QCOMPARE(longest["fromOutput"].toInt(), 4097);
        QCOMPARE(longest["toOutput"].toInt(), 4100);
        const auto start = longest["fromNs"].toInteger(-1);
        const auto end = longest["toNs"].toInteger(-1);
        QVERIFY(start > 0 && end > start);
        QCOMPARE(end, timing["lastNs"].toInteger(-1));
        QCOMPARE(end - start, timing["elapsedNs"].toInteger(-1));
        QCOMPARE((end - start) / 1e6, timing["maxGapMs"].toDouble());

        QVERIFY(receiver.start(loopback, 0, true));
        QVERIFY(drainWithoutDispatch(receiver, decode, 1, 1));
        dispatch();
        QVERIFY(drainWithoutDispatch(receiver, decode, 1, 2));
        receiver.stop();
        QCOMPARE(timings.size(), 2);
        QCOMPARE(timings[1]["intervals"].toInt(-1), 0);
        QVERIFY(timings[1]["lastNs"].toInteger(-1) > 0);
        QVERIFY(timings[1]["longest"].isNull());
        QVERIFY(receiver.start(loopback, 0, true));
        receiver.stop();
        QCOMPARE(timings.size(), 3);
        QVERIFY(timings[2]["lastNs"].isNull());
        QVERIFY(timings[2]["longest"].isNull());
    }

    void pendingAndCurrent()
    {
        UdpVideoReceiver receiver;
        SimulationVideoDecode decode(receiver, SimulationVideoDecode::Trace::Replay);
        QList<QJsonObject> misses, queues;
        connect(&decode, &SimulationVideoDecode::logRecord, this,
                [&](const QString &, const QString &event, const QString &detail) {
            if (event == QStringLiteral("video.replay_undelivered"))
                misses.append(QJsonDocument::fromJson(detail.toUtf8()).object());
            if (event == QStringLiteral("video.decode_queue"))
                queues.append(QJsonDocument::fromJson(detail.toUtf8()).object());
        });
        QVERIFY(receiver.start(loopback, 0, true));
        QVERIFY(drainWithoutDispatch(receiver, decode, 4101, 4101));
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall); // current 4101, no sink
        QVERIFY(drainWithoutDispatch(receiver, decode, 3, 4104));
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall); // current 4104
        QVERIFY(drainWithoutDispatch(receiver, decode, 3, 4107));     // pending 4107
        QVERIFY(misses.isEmpty());
        receiver.stop();
        QCOMPARE(queues.size(), 1);
        QCOMPARE(queues[0]["accepted"].toInt(-1), 3);
        QCOMPARE(queues[0]["decoded"].toInt(-1), 4107);
        QCOMPARE(queues[0]["undelivered"].toInt(-1), 4107);
        QCOMPARE(misses.size(), 1);
        QJsonArray prefix, tail;
        for (int i = 1; i <= 32; ++i)
            prefix.append(QJsonObject{{"index", i}, {"reason", "pendingReplaced"}});
        for (int i = 4097; i <= 4107; ++i) {
            const auto *reason = i == 4101 ? "currentReplaced" : i == 4104 ? "currentStopped"
                                : i == 4107 ? "pendingStopped" : "pendingReplaced";
            tail.append(QJsonObject{{"index", i}, {"reason", QString::fromLatin1(reason)}});
        }
        const QJsonObject expected{{"limitPerRange", 32}, {"prefix", prefix}, {"omittedPrefix", 4064},
                                   {"tail", tail}, {"omittedTail", 0}};
        QCOMPARE(misses[0], expected);

        // A stale wakeup and two independently full ranges cannot hide the next reception.
        QVERIFY(receiver.start(loopback, 0, true));
        QCoreApplication::sendPostedEvents(&decode, QEvent::MetaCall);
        QVERIFY(drainWithoutDispatch(receiver, decode, 4132, 4132));
        receiver.stop();
        QCOMPARE(misses.size(), 2);
        QCOMPARE(misses[1]["prefix"].toArray(), prefix);
        QCOMPARE(misses[1]["omittedPrefix"].toInt(-1), 4064);
        tail = {};
        for (int i = 4097; i <= 4128; ++i)
            tail.append(QJsonObject{{"index", i}, {"reason", "pendingReplaced"}});
        QCOMPARE(misses[1]["tail"].toArray(), tail);
        QCOMPARE(misses[1]["omittedTail"].toInt(-1), 4);
        QCOMPARE(queues[1]["undelivered"].toInt(-1), 4132);

        QVERIFY(receiver.start(loopback, 0, true));
        receiver.stop();
        QCOMPARE(misses.size(), 3);
        const QJsonObject empty{{"limitPerRange", 32}, {"prefix", QJsonArray{}}, {"omittedPrefix", 0},
                                {"tail", QJsonArray{}}, {"omittedTail", 0}};
        QCOMPARE(misses[2], empty);
    }
};

QTEST_GUILESS_MAIN(SimulationReplayOmissionCheck)
#include "SimulationReplayOmissionCheck.moc"
