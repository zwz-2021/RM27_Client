#include "transport/UdpVideoReceiver.h"

#include <QSignalSpy>
#include <QTest>
#include <QUdpSocket>

using rm27::transport::UdpVideoReceiver;
using rm27::video::UdpVideoState;

class UdpVideoCheck final : public QObject {
    Q_OBJECT
private slots:
    void oneSecondWindow();
    void wireSamples();
    void exclusiveBindAndRestart();
    void burst();
    void simulationKeyframeBurst();
    void assembleSimulationBytes();
    void assemblySessionBoundary();
};

void UdpVideoCheck::oneSecondWindow()
{
    rm27::transport::OneSecondCountWindow window;
    QCOMPARE(window.countAt(0), 0ULL);
    window.record(10);
    window.record(10);
    window.record(500);
    QCOMPARE(window.countAt(1009), 3ULL);
    QCOMPARE(window.countAt(1010), 1ULL);
    QCOMPARE(window.record(1499), 2ULL);
    QCOMPARE(window.countAt(1500), 1ULL);
    QCOMPARE(window.countAt(2499), 0ULL);
    QCOMPARE(window.record(10000), 1ULL);
    // 每毫秒 1 包，跨两个时间窗不主动读取。
    for (qint64 ms = 10001; ms <= 12000; ++ms)
        window.record(ms);
    QCOMPARE(window.countAt(12000), 1000ULL);
    QCOMPARE(window.countAt(12500), 500ULL);
}

void UdpVideoCheck::wireSamples()
{
    UdpVideoReceiver receiver;
    const auto &status = receiver.status();
    QVERIFY(receiver.start(QStringLiteral("127.0.0.1"), 0));
    QVERIFY(status.state == UdpVideoState::Bound && status.bindPort != 0 && status.error.isEmpty() && !status.lastHeader);
    QSignalSpy changes(&receiver, &UdpVideoReceiver::statusChanged);
    QUdpSocket sender;
    const auto send = [&](const QByteArray &packet) {
        QCOMPARE(sender.writeDatagram(packet, QHostAddress::LocalHost, status.bindPort), packet.size());
    };

    for (int packetBytes = 0; packetBytes < 8; ++packetBytes)
        send(QByteArray(packetBytes, 'x'));
    send(QByteArray::fromHex("ffff000000000001"));      // 只有包头
    send(QByteArray::fromHex("0001000100000001aabb"));  // 声明 1 字节，实收 2 字节
    send(QByteArray(1401, 'x'));
    send(QByteArray(16384, 'x'));                      // 超长包在读取时被截断
    QTRY_COMPARE(status.droppedPackets(), 12ULL);
    QCOMPARE(status.shortPackets, 8ULL);
    QCOMPARE(status.oversizedPackets, 2ULL);
    QCOMPARE(status.emptyPayloadPackets, 1ULL);
    QCOMPARE(status.inconsistentFramePackets, 1ULL);
    QVERIFY(!status.lastHeader && !status.validPackets && !status.lastValidPacketAt.isValid());
    QCOMPARE(status.validPacketsLastSecond, 0ULL);

    // 固定大端样本独立于模拟器。只报告声明长度，不能照此申请内存。
    send(QByteArray::fromHex("ffff0102f1020304") + QByteArray(1392, 'a'));
    QTRY_COMPARE(status.validPackets, 1ULL);
    QCOMPARE(status.validPacketsLastSecond, 1ULL);
    QVERIFY(status.lastHeader);
    QCOMPARE(status.lastHeader->frameId, 65535);
    QCOMPARE(status.lastHeader->fragmentIndex, 0x0102);
    QCOMPARE(status.lastHeader->frameBytes, 0xf1020304U);
    QCOMPARE(status.lastSourceAddress, QStringLiteral("127.0.0.1"));
    QCOMPARE(status.lastSourcePort, sender.localPort());
    QCOMPARE(status.lastPacketBytes, 1400);
    const auto firstPacketAt = status.lastValidPacketAt;
    QVERIFY(firstPacketAt.isValid());
    QTRY_VERIFY(firstPacketAt.elapsed() >= 1);
    send(QByteArray(3, 'x'));
    QTRY_COMPARE(status.shortPackets, 9ULL);
    QCOMPARE(status.validPacketsLastSecond, 1ULL);
    QVERIFY(status.lastValidPacketAt == firstPacketAt);
    send(QByteArray::fromHex("0000000000000001ab"));
    QTRY_COMPARE(status.validPackets, 2ULL);
    QCOMPARE(status.validPacketsLastSecond, 2ULL);
    QVERIFY(firstPacketAt.msecsTo(status.lastValidPacketAt) > 0);
    QCOMPARE(status.lastHeader->frameId, 0);
    QCOMPARE(status.lastHeader->fragmentIndex, 0);
    QCOMPARE(status.lastHeader->frameBytes, 1U);
    QCOMPARE(status.lastPacketBytes, 9);
    QTRY_VERIFY(!changes.isEmpty());
    // 事件循环暂停跨过一秒后，快照应重新采样，不能沿用上次通知。
    QTest::qSleep(1050);
    const auto snapshot = receiver.diagnosticStatus();
    QCOMPARE(snapshot.validPackets, 2ULL);
    QCOMPARE(snapshot.validPacketsLastSecond, 0ULL);
    QVERIFY(snapshot.lastValidPacketAt.elapsed() >= 1000);
}

