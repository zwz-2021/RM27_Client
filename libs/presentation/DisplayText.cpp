#include "DisplayText.h"

#include <array>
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

QString killerIdText(std::optional<std::uint32_t> id)
{
    return id == 0 ? QStringLiteral("未检测到（0）") : number(id);
}

QString reportedName(const std::optional<std::uint32_t> &value, const QStringList &names)
{
    return value ? enumeration(value, names) : QStringLiteral("未提供");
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

QString assemblyResultDescription(domain::AssemblyResult result)
{
    static const std::array<QString, 9> descriptions{
        QStringLiteral("成功"), QStringLiteral("拔出"), QStringLiteral("超时"),
        QStringLiteral("离开装配区过久"), QStringLiteral("重装战亡"), QStringLiteral("四级难度未满足完成协作时限"),
        QStringLiteral("主动退出"), QStringLiteral("完成装配但结算时未检测到有能量单元"),
        QStringLiteral("缓冲期到期，装配流程强制结束")};
    return descriptions.at(static_cast<std::size_t>(result));
}

const QStringList &dartTargetLabels()
{
    static const QStringList targets{
        QStringLiteral("未知值 0"), QStringLiteral("前哨站"), QStringLiteral("基地固定目标"),
        QStringLiteral("基地随机固定目标"), QStringLiteral("基地随机移动目标"), QStringLiteral("基地末端移动目标")};
    return targets;
}

} // namespace rm27::presentation
