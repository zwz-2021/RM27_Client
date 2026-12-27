#include "BasicData.h"
#include "FieldBounds.h"

#include <cmath>

namespace rm27::domain {

bool RobotPosition::hasFiniteValues() const
{
    for (auto v : {x, y, z, yaw})
        if (v && !std::isfinite(*v)) return false;
    return true;
}

bool RobotPosition::outsideField() const
{
    return (x && (*x < 0 || *x > fieldWidthMetres))
        || (y && (*y < 0 || *y > fieldHeightMetres));
}

} // namespace rm27::domain
