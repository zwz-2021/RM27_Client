#pragma once

#include "application/ControllerRelay.h"

#include <QTimer>
#include <QVariantMap>

namespace rm27::presentation {

// 重装工作台在 UI 线程借用。online 仅指串口打开，实收、转发和机端执行分别判断。
class ControllerMonitor final : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool online READ online NOTIFY changed)
    Q_PROPERTY(QString status READ status NOTIFY changed)
    Q_PROPERTY(bool validFrame READ validFrame NOTIFY changed)
    Q_PROPERTY(QString frameStatus READ frameStatus NOTIFY changed)
    Q_PROPERTY(QString dataPreview READ dataPreview NOTIFY changed)
    Q_PROPERTY(bool canForward READ canForward NOTIFY changed)
    Q_PROPERTY(bool forwarding READ forwarding NOTIFY changed)
    Q_PROPERTY(QString forwardStatus READ forwardStatus NOTIFY changed)
    Q_PROPERTY(QVariantMap settings READ settings NOTIFY settingsChanged)
    Q_PROPERTY(int defaultTimeoutMs READ defaultTimeoutMs CONSTANT)

public:
    ControllerMonitor(application::ControllerPort &port, application::ClientSession &session);
    bool busy() const
    {
        return busy_;
    }
    bool online() const
    {
        return online_;
    }
    QString status() const;
    bool validFrame() const;
    QString frameStatus() const;
    QString dataPreview() const;
    bool canForward() const;
    bool forwarding() const { return relay_.forwarding(); }
    QString forwardStatus() const;
    // 本工作台最后一次打开时的参数。重建明细面板时用于回填，换会话不继承。
    QVariantMap settings() const { return settings_; }
    int defaultTimeoutMs() const { return 250; }
    Q_INVOKABLE QStringList portNames() const { return port_.portNames(); }

    // 端口名形如 COM3，波特率为十进制，校验位用 N/O/E。异步结果通过 status 返回。
    Q_INVOKABLE void open(const QString &name, const QString &baud, int dataBits,
                          const QString &parity, int stopBits);
    // 头尾均空则只读识别，否则填两个十六进制字节。有效帧超时为十进制毫秒。
    Q_INVOKABLE void openBoardLink(const QString &name, const QString &baud, int dataBits,
                                   const QString &parity, int stopBits, const QString &header,
                                   const QString &tail, const QString &timeoutMs);
    // 人工核对头尾后显式启用。失败原因见 forwardStatus，停用不影响只读采集。
    Q_INVOKABLE void startForwarding();
    Q_INVOKABLE void stopForwarding();
    Q_INVOKABLE void close();

signals:
    void changed();
    void settingsChanged();

private:
    void finish(const QString &error);

    application::ControllerPort &port_;
    application::ClientSession &session_;
    application::ControllerRelay relay_;
    QTimer update_;
    std::optional<application::ControllerPort::Clock::time_point> lastRead_;
    QString description_;
    QString detail_;
    QString startError_;
    QVariantMap settings_;
    QByteArray rawPreview_;
    quint64 totalBytes_ = 0;
    bool binaryPort_ = false;
    bool autoDetect_ = false;
    bool busy_ = false;
    bool online_ = false;
    bool closing_ = false;
};

} // namespace rm27::presentation
