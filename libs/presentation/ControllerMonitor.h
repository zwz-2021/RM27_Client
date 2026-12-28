#pragma once

#include "application/ControllerPort.h"

#include <QElapsedTimer>
#include <QTimer>

namespace rm27::presentation {

// 由重装工作台借用，始终在 UI 线程操作。当前没有队内拆帧依据，仅报告接入与收数。
class ControllerMonitor final : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool online READ online NOTIFY changed)
    Q_PROPERTY(QString status READ status NOTIFY changed)

public:
    explicit ControllerMonitor(application::ControllerPort &port);
    bool busy() const
    {
        return busy_;
    }
    bool online() const
    {
        return online_;
    }
    QString status() const;

    // 端口名形如 COM3，波特率为十进制，校验位用 N/O/E。异步结果通过 status 返回。
    Q_INVOKABLE void open(const QString &name, const QString &baud, int dataBits,
                          const QString &parity, int stopBits);
    Q_INVOKABLE void close();

signals:
    void changed();

private:
    void finish(const QString &error);

    application::ControllerPort &port_;
    QTimer update_;
    QElapsedTimer lastRead_;
    QString description_;
    QString detail_;
    quint64 totalBytes_ = 0;
    bool busy_ = false;
    bool online_ = false;
    bool closing_ = false;
};

} // namespace rm27::presentation
