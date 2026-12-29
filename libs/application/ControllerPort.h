#pragma once

#include <QByteArray>
#include <QObject>
#include <QString>
#include <QStringList>

#include <chrono>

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
    using Clock = std::chrono::steady_clock;

    // 只列出系统报告的 COM 名，不尝试打开。即使列表为空也可手填。
    virtual QStringList portNames() const = 0;
    virtual QString start(SerialSettings settings) = 0;
    virtual void stop() = 0;
    // 读取线程失败后立即失效，不等主线程处理 closed。启用转发时丢弃已排队与驱动中的旧输入。
    virtual bool receiving() const = 0;
    virtual void discardBufferedInput() = 0;

signals:
    void opened();
    // capturedAt 取自读取线程的单调时钟，包含投递到会话线程所花的时间。
    void chunkReceived(const QByteArray &bytes, Clock::time_point capturedAt);
    void closed(const QString &error);
};

} // namespace rm27::application
