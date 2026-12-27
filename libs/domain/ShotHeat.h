#pragma once

#include <cstdint>

namespace rm27::domain {

// §5.1.3 仅比较实收热量与上限。回落到上限以下并不表示发射机构已解锁。
struct ShotHeat {
    float current;       // RobotDynamicStatus.current_heat，保留小数和超限值
    std::uint32_t limit; // RobotStaticStatus.max_heat

    enum class Relation { Unknown, Zero, PositiveWithinLimit, AboveLimit };

    Relation relation() const
    {
        if (limit == 0 || current < 0.0f) {
            return Relation::Unknown;
        }
        if (current == 0.0f) {
            return Relation::Zero;
        }
        // float 无法精确表示所有 uint32 上限。先扩展两边，避免大整数比较时被舍入。
        const bool aboveLimit = static_cast<double>(current) > static_cast<double>(limit);
        return aboveLimit ? Relation::AboveLimit : Relation::PositiveWithinLimit;
    }
};

} // namespace rm27::domain
