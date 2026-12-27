#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.1 按协议位序排列，与操作系统虚拟键码无关。
enum class ControlKey : unsigned {
    W, S, A, D, Shift, Ctrl, Q, E, R, F, G, Z, X, C, V, B
};

constexpr std::uint32_t keyMask(ControlKey key)
{
    const auto bit = static_cast<unsigned>(key);
    return bit <= static_cast<unsigned>(ControlKey::B) ? 1u << bit : 0u;
}

struct KeyboardMouseControl {
    static constexpr std::uint32_t allowedKeys = (keyMask(ControlKey::B) << 1) - 1;

    // 负值依次表示向左、向下和滚轮向后。协议没有给速度单位，不做屏幕坐标换算。
    std::optional<std::int32_t> mouseX;
    std::optional<std::int32_t> mouseY;
    std::optional<std::int32_t> wheel;
    std::optional<bool> leftDown;
    std::optional<bool> rightDown;
    std::optional<std::uint32_t> keys;
    std::optional<bool> middleDown;
};

} // namespace rm27::domain
