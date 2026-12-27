#pragma once

namespace rm27::domain {

// RM27 §4.1 与 P-004。红蓝双方共用以米为单位的场地，边界点在场内。
inline constexpr double fieldWidthMetres = 28.0;
inline constexpr double fieldHeightMetres = 15.0;

inline constexpr bool insideFieldMetres(double xMetres, double yMetres)
{
    return xMetres >= 0 && xMetres <= fieldWidthMetres
        && yMetres >= 0 && yMetres <= fieldHeightMetres;
}

} // namespace rm27::domain
