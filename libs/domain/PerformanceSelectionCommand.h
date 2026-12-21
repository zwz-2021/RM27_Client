#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.23 uplink. An absent selection differs from an explicit automatic mode.
struct RobotPerformanceSelectionCommand {
    std::optional<std::uint32_t> shooter, chassis, sentry_control;
};

} // namespace rm27::domain
