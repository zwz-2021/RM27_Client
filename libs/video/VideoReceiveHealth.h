#pragma once

#include <QString>

namespace rm27::video {

// Owner-thread view of actual local decoder output. No display text is parsed
// to determine readiness, and historical decoded-frame counters are not used.
enum class VideoReceiveState { Stopped, Waiting, Playing, Stale, Error };

struct VideoReceiveHealth {
    VideoReceiveState state = VideoReceiveState::Stopped;
    bool waitingForPicture = false;
    QString error;
};

} // namespace rm27::video
