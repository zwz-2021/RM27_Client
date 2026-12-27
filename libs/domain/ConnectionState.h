#pragma once

namespace rm27::domain {

// MQTT 只有全部订阅确认后才进入 Connected。RetryWaiting 保持活动，Unavailable 则结束本次启动。
enum class ConnectionState {
    Disconnected, Connecting, Subscribing, Connected, RetryWaiting, Unavailable
};

} // namespace rm27::domain
