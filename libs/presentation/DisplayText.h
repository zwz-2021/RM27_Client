#pragma once

#include "domain/RobotIdentity.h"

#include <QString>
#include <optional>

namespace rm27::presentation {

// 无可显示读数时的占位。实收的零值仍按该字段的格式显示。
inline const QString missing = QStringLiteral("—");

// 配置候选和实收身份共用角色名，未知编号不填默认角色。
QString roleName(std::optional<domain::RobotRole> role);

} // namespace rm27::presentation
