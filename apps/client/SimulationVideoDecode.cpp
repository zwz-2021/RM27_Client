#include "SimulationVideoDecode.h"
#include "SimulationVideoTrace.h"
#include "transport/UdpVideoReceiver.h"

#include <QAbstractVideoBuffer>
#include <QJsonDocument>
#include <utility>

namespace rm27::client {
namespace {

constexpr auto FrameTimeout = std::chrono::milliseconds(video::VideoFreshnessMs);
constexpr int RefreshIntervalMs = 100;
constexpr int MaxDiagnosticCharacters = 320;

qint64 monotonicMs(std::chrono::steady_clock::time_point time)
{
    return std::chrono::duration_cast<std::chrono::milliseconds>(time.time_since_epoch()).count();
}

// 渲染线程可能跨窗口缩放继续读像素，QVideoFrame 始终持有独立的共享引用。
class DecodedPixelBuffer final : public QAbstractVideoBuffer {
public:
    explicit DecodedPixelBuffer(video::DecodedVideoFrame frame)
        : frame_(std::move(frame))
    {
    }

    QVideoFrameFormat format() const override
    {
        return {{frame_.width, frame_.height}, QVideoFrameFormat::Format_YUV420P};
    }

    MapData map(QVideoFrame::MapMode mode) override
    {
        if (mode != QVideoFrame::ReadOnly)
            return {};
        const int lumaBytes = frame_.width * frame_.height;
        const int chromaWidth = (frame_.width + 1) / 2;
        const int chromaBytes = chromaWidth * ((frame_.height + 1) / 2);
        // Qt 的只读映射仍用可写指针表示。用 constData 避免触发分离和复制。
        auto *pixels = reinterpret_cast<uchar *>(const_cast<char *>(frame_.pixels.constData()));
        return {3, {frame_.width, chromaWidth, chromaWidth},
                {pixels, pixels + lumaBytes, pixels + lumaBytes + chromaBytes}, {lumaBytes, chromaBytes, chromaBytes}};
    }

private:
    video::DecodedVideoFrame frame_;
};

} // namespace

SimulationVideoDecode::SimulationVideoDecode(transport::UdpVideoReceiver &receiver, Trace trace)
    : trace_(trace == Trace::Off ? nullptr : std::make_unique<SimulationVideoTrace>(trace))
{
    refresh_.setInterval(RefreshIntervalMs);
    connect(&refresh_, &QTimer::timeout, this, [this] {
        const auto state = decoder_.status();
        updateDisplay(state, false);
        emit statusChanged(statusText(state));
        refreshRates();
        emit receiveHealthChanged(receiveHealth());
    });
    connect(&receiver, &transport::UdpVideoReceiver::statusChanged, this, [this, &receiver] {
        onReceiverState(receiver.status().state);
    });
    connect(&receiver, &transport::UdpVideoReceiver::frameAssembled, this, &SimulationVideoDecode::submitFrame);
}

SimulationVideoDecode::~SimulationVideoDecode() = default;

void SimulationVideoDecode::onReceiverState(video::UdpVideoState state)
{
    if (state != video::UdpVideoState::Bound) {
        stop();
        if (state == video::UdpVideoState::BindFailed)
            setDisplayState(QStringLiteral("视频端口绑定失败，请查看运行信息"));
        else if (state == video::UdpVideoState::ReadFailed)
            setDisplayState(QStringLiteral("视频接收失败，请查看运行信息"));
        return;
    }
    if (refresh_.isActive())
        return;

    if (trace_)
        trace_->start();
    decoder_.start([this](video::DecodedVideoFrame frame) {
        if (trace_)
            trace_->recordPicture(frame);
        queueFrame(std::move(frame));
    });
    setDisplayState(QStringLiteral("等待模拟画面"));
    refresh_.start();
    refreshRates();
    emit statusChanged(statusText(decoder_.status()));
    emit receiveHealthChanged(receiveHealth());
}

bool SimulationVideoDecode::acceptsSource(const QString &address, quint16 port) const
{
    if (port_ == 0 || (port == port_ && address == address_))
        return true;
    // 排队和解码中的参考图属于当前来源，整段排空后才能接纳其他来源。
    const auto state = decoder_.status();
    return state.phase == video::HevcStreamPhase::Idle && state.pendingFrames == 0;
}

void SimulationVideoDecode::submitFrame(quint16 frameId, const QByteArray &bytes, const QString &address,
                                        quint16 port, Clock::time_point assembledAt)
{
    if (!refresh_.isActive())
        return;
    if (!acceptsSource(address, port)) {
        ++otherSourceFrames_;
        return;
    }

    video::HevcSubmission submission;
    const bool accepted = decoder_.submit(bytes, trace_ ? &submission : nullptr);
    if (trace_)
        trace_->recordSubmission(frameId, bytes.size(), submission);
    if (!accepted)
        return;
    lastInput_ = Clock::now();
    if (trace_)
        trace_->recordInput(frameId, bytes, assembledAt);
    address_ = address;
    port_ = port;
}

void SimulationVideoDecode::setVideoSink(QVideoSink *sink)
{
    if (sink_ == sink)
        return;
    if (sink_)
        sink_->setVideoFrame({});
    sink_ = sink;
    lastSinkDelivery_ = {};
    deliverCurrentFrame();
    emit videoSinkChanged();
    emit receiveHealthChanged(receiveHealth());
}

void SimulationVideoDecode::queueFrame(video::DecodedVideoFrame frame)
{
    QMutexLocker lock(&frameMutex_);
    // 解码输出先计数再覆盖槽位。排空期间的画面按实际出画时刻计入。
    const auto now = Clock::now();
    decodeRate_.record(monotonicMs(now));
    if (trace_ && pendingFrame_)
        trace_->recordUndelivered(pendingFrame_->index, "pendingReplaced");
    pendingFrame_ = std::move(frame);
    pendingSince_ = now;
    if (!deliveryScheduled_) {
        deliveryScheduled_ = true;
        QMetaObject::invokeMethod(this, &SimulationVideoDecode::presentLatest, Qt::QueuedConnection);
    }
}

SimulationVideoDecode::FrameRates SimulationVideoDecode::frameRates()
{
    QMutexLocker lock(&frameMutex_);
    const auto nowMs = monotonicMs(Clock::now());
    return {decodeRate_.countAt(nowMs), presentationRate_.countAt(nowMs)};
}

void SimulationVideoDecode::refreshRates()
{
    const auto rates = frameRates();
    emit decodeRateChanged(QStringLiteral("最近 1 秒解码输出：%1 帧/秒").arg(rates.decoded));
    emit presentationRateChanged(QStringLiteral("最近 1 秒控件交付：%1 帧/秒").arg(rates.presented));
}

bool SimulationVideoDecode::frameExpired(const video::HevcStreamStatus &state,
                                         Clock::time_point now, bool newFrame) const
{
    // 新输入不能让旧画面重新生效。排空时有画面输出也不能掩盖断流。
    return !state.error.isEmpty() || state.phase == video::HevcStreamPhase::WaitingForPicture
        || now - lastInput_ >= FrameTimeout || now - lastOutput_ >= FrameTimeout
        || (stale_ && !newFrame);
}

QJsonObject SimulationVideoDecode::diagnosticSnapshot()
{
    const bool active = refresh_.isActive();
    const auto status = decoder_.status();
    const auto rates = frameRates();
    const bool hasFrame = currentFrame_.isValid();
    const bool expired = hasFrame && frameExpired(status, Clock::now(), false);
    QString state = QStringLiteral("stopped");
    if (active) {
        if (!status.error.isEmpty()) state = QStringLiteral("error");
        else if (expired) state = QStringLiteral("stale");
        else state = hasFrame ? QStringLiteral("playing") : QStringLiteral("waiting");
    }
    QString phase = QStringLiteral("idle");
    if (status.phase == video::HevcStreamPhase::WaitingForPicture) phase = QStringLiteral("waiting_for_picture");
    if (status.phase == video::HevcStreamPhase::Decoding) phase = QStringLiteral("decoding");
    return {{"state", state}, {"phase", phase},
        {"decoded_frames_total", QString::number(status.decodedFrames)},
        {"decoded_frames_last_second", active ? QJsonValue(QString::number(rates.decoded)) : QJsonValue(QJsonValue::Null)},
        {"presented_frames_last_second", active ? QJsonValue(QString::number(rates.presented)) : QJsonValue(QJsonValue::Null)},
        {"pending_frames", status.pendingFrames}, {"pending_bytes", status.pendingBytes},
        {"dropped_frames_total", QString::number(status.droppedFrames)},
        {"other_source_frames_total", QString::number(otherSourceFrames_)},
        {"width", status.width > 0 ? QJsonValue(status.width) : QJsonValue(QJsonValue::Null)},
        {"height", status.height > 0 ? QJsonValue(status.height) : QJsonValue(QJsonValue::Null)},
        {"has_frame", hasFrame}, {"frame_stale", expired}, {"sink_attached", bool(sink_)},
        {"error_present", !status.error.isEmpty()}, {"diagnostic_present", !status.diagnostic.isEmpty()}};
}

video::VideoReceiveHealth SimulationVideoDecode::receiveHealth() const
{
    if (!refresh_.isActive()) return {};
    const auto state = decoder_.status();
    const auto now = Clock::now();
    using Delivery = video::VideoDeliveryState;
    auto delivery = Delivery::Detached;
    if (sink_) {
        if (lastSinkDelivery_ == Clock::time_point{}) delivery = Delivery::Waiting;
        else delivery = now - lastSinkDelivery_ >= FrameTimeout ? Delivery::Stale : Delivery::Fresh;
    }
    const bool waiting = state.phase == video::HevcStreamPhase::WaitingForPicture;
    if (!state.error.isEmpty()) return {video::VideoReceiveState::Error, waiting, state.error, delivery};
    if (!currentFrame_.isValid()) return {video::VideoReceiveState::Waiting, waiting, {}, delivery};
    const bool expired = frameExpired(state, now, false);
    return {expired ? video::VideoReceiveState::Stale : video::VideoReceiveState::Playing, waiting, {}, delivery};
}

void SimulationVideoDecode::deliverCurrentFrame()
{
    if (!sink_)
        return;
    const auto frame = currentFrame_;
    // 先记首次交付，再调用控件。同线程回调可能立刻卸载控件，或停机重开并清空计数。
    if (!currentFrameDelivered_ && frame.isValid() && refresh_.isActive()) {
        currentFrameDelivered_ = true;
        const auto now = Clock::now();
        lastSinkDelivery_ = now;
        presentationRate_.record(monotonicMs(now));
        if (trace_)
            trace_->recordDelivery(currentIndex_, now);
    }
    sink_->setVideoFrame(frame);
}

void SimulationVideoDecode::presentLatest()
{
    std::optional<video::DecodedVideoFrame> frame;
    {
        QMutexLocker lock(&frameMutex_);
        deliveryScheduled_ = false;
        frame.swap(pendingFrame_);
        if (!frame)
            return;
        if (trace_ && currentFrame_.isValid() && !currentFrameDelivered_)
            trace_->recordUndelivered(currentIndex_, "currentReplaced");
        lastOutput_ = pendingSince_;
    }
    currentIndex_ = frame->index;
    currentFrame_ = QVideoFrame(std::make_unique<DecodedPixelBuffer>(std::move(*frame)));
    currentFrameDelivered_ = false;
    deliverCurrentFrame();
    updateDisplay(decoder_.status(), true);
    emit receiveHealthChanged(receiveHealth());
}

void SimulationVideoDecode::updateDisplay(const video::HevcStreamStatus &state, bool newFrame)
{
    if (!state.error.isEmpty()) {
        const bool hasFrame = currentFrame_.isValid();
        setDisplayState(hasFrame ? QStringLiteral("画面已过期 · 解码失败，请查看运行信息")
                                 : QStringLiteral("解码失败，请查看运行信息"), hasFrame);
    } else if (state.phase == video::HevcStreamPhase::WaitingForPicture) {
        const bool hasFrame = currentFrame_.isValid();
        setDisplayState(hasFrame ? QStringLiteral("画面已过期 · 等待可解码画面")
                                 : QStringLiteral("等待可解码画面"), hasFrame);
    } else if (currentFrame_.isValid()) {
        const auto now = Clock::now();
        const bool expired = frameExpired(state, now, newFrame);
        setDisplayState(expired ? QStringLiteral("画面已过期") : QStringLiteral("正在播放"), expired);
    }
}

void SimulationVideoDecode::setDisplayState(const QString &text, bool stale)
{
    if (displayStatus_ == text && stale_ == stale)
        return;
    displayStatus_ = text;
    stale_ = stale;
    emit displayStateChanged();
}

QString SimulationVideoDecode::statusText(const video::HevcStreamStatus &state) const
{
    QString detail;
    switch (state.phase) {
    case video::HevcStreamPhase::Idle: detail = QStringLiteral("等待输入"); break;
    case video::HevcStreamPhase::WaitingForPicture:
        detail = QStringLiteral("等待可解码画面（参数集和关键帧）");
        break;
    case video::HevcStreamPhase::Decoding: detail = QStringLiteral("正在解码"); break;
    }
    detail += QStringLiteral(" · 已解码 %1 帧").arg(state.decodedFrames);
    if (state.width > 0)
        detail += QStringLiteral(" · %1×%2").arg(state.width).arg(state.height);
    detail += QStringLiteral(" · 排队 %1 帧 / %2 字节 · 输入丢弃 %3 帧")
                  .arg(state.pendingFrames).arg(state.pendingBytes).arg(state.droppedFrames);
    if (otherSourceFrames_)
        detail += QStringLiteral(" · 忽略其他发送端 %1 帧").arg(otherSourceFrames_);
    if (!state.error.isEmpty())
        detail += QStringLiteral("\n解码错误 · %1。请检查视频源和 FFmpeg，必要时停止并重新启动数据源。").arg(state.error);
    if (!state.diagnostic.isEmpty())
        detail += QStringLiteral("\nFFmpeg 最近诊断 · ") + state.diagnostic.simplified().right(MaxDiagnosticCharacters);
    return QStringLiteral("本机模拟解码 · ") + detail;
}

void SimulationVideoDecode::clearFrames()
{
    // 解码已停止。排队的唤醒仍可复用，只会读到空槽位或新会话的画面。
    {
        QMutexLocker lock(&frameMutex_);
        if (trace_) {
            if (pendingFrame_)
                trace_->recordUndelivered(pendingFrame_->index, "pendingStopped");
            if (currentFrame_.isValid() && !currentFrameDelivered_)
                trace_->recordUndelivered(currentIndex_, "currentStopped");
        }
        pendingFrame_.reset();
        decodeRate_.clear();
    }
    currentFrame_ = {};
    currentIndex_ = 0;
    currentFrameDelivered_ = false;
    lastSinkDelivery_ = {};
    presentationRate_.clear();
    if (sink_)
        sink_->setVideoFrame({});
}

void SimulationVideoDecode::stop()
{
    if (refresh_.isActive()) {
        refresh_.stop();
        const auto last = decoder_.stop();
        clearFrames();
        if (trace_) {
            trace_->finish(last, [this](const QString &event, const QJsonDocument &data) {
                emit logRecord(QStringLiteral("info"), event, QString::fromUtf8(data.toJson(QJsonDocument::Compact)));
            });
        }
        emit logRecord(last.error.isEmpty() && last.diagnostic.isEmpty() ? QStringLiteral("info") : QStringLiteral("warning"),
                       QStringLiteral("video.decode_summary"), statusText(last));
        address_.clear();
        port_ = 0;
        otherSourceFrames_ = 0;
    }
    setDisplayState(QStringLiteral("已停止"));
    emit decodeRateChanged(QStringLiteral("最近 1 秒解码输出：—"));
    emit presentationRateChanged(QStringLiteral("最近 1 秒控件交付：—"));
    emit statusChanged(QStringLiteral("本机模拟解码 · 已停止 · 已解码 0 帧"));
    emit receiveHealthChanged(receiveHealth());
}

} // namespace rm27::client
