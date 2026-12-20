#pragma once

namespace rm27::domain {

// RM27 §4.1 and P-004. Both teams use these field coordinates in metres.
inline constexpr double fieldWidthMetres = 28.0;
inline constexpr double fieldHeightMetres = 15.0;

inline constexpr bool insideFieldMetres(double x, double y)
{
    return x >= 0 && x <= fieldWidthMetres && y >= 0 && y <= fieldHeightMetres;
}

} // namespace rm27::domain
