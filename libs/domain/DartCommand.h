#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.29 uplink. Missing confirmation and explicit false have distinct bytes.
struct DartCommand {
    std::optional<std::uint32_t> target_id;
    std::optional<bool> open, launch_confirm;
};

} // namespace rm27::domain
