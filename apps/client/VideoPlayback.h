#pragma once

#include "domain/RunMode.h"
#include "video/UdpVideoStatus.h"
#include "video/HevcStreamDecoder.h"
#include "video/VideoReceiveHealth.h"
#include "transport/OneSecondCountWindow.h"

#include <QMutex>
#include <QObject>
#include <QJsonObject>
#include <QPointer>
#include <QString>
#include <QTimer>
#include <QVideoFrame>
#include <QVideoSink>

#include <chrono>
#include <memory>
#include <optional>

namespace rm27::transport {
class UdpVideoReceiver;
}

namespace rm27::client {

class SimulationVideoTrace;

// 在 Qt 界面线程创建和调用。每个连续解码段只接收同一发送端的完整压缩帧。
class VideoPlayback final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString sourceLabel READ sourceLabel CONSTANT)
    Q_PROPERTY(QVideoSink *videoSink READ videoSink WRITE setVideoSink NOTIFY videoSinkChanged)
    Q_PROPERTY(QString statusText READ displayStatus NOTIFY displayStateChanged)
    Q_PROPERTY(bool hasFrame READ hasFrame NOTIFY displayStateChanged)
    Q_PROPERTY(bool stale READ stale NOTIFY displayStateChanged)
public:
    enum class Trace { Off, Prefix, Replay, Timeline };
    // 接收器的绑定与停止决定解码生命周期。配置只用于标明画面来源。
    VideoPlayback(transport::UdpVideoReceiver &receiver, Trace trace,
                  domain::RunMode mode = domain::RunMode::Simulation);
    ~VideoPlayback() override;

    // 控件由 QML 持有，销毁后弱引用自动失效。重挂旧画面不会重复计为新帧。
    QVideoSink *videoSink() const
    {
        return sink_.data();
    }
    void setVideoSink(QVideoSink *sink);
    QString sourceLabel() const;
    QString displayStatus() const
    {
        return displayStatus_;
    }
    // 当前接收段有可交付的像素帧。旧帧也保留，需同时读取 stale。
    bool hasFrame() const
    {
        return currentFrame_.isValid();
    }
    bool stale() const
    {
        return stale_;
    }
    // 按当前时刻采样。快照不含像素和错误原文，结构化自检另行提供失败详情。
    QJsonObject diagnosticSnapshot();
    video::VideoReceiveHealth receiveHealth() const;
    // 按 UI 线程当前时刻检查控件交付，不再读取解码器或提交视频帧。
    video::VideoDeliveryState currentDelivery() const
    {
        return deliveryState(Clock::now());
    }

signals:
    void videoSinkChanged();
    void displayStateChanged();
    void statusChanged(const QString &text);
    void decodeRateChanged(const QString &text);
    void presentationRateChanged(const QString &text);
    void receiveHealthChanged(const video::VideoReceiveHealth &health);
    void logRecord(const QString &level, const QString &event, const QString &detail);

private:
    using Clock = std::chrono::steady_clock;
    struct FrameRates {
        quint64 decoded;
        quint64 presented;
    };

    void onReceiverState(video::UdpVideoState state);
    void submitFrame(quint16 frameId, const QByteArray &bytes, const QString &address,
                     quint16 port, Clock::time_point assembledAt);
    bool acceptsSource(const QString &address, quint16 port) const;
    bool frameExpired(const video::HevcStreamStatus &state, Clock::time_point now, bool newFrame) const;
    video::VideoDeliveryState deliveryState(Clock::time_point now) const;
    FrameRates frameRates();
    void clearFrames();
    // 解码线程移交像素所有权。界面只取最新帧，不能在持锁时调用控件。
    void queueFrame(video::DecodedVideoFrame frame);
    void presentLatest();
    void deliverCurrentFrame();
    void refreshRates();
    void updateDisplay(const video::HevcStreamStatus &state, bool newFrame);
    void setDisplayState(const QString &text, bool stale = false);
    QString decoderLabel() const;
    QString statusText(const video::HevcStreamStatus &state) const;
    void stop();

    const domain::RunMode mode_;
    QTimer refresh_;
    QString address_;
    quint16 port_ = 0;
    quint64 otherSourceFrames_ = 0;
    QPointer<QVideoSink> sink_;
    QVideoFrame currentFrame_;
    // 界面线程只统计每张画面首次交付。
    bool currentFrameDelivered_ = false;
    Clock::time_point lastSinkDelivery_{};
    transport::OneSecondCountWindow presentationRate_;
    Clock::time_point lastInput_;
    Clock::time_point lastOutput_;
    QString displayStatus_ = QStringLiteral("已停止");
    bool stale_ = false;
    // 只保留最新的待显示画面，界面队列至多留一次唤醒。
    QMutex frameMutex_;
    transport::OneSecondCountWindow decodeRate_;
    std::optional<video::DecodedVideoFrame> pendingFrame_;
    Clock::time_point pendingSince_;
    bool deliveryScheduled_ = false;
    int currentIndex_ = 0;
    // 解码器最后构造，析构时先停止回调再销毁其可能访问的对象。
    std::unique_ptr<SimulationVideoTrace> trace_;
    video::HevcStreamDecoder decoder_;
};

} // namespace rm27::client