void UdpVideoCheck::exclusiveBindAndRestart()
{
    const QString address = QStringLiteral("127.0.0.1");
    QUdpSocket holder;
    UdpVideoReceiver receiver;
    const auto &status = receiver.status();
    QVERIFY(!receiver.start(QStringLiteral("invalid"), 3334));
    QVERIFY(status.state == UdpVideoState::BindFailed && !status.error.isEmpty());
    QVERIFY(holder.bind(QHostAddress::LocalHost, 0, QAbstractSocket::DontShareAddress));
    const quint16 port = holder.localPort();
    QVERIFY(!receiver.start(address, port));
    QVERIFY(status.state == UdpVideoState::BindFailed && !status.error.isEmpty());
    QCOMPARE(status.bindPort, port);
    holder.close();
    QVERIFY(receiver.start(address, port));
    QVERIFY(status.state == UdpVideoState::Bound && status.error.isEmpty());
    QUdpSocket sender;
    const QByteArray one = QByteArray::fromHex("3456000100000001ab");
    QCOMPARE(sender.writeDatagram(one, QHostAddress::LocalHost, port), one.size());
    QTRY_COMPARE(status.validPackets, 1ULL);
    QVERIFY(receiver.start(address, port));
    QCOMPARE(status.validPackets, 1ULL);
    QCOMPARE(status.validPacketsLastSecond, 1ULL);
    QCOMPARE(sender.writeDatagram(one, QHostAddress::LocalHost, port), one.size());
    receiver.stop(); // 旧套接字仍有未读包
    receiver.stop();
    QVERIFY(status.state == UdpVideoState::Stopped && !status.lastHeader && status.lastSourceAddress.isEmpty() && !status.validPackets);
    QVERIFY(!status.lastValidPacketAt.isValid());
    QCOMPARE(status.validPacketsLastSecond, 0ULL);
    QVERIFY(holder.bind(QHostAddress::LocalHost, port, QAbstractSocket::DontShareAddress));
    holder.close();
    QVERIFY(receiver.start(address, port));
    QVERIFY(!status.lastValidPacketAt.isValid());
    QCOMPARE(status.validPacketsLastSecond, 0ULL);
    QCOMPARE(sender.writeDatagram(one, QHostAddress::LocalHost, port), one.size());
    QTRY_COMPARE(status.validPackets, 1ULL);
    QCOMPARE(status.validPacketsLastSecond, 1ULL);
    QCOMPARE(status.droppedPackets(), 0ULL);
    QCOMPARE(status.lastHeader->frameId, 0x3456);
}

void UdpVideoCheck::burst()
{
    UdpVideoReceiver receiver;
    QVERIFY(receiver.start(QStringLiteral("127.0.0.1"), 0));
    QSignalSpy changes(&receiver, &UdpVideoReceiver::statusChanged);
    QUdpSocket sender;
    const QByteArray one = QByteArray::fromHex("0001000100000001ab");
    for (int i = 0; i < 96; ++i)
        QCOMPARE(sender.writeDatagram(one, QHostAddress::LocalHost, receiver.status().bindPort), one.size());
    QTRY_COMPARE(receiver.status().validPackets, 96ULL);
    QCOMPARE(receiver.status().validPacketsLastSecond, 96ULL);
    QTRY_VERIFY(!changes.isEmpty());
    QVERIFY(changes.count() < 96);
    QTRY_COMPARE(receiver.status().validPacketsLastSecond, 0ULL);
    QCOMPARE(receiver.status().validPackets, 96ULL);
    const auto idleChanges = changes.count();
    QTest::qWait(250);
    QCOMPARE(changes.count(), idleChanges);
    QCOMPARE(sender.writeDatagram(one, QHostAddress::LocalHost, receiver.status().bindPort), one.size());
    QTRY_COMPARE(receiver.status().validPackets, 97ULL);
    QCOMPARE(receiver.status().validPacketsLastSecond, 1ULL);
}

