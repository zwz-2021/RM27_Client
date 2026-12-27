#include "SimulationVideoTimeline.h"

#include <QJsonObject>
#include <QTest>

using rm27::client::SimulationVideoTimeline;

class SimulationVideoTimelineCheck : public QObject {
    Q_OBJECT
private slots:
    void independentBytes()
    {
        SimulationVideoTimeline trace;
        QVERIFY(!trace.input(0) && !trace.picture(-1));
        trace.input(1)->setContent(65535, 3, QByteArray(32, 'a'));
        trace.input(1)->timeNs = 1;
        trace.input(2)->setContent(0, 4, QByteArray(32, 'b'));
        trace.input(2)->timeNs = 10005000000;
        trace.picture(1)->setContent(32, 32, QByteArray(32, 'c'));
        trace.picture(2)->timeNs = 10006000000; // hash worker finishes after delivery
        trace.picture(2)->setContent(32, 32, QByteArray(32, 'd'));
        QList<QJsonObject> rows;
        const auto append = [&](const QString &, const QJsonDocument &record) { rows << record.object(); };
        trace.writeAndClear(2, 2, append);
        QCOMPARE(rows.size(), 3);
        // Independently packed with Python struct.pack("!IIIq32s", ...).
        const QJsonObject input{{"first", 1}, {"baseNs", 1}, {"offsets", "AAAAAAACVFgvPw=="},
            {"sha256", "15706d62de07492041662ad5d5152f93612ac4948db75f3358a916ee75956914"}};
        const QJsonObject picture{{"first", 1}, {"baseNs", qint64(10006000000)}, {"offsets", "//////8AAAAAAA=="},
            {"sha256", "58940fa64fe1ef0a228840f2fac06f76ed876f67360c5c7f9a10db9241b918e3"}};
        QCOMPARE(rows[0], input);
        QCOMPARE(rows[1], picture);
        QVERIFY(rows[2]["complete"].toBool());
        QCOMPARE(trace.picture(2)->timeNs, -1);
        QCOMPARE(trace.input(1)->second, 0);
        rows.clear();
        trace.writeAndClear(0, 0, append);
        QCOMPARE(rows.size(), 1);
        QVERIFY(rows.first()["complete"].toBool());
        QCOMPARE(rows.first()["pictures"].toInt(-1), 0);

        // No wrapping or invented time for excessive spans, reversed time or missing data.
        for (const qint64 time : {qint64(1) << 40, qint64(0), qint64(-1)}) {
            trace.input(1)->setContent(0, 1, QByteArray(32, 'a'));
            trace.input(2)->setContent(1, 1, QByteArray(32, 'b'));
            trace.input(1)->timeNs = 1;
            trace.input(2)->timeNs = time;
            trace.writeAndClear(2, 0, append);
            QVERIFY(!rows.last()["complete"].toBool(true));
        }
        trace.picture(1)->setContent(32, 32, QByteArray(31, 'a'));
        trace.writeAndClear(0, 1, append);
        QVERIFY(!rows.last()["complete"].toBool(true));
    }

    void fullAndExcess()
    {
        SimulationVideoTimeline trace;
        constexpr int limit = 131072;
        const QByteArray digest(32, 'x');
        QVERIFY(!trace.input(limit + 1) && !trace.picture(limit + 1));
        for (int excess : {0, 3}) {
            for (int i = 1; i <= limit; ++i) {
                auto *input = trace.input(i);
                auto *picture = trace.picture(i);
                QVERIFY(input && picture);
                input->timeNs = qint64(i) * 16666667;
                input->setContent(quint16(i - 1), 2100, digest);
                picture->setContent(1920, 1080, digest);
                if (i > 1024 && i % 3)
                    picture->timeNs = input->timeNs + 75000000;
            }
            int blocks = 0;
            qsizetype bytes = 0;
            QJsonObject summary;
            trace.writeAndClear(limit + excess, limit + 2 * excess,
                                [&](const QString &event, const QJsonDocument &data) {
                const auto detail = QString::fromUtf8(data.toJson(QJsonDocument::Compact));
                const QJsonObject line{{"event", event}, {"level", "info"}, {"timestamp", "2026-12-27T00:00:00.000Z"},
                                       {"detail", detail}};
                const auto length = QJsonDocument(line).toJson(QJsonDocument::Compact).size() + 2;
                QVERIFY(length <= 8192);
                bytes += length;
                const auto record = data.object();
                if (event == QStringLiteral("video.timeline_trace")) {
                    summary = record;
                    return;
                }
                QCOMPARE(event, blocks < 128 ? QStringLiteral("video.timeline_inputs")
                                             : QStringLiteral("video.timeline_frames"));
                QCOMPARE(record["first"].toInt(), (blocks % 128) * 1024 + 1);
                const auto offsets = QByteArray::fromBase64(record["offsets"].toString().toLatin1());
                QCOMPARE(offsets.size(), 5120);
                if (blocks == 128) {
                    QCOMPARE(record["baseNs"].toInteger(-1), 0);
                    QCOMPARE(offsets, QByteArray(5120, char(0xff)));
                }
                ++blocks;
            });
            QCOMPARE(blocks, 256);
            QVERIFY(bytes <= 1900 * 1024); // leave room for prefix and other client events
            QCOMPARE(summary["inputs"].toInt(), limit);
            QCOMPARE(summary["pictures"].toInt(), limit);
            QCOMPARE(summary["omittedInputs"].toInt(-1), excess);
            QCOMPARE(summary["omittedPictures"].toInt(-1), 2 * excess);
            QCOMPARE(summary["complete"].toBool(), !excess);
            QCOMPARE(trace.picture(limit)->timeNs, -1);
            QCOMPARE(trace.input(limit)->timeNs, -1);
            qInfo() << bytes << "bytes of timeline records";
        }
    }
};

QTEST_GUILESS_MAIN(SimulationVideoTimelineCheck)
#include "SimulationVideoTimelineCheck.moc"
