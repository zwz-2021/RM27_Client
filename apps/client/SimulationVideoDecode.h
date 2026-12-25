#pragma once

#include "video/HevcStreamDecoder.h"
#include "video/VideoReceiveHealth.h"
#include "transport/OneSecondCountWindow.h"
#include <QObject>
#include <QJsonArray>
#include <QJsonObject>
#include <QPointer>
#include <QString>
#include <QThreadPool>
#include <QTimer>
#include <QVideoFrame>
#include <QVideoSink>
#include <array>
#include <chrono>
#include <optional>

namespace rm27::transport { class UdpVideoReceiver; }

namespace rm27::client {

// One local simulator is the source of each continuous HEVC segment.
class SimulationVideoDecode final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVideoSink *videoSink READ videoSink WRITE setVideoSink NOTIFY videoSinkChanged)
    Q_PROPERTY(QString statusText READ displayStatus NOTIFY displayStateChanged)
    Q_PROPERTY(bool stale READ stale NOTIFY displayStateChanged)
public:
    SimulationVideoDecode(transport::UdpVideoReceiver &receiver, bool traceVideo);
    QVideoSink *videoSink() const { return sink_.data(); }
    void setVideoSink(QVideoSink *sink);
    QString displayStatus() const { return displayStatus_; }
    bool stale() const { return stale_; }
    // Owner-thread diagnostic sampling; never includes pixels or free-form errors.
    QJsonObject diagnosticSnapshot();
    video::VideoReceiveHealth receiveHealth() const;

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
    static constexpr int TraceLimit = 32;
    // Hashing and delivery may overlap. Each writes only its own member,
    // and stop() joins both workers before combining the two.
    struct FrameSample {
        QJsonObject pixels;
        QJsonValue presentedNs = QJsonValue::Null;
    };
    FrameSample *sampleFor(int index);
    qint64 traceTimeNs(Clock::time_point at) const;
    struct DisplayTiming {
        void record(Clock::time_point now);
        std::optional<Clock::time_point> previous;
        qint64 intervals = 0;
        qint64 over100ms = 0;
        Clock::duration elapsed{};
        Clock::duration maxGap{};
    };
    struct QueueTrace {
        void record(quint16 frameId, qsizetype bytes, const video::HevcSubmission &submission);
        QJsonObject summary(const video::HevcStreamStatus &last) const;
        qint64 accepted = 0;
        qint64 rejected = 0;
        int peakFrames = 0;
        qsizetype peakBytes = 0;
        QJsonValue firstRejection = QJsonValue::Null;
        qint64 delivered = 0;
        // Both the worker and the GUI can replace a picture before delivery.
        qint64 undelivered = 0; // protected by frameMutex_ until the worker joins
    };
    void queueFrame(video::DecodedVideoFrame frame);
    void presentLatest();
    void deliverCurrentFrame();
    void refreshRates();
    void updateDisplay(const video::HevcStreamStatus &state, bool newFrame);
    void setDisplayState(const QString &text, bool stale = false);
    QString statusText(const video::HevcStreamStatus &state) const;
    void stop();

    QTimer refresh_;
    QString address_;
    quint16 port_ = 0;
    quint64 otherSourceFrames_ = 0;
    QPointer<QVideoSink> sink_;
    QVideoFrame currentFrame_;
    // GUI-thread state: remounting the same picture is not a new frame.
    bool currentFrameDelivered_ = false;
    transport::OneSecondCountWindow presentationRate_;
    Clock::time_point lastInput_, lastOutput_;
    const bool traceVideo_;
    DisplayTiming displayTiming_, timingAtLastInput_;
    QueueTrace queueTrace_;
    Clock::time_point traceOrigin_;
    QJsonArray inputSamples_; // owner thread only, capped independently of decoded output
    QString displayStatus_ = QStringLiteral("已停止");
    bool stale_ = false;
    // One replaceable worker output and at most one outstanding GUI wakeup.
    QMutex frameMutex_;
    transport::OneSecondCountWindow decodeRate_;
    std::optional<video::DecodedVideoFrame> pendingFrame_;
    Clock::time_point pendingSince_;
    bool deliveryScheduled_ = false;
    // Fixed storage outlives both the decoder and the optional hash work.
    std::array<FrameSample, TraceLimit> samples_;
    FrameSample *currentSample_ = nullptr; // GUI thread, follows currentFrame_
    QThreadPool hashWorker_;
    video::HevcStreamDecoder decoder_;
};

} // namespace rm27::client
