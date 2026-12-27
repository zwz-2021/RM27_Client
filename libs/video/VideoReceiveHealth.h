#pragma once

#include <QString>

namespace rm27::video {

// 本地诊断时效。UDP、组帧、输入、解码和控件分别计时，不能用累计帧数代替。
inline constexpr qint64 VideoFreshnessMs = 1000;
enum class VideoReceiveState { Stopped, Waiting, Playing, Stale, Error };

// 只计新画面首次交给当前控件的时刻，物理屏幕刷新另行核对。
enum class VideoDeliveryState { Detached, Waiting, Fresh, Stale };

struct VideoReceiveHealth {
    VideoReceiveState state = VideoReceiveState::Stopped;
    bool waitingForPicture = false;
    QString error;
    VideoDeliveryState delivery = VideoDeliveryState::Detached;
};

} // namespace rm27::video
