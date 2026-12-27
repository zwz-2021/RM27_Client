#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.23 上行。与同步报文布局相同，方向由主题区分。省略字段不代表选择默认项。
struct RobotPerformanceSelectionCommand {
    std::optional<std::uint32_t> shooter;        // 1 冷却优先，2 爆发优先
    std::optional<std::uint32_t> chassis;        // 1 血量优先，2 功率优先
    std::optional<std::uint32_t> sentry_control; // 0 自动，1 半自动
};

} // namespace rm27::domain
