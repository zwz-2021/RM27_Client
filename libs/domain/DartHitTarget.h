#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// 通信事件 9、§2.2.29 请求和 §2.2.30 同步共用同一组目标编号。
enum class DartHitTarget {
    Outpost = 1,
    BaseFixed = 2,
    BaseRandomFixed = 3,
    BaseRandomMoving = 4,
    BaseEndMoving = 5
};

// 判读失败返回空，原始同步仍保留未知编号，避免把非法目标当成前哨站或基地。
constexpr std::optional<DartHitTarget> dartTarget(std::optional<std::uint32_t> id)
{
    if (!id || *id < static_cast<std::uint32_t>(DartHitTarget::Outpost)
        || *id > static_cast<std::uint32_t>(DartHitTarget::BaseEndMoving)) {
        return std::nullopt;
    }
    return static_cast<DartHitTarget>(*id);
}

} // namespace rm27::domain
