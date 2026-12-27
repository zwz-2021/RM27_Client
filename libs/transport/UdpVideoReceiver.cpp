#include "transport/UdpVideoReceiver.h"

#include "protocol/UdpVideoCodec.h"
#include <QUdpSocket>
#include <QVariant>

namespace rm27::transport {
using video::UdpVideoState;

namespace {

constexpr int PacketsPerTurn = 64;
constexpr int StatusIntervalMs = 100;

} // namespace

UdpVideoReceiver::UdpVideoReceiver(QObject *parent)
    : QObject(parent), socket_(new QUdpSocket(this))
{
    continuation_.setSingleShot(true);
    notification_.setSingleShot(true);
    notification_.setInterval(StatusIntervalMs);
    expiry_.setSingleShot(true);
    expiry_.setTimerType(Qt::PreciseTimer);
    connect(socket_, &QUdpSocket::readyRead, this, &UdpVideoReceiver::drain);
    connect(&continuation_, &QTimer::timeout, this, &UdpVideoReceiver::drain);
    connect(&notification_, &QTimer::timeout, this, [this] {
        const auto nowMs = sessionClock_.elapsed();
        status_.validPacketsLastSecond = packetRate_.countAt(nowMs);
        status_.completedFramesLastSecond = frameRate_.countAt(nowMs);
        if (status_.validPacketsLastSecond != 0 || status_.completedFramesLastSecond != 0) {
            notification_.start();
        }
        emit statusChanged();
    });
    connect(&expiry_, &QTimer::timeout, this, [this] {
        if (assembler_.expire(sessionClock_.elapsed())) {
            status_.assembly = assembler_.stats();
            if (!notification_.isActive()) {
                notification_.start();
            }
        }
        scheduleExpiry();
    });
    connect(socket_, &QUdpSocket::errorOccurred, this, [this](QAbstractSocket::SocketError error) {
        if (status_.state == UdpVideoState::Bound && error != QAbstractSocket::TemporaryError) {
            fail(UdpVideoState::ReadFailed, socket_->errorString());
        }
    });
}

bool UdpVideoReceiver::start(const QString &bindAddress, quint16 port, bool assembleLocalSimulation)
{
    if (status_.state == UdpVideoState::Bound && status_.bindAddress == bindAddress
        && assembleLocalSimulation_ == assembleLocalSimulation
        && (port == 0 || status_.bindPort == port)) {
        return true;
    }
    closeSocket();
    status_ = {};
    status_.bindAddress = bindAddress;
    status_.bindPort = port;
    QHostAddress address;
    if (!address.setAddress(bindAddress)) {
        fail(UdpVideoState::BindFailed, QStringLiteral("无效的本地 IP 地址"));
        return false;
    }
    if (!socket_->bind(address, port, QAbstractSocket::DontShareAddress)) {
        fail(UdpVideoState::BindFailed, socket_->errorString());
        return false;
    }
    if (assembleLocalSimulation && (address.isLoopback() || address == QHostAddress::AnyIPv4)) {
        configureReceiveBuffer();
    }
    status_.state = UdpVideoState::Bound;
    status_.bindPort = socket_->localPort();
    assembleLocalSimulation_ = assembleLocalSimulation;
    sessionClock_.start();
    emit statusChanged();
    return true;
}

void UdpVideoReceiver::configureReceiveBuffer()
{
    // 大关键帧可能在一次事件循环内到齐。绑定后描述符才可用，不缩小已有缓冲。
    const auto option = QAbstractSocket::ReceiveBufferSizeSocketOption;
    int actualBytes = socket_->socketOption(option).toInt();
    if (actualBytes < video::SimulationReceiveBufferBytes) {
        socket_->setSocketOption(option, video::SimulationReceiveBufferBytes);
        actualBytes = socket_->socketOption(option).toInt();
    }
    status_.simulationReceiveBufferBytes = actualBytes;
}

void UdpVideoReceiver::closeSocket()
{
    status_.state = UdpVideoState::Stopped;
    continuation_.stop();
    notification_.stop();
    expiry_.stop();
    status_.lastValidPacketAt.invalidate();
    status_.lastCompletedFrameAt.invalidate();
    packetRate_.clear();
    status_.validPacketsLastSecond = 0;
    frameRate_.clear();
    status_.completedFramesLastSecond = 0;
    assembleLocalSimulation_ = false;
    assembler_.reset();
    status_.assembly.pendingFrames = 0;
    status_.assembly.bufferedBytes = 0;
    status_.assembly.bufferedFragments = 0;
    socket_->close();
}

void UdpVideoReceiver::fail(UdpVideoState state, QString detail)
{
    closeSocket();
    status_.state = state;
    status_.error = detail;
    emit statusChanged();
}

void UdpVideoReceiver::stop()
{
    if (status_.state == UdpVideoState::Stopped) {
        return;
    }
    closeSocket();
    status_ = {};
    emit statusChanged();
}

video::UdpVideoStatus UdpVideoReceiver::diagnosticStatus()
{
    auto snapshot = status_;
    if (snapshot.state == UdpVideoState::Bound) {
        const auto nowMs = sessionClock_.elapsed();
        snapshot.validPacketsLastSecond = packetRate_.countAt(nowMs);
        snapshot.completedFramesLastSecond = frameRate_.countAt(nowMs);
    }
    return snapshot;
}

void UdpVideoReceiver::scheduleExpiry()
{
    const auto deadlineMs = assembler_.nextDeadlineMs();
    if (deadlineMs) {
        const int remainingMs = static_cast<int>(qMax<qint64>(0, *deadlineMs - sessionClock_.elapsed()));
        if (!expiry_.isActive() || remainingMs < expiry_.remainingTime()) {
            expiry_.start(remainingMs);
        }
    } else {
        expiry_.stop();
    }
}

void UdpVideoReceiver::drain()
{
    if (status_.state != UdpVideoState::Bound) {
        return;
    }
    // 多读 1 字节，避免把已截断的超长包当作刚好 1400 字节的有效包。
    char bytes[video::MaxVideoDatagramBytes + 1];
    for (int i = 0; i < PacketsPerTurn && socket_->hasPendingDatagrams(); ++i) {
        QHostAddress sender;
        quint16 senderPort = 0;
        const qint64 packetBytes = socket_->readDatagram(bytes, sizeof(bytes), &sender, &senderPort);
        if (packetBytes < 0) {
            if (status_.state == UdpVideoState::Bound && socket_->error() != QAbstractSocket::TemporaryError) {
                fail(UdpVideoState::ReadFailed, socket_->errorString());
            }
            return;
        }
        processDatagram(QByteArrayView(bytes, packetBytes), sender, senderPort);
    }
    if (status_.state != UdpVideoState::Bound) {
        return;
    }
    scheduleExpiry();
    if (!notification_.isActive()) {
        notification_.start();
    }
    // Qt 可能合并 readyRead。分批读取，给同线程的 MQTT 和界面留出处理时间。
    if (socket_->hasPendingDatagrams() && !continuation_.isActive()) {
        continuation_.start(0);
    }
}

void UdpVideoReceiver::processDatagram(QByteArrayView datagram, const QHostAddress &sender, quint16 senderPort)
{
    const auto header = protocol::decodeVideoHeader(datagram);
    if (!header) {
        if (datagram.size() < video::VideoHeaderBytes) {
            ++status_.shortPackets;
        } else {
            ++status_.oversizedPackets;
        }
        return;
    }

    const auto payload = datagram.sliced(video::VideoHeaderBytes);
    const QString address = sender.toString();
    recordPacket(*header, payload.size(), address, senderPort);

    // 能读出包头的坏片仍交给组帧器，避免把发生过冲突的同号帧拼出来。
    if (assembleLocalSimulation_ && sender.isLoopback()) {
        assembleFrame(*header, payload, address, senderPort);
    }
}

void UdpVideoReceiver::recordPacket(const video::UdpVideoHeader &header, qsizetype payloadBytes,
                                    const QString &address, quint16 port)
{
    if (payloadBytes == 0) {
        ++status_.emptyPayloadPackets;
        return;
    }
    if (!header.acceptsPayload(payloadBytes)) {
        ++status_.inconsistentFramePackets;
        return;
    }
    ++status_.validPackets;
    status_.lastValidPacketAt.start();
    status_.validPacketsLastSecond = packetRate_.record(sessionClock_.elapsed());
    status_.lastHeader = header;
    status_.lastSourceAddress = address;
    status_.lastSourcePort = port;
    status_.lastPacketBytes = static_cast<int>(payloadBytes) + video::VideoHeaderBytes;
}

void UdpVideoReceiver::assembleFrame(const video::UdpVideoHeader &header, QByteArrayView payload,
                                     const QString &address, quint16 port)
{
    const auto frame = assembler_.accept(address, port, header, payload, sessionClock_.elapsed());
    status_.assembly = assembler_.stats();
    if (!frame) {
        return;
    }

    const auto assembledAt = std::chrono::steady_clock::now();
    status_.lastCompletedFrameAt.start();
    status_.completedFramesLastSecond = frameRate_.record(sessionClock_.elapsed());
    status_.lastFrame = video::UdpFrameInfo{header.frameId, frame->size(), address, port};
    emit frameAssembled(header.frameId, *frame, address, port, assembledAt);
}

} // namespace rm27::transport
