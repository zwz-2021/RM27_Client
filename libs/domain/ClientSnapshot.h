#pragma once

#include <cstdint>

namespace rm27::domain {

// 仅内置预览按本次启动计数。外部 MQTT 会话不生成演示心跳。
struct ClientSnapshot {
    std::uint64_t sequence = 0;
    int elapsedSeconds = 0;
};

} // namespace rm27::domain
