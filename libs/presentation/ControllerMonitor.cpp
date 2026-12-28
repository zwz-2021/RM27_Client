#include "ControllerMonitor.h"

#include <QRegularExpression>

namespace rm27::presentation {

ControllerMonitor::ControllerMonitor(application::ControllerPort &port)
    : port_(port)
{
    // 只节流显示，不按刷新周期分帧或推断控制器失联。
    constexpr int displayIntervalMs = 250;
    update_.setInterval(displayIntervalMs);
    connect(&update_, &QTimer::timeout, this, &ControllerMonitor::changed);
    connect(&port_, &application::ControllerPort::opened, this, [this] {
        if (!closing_) {
            online_ = true;
            update_.start();
            emit changed();
        }
    });
    connect(&port_, &application::ControllerPort::chunkReceived, this, [this](const QByteArray &bytes) {
        if (online_) {
            totalBytes_ += bytes.size();
            lastRead_.start();
        }
    });
    connect(&port_, &application::ControllerPort::closed, this, &ControllerMonitor::finish);
}

QString ControllerMonitor::status() const
{
    if (!online_) {
        return detail_.isEmpty() ? QStringLiteral("串口未打开") : detail_;
    }
    const auto recent = lastRead_.isValid()
        ? QStringLiteral("已收 %1 字节，距上次收数 %2 毫秒").arg(totalBytes_).arg(lastRead_.elapsed())
        : QStringLiteral("等待字节");
    return QStringLiteral("%1 已打开 · %2").arg(description_, recent);
}

void ControllerMonitor::open(const QString &name, const QString &baud, int dataBits,
                             const QString &parity, int stopBits)
{
    if (busy_) {
        return;
    }

    const auto portName = name.trimmed().toUpper();
    static const QRegularExpression portPattern(QStringLiteral("^COM[1-9][0-9]*$"));
    static const QRegularExpression baudPattern(QStringLiteral("^[1-9][0-9]*$"));
    const auto number = portName.mid(3).toUInt();
    const auto baudRate = baud.trimmed().toUInt();
    if (!portPattern.match(portName).hasMatch() || !number
        || !baudPattern.match(baud.trimmed()).hasMatch() || !baudRate) {
        finish(QStringLiteral("请输入 COM 加正整数和设备实际波特率。"));
        return;
    }
    using Parity = application::SerialParity;
    Parity check = Parity::None;
    if (parity == QStringLiteral("O")) {
        check = Parity::Odd;
    } else if (parity == QStringLiteral("E")) {
        check = Parity::Even;
    } else if (parity != QStringLiteral("N")) {
        finish(QStringLiteral("校验位仅支持 N、O、E。"));
        return;
    }

    const auto error = port_.start({number, baudRate, dataBits, check, stopBits});
    if (!error.isEmpty()) {
        finish(error);
        return;
    }
    description_ = QStringLiteral("%1 · %2 · %3%4%5").arg(portName).arg(baudRate)
        .arg(dataBits).arg(parity).arg(stopBits);
    detail_ = QStringLiteral("正在打开 %1").arg(description_);
    busy_ = true;
    emit changed();
}

void ControllerMonitor::close()
{
    if (!busy_ || closing_) {
        return;
    }
    online_ = false;
    closing_ = true;
    update_.stop();
    detail_ = QStringLiteral("正在关闭串口");
    port_.stop();
    emit changed();
}

void ControllerMonitor::finish(const QString &error)
{
    update_.stop();
    totalBytes_ = 0;
    lastRead_.invalidate();
    busy_ = online_ = closing_ = false;
    detail_ = error.isEmpty() ? QStringLiteral("串口已关闭") : error;
    emit changed();
}

} // namespace rm27::presentation