void UdpVideoCheck::simulationKeyframeBurst()
{
    UdpVideoReceiver receiver;
    const QString address = QStringLiteral("127.0.0.1");
    const auto &status = receiver.status();
    QSignalSpy frames(&receiver, &UdpVideoReceiver::frameAssembled);
    QUdpSocket sender;
    quint16 port = 0;
    for (int session = 0; session < 2; ++session) {
        QVERIFY(receiver.start(address, port, true));
        port = status.bindPort;
        QCOMPARE(status.completedFramesLastSecond, 0ULL);
        QVERIFY(status.simulationReceiveBufferBytes.value_or(0) > 0);

        // 录屏的 202257 字节关键帧分为 145 个满片和 417 字节尾片。发完前不处理事件。
        QByteArray expected;
        for (int index = 0; index < 146; ++index) {
            const QByteArray payload(index == 145 ? 417 : 1392, static_cast<char>(index + session));
            QByteArray datagram = QByteArray::fromHex("1234 0000 00031611");
            datagram[3] = static_cast<char>(index);
            datagram += payload;
            expected += payload;
            QCOMPARE(sender.writeDatagram(datagram, QHostAddress::LocalHost, port), datagram.size());
        }
        QTRY_COMPARE(frames.size(), 1);
        QCOMPARE(frames.takeFirst().at(1).toByteArray(), expected);
        QCOMPARE(status.validPackets, 146ULL);
        QCOMPARE(status.validPacketsLastSecond, 146ULL);
        QCOMPARE(status.completedFramesLastSecond, 1ULL);
        QCOMPARE(status.assembly.droppedFrames(), 0ULL);
        receiver.stop();
        QCOMPARE(status.completedFramesLastSecond, 0ULL);
        QVERIFY(!status.simulationReceiveBufferBytes);
    }
}

void UdpVideoCheck::assembleSimulationBytes()
{
    UdpVideoReceiver receiver;
    QVERIFY(receiver.start(QStringLiteral("127.0.0.1"), 0, true));
    QSignalSpy frames(&receiver, &UdpVideoReceiver::frameAssembled);
    const auto &status = receiver.status();
    QUdpSocket first;
    QUdpSocket second;
    const auto send = [&](QUdpSocket &socket, const char *hex) {
        const auto bytes = QByteArray::fromHex(hex);
        QCOMPARE(socket.writeDatagram(bytes, QHostAddress::LocalHost, status.bindPort), bytes.size());
    };

    // 两个端口复用同一帧号。样本含零字节和高位字节，可发现混源或文本转换。
    send(first,  "ffff 0001 00000004 00ff");
    send(first,  "ffff 0001 00000004 00ff");
    send(second, "ffff 0000 00000002 11");
    QTRY_COMPARE(status.validPacketsLastSecond, 3ULL);
    QCOMPARE(status.completedFramesLastSecond, 0ULL);
    using Clock = std::chrono::steady_clock;
    const auto beforeLastPart = Clock::now();
    send(first,  "ffff 0000 00000004 abcd");
    QTRY_COMPARE(frames.count(), 1);
    QCOMPARE(status.validPacketsLastSecond, 4ULL);
    QCOMPARE(status.completedFramesLastSecond, 1ULL);
    QCOMPARE(frames.at(0).at(0).toUInt(), 65535U);
    QCOMPARE(frames.at(0).at(1).toByteArray(), QByteArray::fromHex("abcd00ff"));
    QCOMPARE(frames.at(0).at(2).toString(), QStringLiteral("127.0.0.1"));
    QCOMPARE(frames.at(0).at(3).toUInt(), first.localPort());
    const auto assembled = frames.at(0).at(4).value<Clock::time_point>();
    QVERIFY(beforeLastPart <= assembled && assembled <= Clock::now());
    send(second, "ffff 0001 00000002 22");
    QTRY_COMPARE(frames.count(), 2);
    QCOMPARE(frames.at(1).at(0).toUInt(), 65535U);
    QCOMPARE(frames.at(1).at(1).toByteArray(), QByteArray::fromHex("1122"));
    QCOMPARE(frames.at(1).at(3).toUInt(), second.localPort());
    send(first,  "0000 0000 00000001 7e");
    QTRY_COMPARE(frames.count(), 3);
    QCOMPARE(frames.at(2).at(0).toUInt(), 0U);
    QCOMPARE(frames.at(2).at(1).toByteArray(), QByteArray::fromHex("7e"));
    const auto next = frames.at(1).at(4).value<Clock::time_point>();
    const auto wrapped = frames.at(2).at(4).value<Clock::time_point>();
    QVERIFY(assembled <= next && next <= wrapped && wrapped <= Clock::now());
    QCOMPARE(status.assembly.completedFrames, 3ULL);
    QCOMPARE(status.completedFramesLastSecond, 3ULL);
    QCOMPARE(status.assembly.duplicateFragments, 1ULL);

    send(first, "000a 0000 00000002 31");
    send(first, "000a 0001 00000001 3233"); // 矛盾的长度使整帧失效
    send(first, "000a 0001 00000002 32");
    QTRY_COMPARE(status.inconsistentFramePackets, 1ULL);
    QCOMPARE(status.assembly.conflictFrames, 1ULL);
    send(first, "000b 0000 00000002 41");
    send(first, "000b 0001 00000005"); // 包头总长冲突，净载荷为空
    send(first, "000b 0001 00000002 42");
    QTRY_COMPARE(status.assembly.ignoredLateFragments, 2ULL);
    QCOMPARE(status.emptyPayloadPackets, 1ULL);
    QCOMPARE(status.assembly.conflictFrames, 2ULL);
    const auto &peaks = status.assembly.peaks;
    QCOMPARE(peaks.frameBytes, 4);
    QCOMPARE(peaks.frameFragments, 2);
    QCOMPARE(peaks.pendingFrames, 2);
    QCOMPARE(peaks.bufferedBytes, 5);
    QCOMPARE(peaks.bufferedFragments, 3);
    QCOMPARE(status.assembly.pendingFrames, 0);
    QCOMPARE(frames.size(), 3);
    QCOMPARE(status.completedFramesLastSecond, 3ULL);
    QTRY_COMPARE(status.completedFramesLastSecond, 0ULL);
    QCOMPARE(status.assembly.completedFrames, 3ULL);
}

