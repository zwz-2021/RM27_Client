#pragma once

#include <QString>

namespace rm27::presentation {

// 无可显示读数时的占位。实收的零值仍按该字段的格式显示。
inline const QString missing = QStringLiteral("—");

} // namespace rm27::presentation
