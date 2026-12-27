#pragma once

#include <QByteArray>
#include <QString>
#include <QThread>
#include <atomic>
#include <functional>
#include <memory>

namespace rm27::video {

struct DecodedVideoFrame {
    int index;
    int width;
    int height;
    QByteArray pixels; // 持有紧排的 8 位 Y、U、V 平面，采样为 4:2:0。
};

struct HevcDecodeResult {
    int frames = 0;
    bool stopped = false;
    QString error;
    QString diagnostic; // FFmpeg 错误输出的末段，含可恢复的错误。
};

class HevcFileDecoder {
public:
    using FrameHandler = std::function<void(DecodedVideoFrame)>;
    ~HevcFileDecoder();

    // 所有者线程负责启动、等待和析构。未回收上次任务或回调为空时返回 false。
    // 路径和解码错误由 waitForFinished 返回。解码线程同步回调，可按值保留画面。
    bool start(const QString &file, FrameHandler onFrame);
    void requestStop(); // 可跨线程调用，包括在 onFrame 中停止。
    HevcDecodeResult waitForFinished();

private:
    std::unique_ptr<QThread> worker_;
    std::atomic_bool stopRequested_{false};
    HevcDecodeResult result_;
};

} // namespace rm27::video
