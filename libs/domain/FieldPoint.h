#pragma once

#include "FieldBounds.h"

namespace rm27::domain {

// P-004 场地坐标单位为米，和观察席位无关。
struct FieldPoint {
    double xMetres;
    double yMetres;

    bool insideField() const
    {
        return insideFieldMetres(xMetres, yMetres);
    }
};

} // namespace rm27::domain
