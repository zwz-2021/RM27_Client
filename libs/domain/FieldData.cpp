#include "FieldData.h"

#include <cmath>

namespace rm27::domain {

bool RobotPosition::hasFiniteValues() const
{
    const auto finiteIfPresent = [](const std::optional<float> &value) {
        return !value || std::isfinite(*value);
    };
    return finiteIfPresent(x) && finiteIfPresent(y) && finiteIfPresent(z) && finiteIfPresent(yaw);
}

bool RobotPosition::outsideField() const
{
    // 单轴越界也能诊断。缺失值留给调用方判断，不能补成原点。
    return (x && (*x < 0 || *x > fieldWidthMetres))
        || (y && (*y < 0 || *y > fieldHeightMetres));
}

} // namespace rm27::domain
