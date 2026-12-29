#pragma once

#include <QByteArray>
#include <QByteArrayView>

#include <optional>

namespace rm27::protocol {

struct BoardLinkMarkers {
    quint8 header;
    quint8 tail;
};

// 一次读取可能拼出多帧。统计每一帧，只保留最后一份可用输入，绝不积压控制指令。
struct BoardLinkBatch {
    QByteArray data;
    quint8 sequence = 0;
    int accepted = 0;
    int malformed = 0;
    int duplicates = 0;
    int sequenceJumps = 0;
    int oversized = 0;
    int lastOversizedBytes = 0;
};

// 单个已打开的串口独占，按顺序喂入任意分段。空标记时只从连续实收推断，不能据此授权。
class BoardLinkParser final {
public:
    static constexpr int identificationFrames = 4;
    explicit BoardLinkParser(std::optional<BoardLinkMarkers> markers = {});
    BoardLinkBatch feed(QByteArrayView bytes);

    std::optional<BoardLinkMarkers> markers() const { return markers_; }

    // 启用转发、超时或会话失效时切断半帧，保留本次打开时核对的帧头尾。
    void discardPartial();
    void resetSequence();

private:
    bool identifyMarkers();
    void accept(QByteArrayView frame, BoardLinkBatch &batch);

    QByteArray buffer_;
    std::optional<BoardLinkMarkers> markers_;
    std::optional<quint8> previousSequence_;
};

} // namespace rm27::protocol
