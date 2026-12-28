#pragma once

#include <QByteArray>
#include <QObject>
#include <QString>

namespace rm27::application {

enum class SerialParity { None, Odd, Even };

struct SerialSettings {
    quint32 portNumber;
    quint32 baudRate;
    int dataBits;
    SerialParity parity;
    int stopBits;
};

// 所属线程启停和收结果。start 返回空串表示受理，opened 后才可收数。
// stop 异步释放，等 closed 再开。每次读取是一段自有字节，不能用读取边界推定设备帧。
class ControllerPort : public QObject {
    Q_OBJECT
public:
    virtual QString start(SerialSettings settings) = 0;
    virtual void stop() = 0;

signals:
    void opened();
    void chunkReceived(const QByteArray &bytes);
    void closed(const QString &error);
};

} // namespace rm27::application
