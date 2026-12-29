#pragma once

#include "ControllerPort.h"
#include "protocol/BoardLinkParser.h"

namespace rm27::application {

class ClientSession;
class HeavyControlInput;

struct ControllerReading {
    QByteArray data;
    quint8 sequence = 0;
    quint64 frames = 0;
    quint64 malformed = 0;
    quint64 duplicates = 0;
    quint64 sequenceJumps = 0;
    quint64 oversized = 0;
    int lastOversizedBytes = 0;
    quint64 submitted = 0;
    quint64 refused = 0;
    QString lastError;
    QString stoppedReason;
};

// 与串口及会话同线程，二者的寿命覆盖本对象。接收只更新本机读数，须显式启用才投递新样本。
class ControllerRelay final : public QObject {
public:
    using Clock = ControllerPort::Clock;
    ControllerRelay(ControllerPort &port, ClientSession &session);
    ~ControllerRelay() override;

    // 每次打开按所选标记和有效帧超时重新计数。未指定标记时先只读识别。
    void reset(std::optional<protocol::BoardLinkMarkers> markers, std::chrono::milliseconds timeout);
    void receive(QByteArrayView bytes, Clock::time_point capturedAt);
    void refresh();

    // 空串表示当前可以尝试，真正启用时重新核对。停止不关闭串口，也不会补发。
    QString blockedReason() const;
    QString start();
    void stop();
    bool forwarding() const;
    bool fresh() const;
    const ControllerReading &reading() const { return reading_; }
    std::optional<protocol::BoardLinkMarkers> markers() const { return parser_.markers(); }

private:
    void invalidateFrame();
    void submit(const QByteArray &data);

    ControllerPort &port_;
    ClientSession &session_;
    HeavyControlInput &input_;
    protocol::BoardLinkParser parser_;
    ControllerReading reading_;
    std::chrono::milliseconds timeout_{0};
    std::optional<Clock::time_point> lastRead_;
    std::optional<Clock::time_point> lastFrame_;
    std::optional<Clock::time_point> enabledAt_;
};

} // namespace rm27::application
