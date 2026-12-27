#include "DisplayText.h"

#include <charconv>

namespace rm27::presentation {

QString roleName(std::optional<domain::RobotRole> role)
{
    if (!role) {
        return QStringLiteral("未知角色");
    }
    switch (*role) {
    case domain::RobotRole::Heavy: return QStringLiteral("重装");
    case domain::RobotRole::Reserved: return QStringLiteral("保留编号");
    case domain::RobotRole::Infantry: return QStringLiteral("步兵");
    case domain::RobotRole::Aerial: return QStringLiteral("空中");
    case domain::RobotRole::Sentry: return QStringLiteral("哨兵");
    case domain::RobotRole::Dart: return QStringLiteral("飞镖");
    case domain::RobotRole::Radar: return QStringLiteral("雷达");
    case domain::RobotRole::Base: return QStringLiteral("基地");
    case domain::RobotRole::Outpost: return QStringLiteral("前哨站");
    }
    return QStringLiteral("未知角色");
}

QString enumeration(const std::optional<std::uint32_t> &value, const QStringList &names,
                    std::uint32_t firstCode)
{
    if (!value) {
        return missing;
    }
    if (*value < firstCode || *value - firstCode >= static_cast<std::uint32_t>(names.size())) {
        return QStringLiteral("未知值 %1").arg(*value);
    }
    return names.at(static_cast<qsizetype>(*value - firstCode));
}

QString float32Text(const std::optional<float> &value, bool preserveSignedZero)
{
    if (!value) {
        return missing;
    }
    if (*value == 0 && !preserveSignedZero) {
        return QStringLiteral("0");
    }
    // 输出能还原该单精度值的最短小数，避免提升到 double 后多出尾数。
    char buffer[32];
    const auto result = std::to_chars(buffer, buffer + sizeof buffer, *value, std::chars_format::general);
    if (result.ec != std::errc{}) {
        return number(value);
    }
    return QString::fromLatin1(buffer, result.ptr - buffer);
}

} // namespace rm27::presentation