void UdpVideoCheck::assemblySessionBoundary()
{
    UdpVideoReceiver receiver;
    QUdpSocket sender;
    QSignalSpy frames(&receiver, &UdpVideoReceiver::frameAssembled);
    const auto &status = receiver.status();
    const QString address = QStringLiteral("127.0.0.1");
    const auto send = [&](const char *hex) {
        const auto bytes = QByteArray::fromHex(hex);
        QCOMPARE(sender.writeDatagram(bytes, QHostAddress::LocalHost, status.bindPort), bytes.size());
    };

    QVERIFY(receiver.start(address, 0)); // 只看包头
    QVERIFY(!status.simulationReceiveBufferBytes);
    const auto &peaks = status.assembly.peaks;
    const quint16 port = status.bindPort;
    send("0000 0000 00000001 01");
    QTRY_COMPARE(status.validPackets, 1ULL);
    QCOMPARE(frames.size(), 0);
    QCOMPARE(status.completedFramesLastSecond, 0ULL);
    QCOMPARE(peaks.bufferedFragments, 0);
    QVERIFY(receiver.start(address, port, true));
    send("0010 0000 00000003 aacc");
    QTRY_COMPARE(status.assembly.pendingFrames, 1);
    QCOMPARE(peaks.bufferedBytes, 2);
    receiver.stop();
    QCOMPARE(status.assembly.pendingFrames, 0);
    QCOMPARE(peaks.frameBytes, 0);
    QCOMPARE(peaks.frameFragments, 0);
    QCOMPARE(peaks.pendingFrames, 0);
    QCOMPARE(peaks.bufferedBytes, 0);
    QCOMPARE(peaks.bufferedFragments, 0);
    QVERIFY(receiver.start(address, port, true));
    send("0010 0001 00000002 bb");
    QTRY_COMPARE(status.assembly.timeoutFrames, 1ULL); // 停流时也应按时回收
    QCOMPARE(status.assembly.bufferedBytes, 0);
    QCOMPARE(peaks.frameBytes, 1);
    QCOMPARE(peaks.bufferedBytes, 1);
    QCOMPARE(status.completedFramesLastSecond, 0ULL);
    QCOMPARE(frames.size(), 0);
}

QTEST_GUILESS_MAIN(UdpVideoCheck)
#include "UdpVideoCheck.moc"
