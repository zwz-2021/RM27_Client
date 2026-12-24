#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.21 uplink. Raw request fields carry neither authorization nor a result.
struct AssemblyCommand {
    std::optional<std::uint32_t> operation;
    std::optional<std::uint32_t> difficulty;
};

} // namespace rm27::domain
