#pragma once

#include "transport/OneSecondCountWindow.h"
#include "video/UdpVideoStatus.h"
#include "video/VideoFrameAssembler.h"
#include <QElapsedTimer>
#include <QObject>
#include <QTimer>
#include <chrono>

class QHostAddress;
class QUdpSocket;

namespace rm27::transport {

class UdpVideoReceiver final : public QObject {
    Q_OBJECT
public:
    explicit UdpVideoReceiver(QObject *parent = nullptr);
    // 所有操作在对象所属的 Qt 线程执行。端口 0 由系统分配。
    // 绑定失败返回 false，详情见 status().error。停止后清空本次接收状态。
    // 正常客户端启用组帧。只查看包头的调用方可以关闭，不根据来源地址推断用途。
    bool start(const QString &bindAddress, quint16 port, bool assembleFrames = false);
    void stop();
    // status 借用接收器内的实时数据。diagnosticStatus 按当前时刻采样，返回独立副本。
    const video::UdpVideoStatus &status() const
    {
        return status_;
    }

    video::UdpVideoStatus diagnosticStatus();

signals:
    void statusChanged();
    // 压缩字节不含包头，异步持有时复制 QByteArray。assembledAt 取交付前的单调时钟。
    void frameAssembled(quint16 frameId, const QByteArray &bytes, const QString &sourceAddress, quint16 sourcePort,
                        std::chrono::steady_clock::time_point assembledAt);

private:
    void configureReceiveBuffer();
    void drain();
    void processDatagram(QByteArrayView datagram, const QHostAddress &sender, quint16 senderPort);
    void recordPacket(const video::UdpVideoHeader &header, qsizetype payloadBytes,
                      const QString &address, quint16 port);
    void assembleFrame(const video::UdpVideoHeader &header, QByteArrayView payload,
                       const QString &address, quint16 port);
    void scheduleExpiry();
    void closeSocket();
    void fail(video::UdpVideoState state, QString detail);

    QUdpSocket *socket_;
    QTimer continuation_;
    QTimer notification_;
    QTimer expiry_;
    QElapsedTimer sessionClock_;
    OneSecondCountWindow packetRate_;
    OneSecondCountWindow frameRate_;
    bool assembleFrames_ = false;
    video::VideoFrameAssembler assembler_;
    video::UdpVideoStatus status_;
};

} // namespace rm27::transport
