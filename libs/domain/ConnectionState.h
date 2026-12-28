#pragma once

namespace rm27::domain {

// MQTT 收齐订阅回执且至少一个主题获准后进入 Connected。RetryWaiting 保持活动，Unavailable 则结束本次启动。
enum class ConnectionState {
    Disconnected, Connecting, Subscribing, Connected, RetryWaiting, Unavailable
};

} // namespace rm27::domain
