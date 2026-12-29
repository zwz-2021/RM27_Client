#include "ControllerRelay.h"

#include "ClientSession.h"

namespace rm27::application {

ControllerRelay::ControllerRelay(ControllerPort &port, ClientSession &session)
    : port_(port), session_(session), input_(session.heavyControlInput())
{
    connect(&session_, &ClientSession::heavyControlSubmitted, this, [this](const QString &error) {
        // 共用手动发送的通道，但只统计控制器独占期间的提交，QoS 0 没有 Broker 回执。
        if (forwarding()) {
            reading_.lastError = error;
            if (error.isEmpty()) {
                ++reading_.submitted;
            } else {
                ++reading_.refused;
            }
        }
    });
}

ControllerRelay::~ControllerRelay()
{
    stop();
}

void ControllerRelay::reset(std::optional<protocol::BoardLinkMarkers> markers,
                            std::chrono::milliseconds timeout)
{
    stop();
    timeout_ = timeout;
    parser_ = protocol::BoardLinkParser(markers);
    reading_ = {};
    lastRead_.reset();
    lastFrame_.reset();
}

bool ControllerRelay::forwarding() const
{
    return enabledAt_ && input_.controllerLive_;
}

bool ControllerRelay::fresh() const
{
    return port_.receiving() && lastFrame_ && Clock::now() - *lastFrame_ < timeout_;
}

QString ControllerRelay::blockedReason() const
{
    if (!port_.receiving()) {
        return QStringLiteral("请先打开串口。");
    }
    if (!fresh() || reading_.data.isEmpty()) {
        return QStringLiteral("等待头尾匹配且长度有效的新帧。");
    }
    if (const auto error = session_.operationAccessError(domain::Operation::CustomControl); !error.isEmpty()) {
        return error;
    }
    if (session_.heavyControlState() != HeavyControlState::MatchInProgress) {
        return QStringLiteral("仅在比赛进行中、局号有效且未暂停时可转发。");
    }
    return {};
}

QString ControllerRelay::start()
{
    refresh();
    if (forwarding()) {
        return {};
    }
    if (const auto reason = blockedReason(); !reason.isEmpty()) {
        return reason;
    }
    if (!input_.enableController([this] { return fresh(); })) {
        return QStringLiteral("请让重装工作台保持前台，并检查输入和连接状态。");
    }
    // 核对时的帧只能预览。串口队列、驱动缓冲和本地半帧都不能跨过确认时刻。
    enabledAt_ = Clock::now();
    port_.discardBufferedInput();
    parser_.discardPartial();
    reading_.submitted = 0;
    reading_.refused = 0;
    reading_.stoppedReason.clear();
    reading_.lastError.clear();
    return {};
}

void ControllerRelay::stop()
{
    if (forwarding()) {
        input_.clear();
    }
    enabledAt_.reset();
    parser_.discardPartial();
    reading_.stoppedReason = QStringLiteral("已停止转发");
}

void ControllerRelay::invalidateFrame()
{
    reading_.data.clear();
    lastFrame_.reset();
    parser_.discardPartial();
    parser_.resetSequence();
}

void ControllerRelay::refresh()
{
    // 输入对象会在窗口、局次、权限、身份和比赛条件变化的瞬间撤销转发。
    const bool expired = lastFrame_ && !fresh();
    if (enabledAt_ && (!forwarding() || expired)) {
        stop();
        reading_.stoppedReason = expired ? QStringLiteral("有效帧超时，已停发")
                                         : QStringLiteral("焦点或会话条件变化，已停发");
        invalidateFrame();
    } else if (expired) {
        invalidateFrame();
    }
}

void ControllerRelay::receive(QByteArrayView bytes, Clock::time_point capturedAt)
{
    refresh();
    const auto now = Clock::now();
    if (!port_.receiving() || capturedAt > now || now - capturedAt >= timeout_
        || (enabledAt_ && capturedAt < *enabledAt_)) {
        parser_.discardPartial();
        return;
    }
    if (lastRead_ && capturedAt - *lastRead_ >= timeout_) {
        parser_.discardPartial();
    }
    lastRead_ = capturedAt;

    const auto batch = parser_.feed(bytes);
    reading_.frames += batch.accepted;
    reading_.duplicates += batch.duplicates;
    reading_.sequenceJumps += batch.sequenceJumps;
    reading_.malformed += batch.malformed;
    reading_.oversized += batch.oversized;
    if (batch.oversized) {
        reading_.lastOversizedBytes = batch.lastOversizedBytes;
    }
    if (batch.malformed || batch.oversized) {
        reading_.data.clear();
        if (forwarding()) {
            input_.discardSample();
        }
    }
    if (batch.data.isEmpty()) {
        return;
    }

    lastFrame_ = capturedAt;
    reading_.sequence = batch.sequence;
    reading_.data = batch.data;
    if (forwarding()) {
        submit(batch.data);
    }
}

void ControllerRelay::submit(const QByteArray &data)
{
    if (const auto ticket = input_.beginSample()) {
        // 进入现有 75 Hz 调度器。限频期间新输入覆盖旧值，取用时还会再查焦点、时效与权限。
        input_.submit(*ticket, data);
    }
}

} // namespace rm27::application
