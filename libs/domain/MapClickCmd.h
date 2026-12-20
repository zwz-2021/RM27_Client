#pragma once

#include <cstdint>
#include <optional>
#include <string>

namespace rm27::domain {

// §2.2.18 terminal request. Keep it out of the downlink BasicMessage variant.
// Presence and raw codes describe the wire, independent of send permission.
struct MapClickCmd {
    static constexpr int recipientBytes = 7;
    std::optional<std::uint32_t> is_send_all;
    std::optional<std::string> robot_id; // Seven raw bytes including trailing zeroes.
    std::optional<std::uint32_t> mode, enemy_id, ascii, type;
    std::optional<float> map_x, map_y; // Field metres, before display rotation.
};

} // namespace rm27::domain
