#pragma once

#include "domain/BasicState.h"
#include "domain/RobotIdentity.h"

#include <QString>
#include <QStringList>

#include <optional>
#include <type_traits>

namespace rm27::presentation {

// 无可显示读数时的占位。实收的零值仍按该字段的格式显示。
inline const QString missing = QStringLiteral("—");

// 配置候选和实收身份共用角色名，未知编号不填默认角色。
QString roleName(std::optional<domain::RobotRole> role);
// 击杀者编号显式零代表未检测到，区别于报文缺少编号。
QString killerIdText(std::optional<std::uint32_t> id);

// 枚举按报文编号直接查表，越界值保留原编号，不能回落到第一个选项。
QString enumeration(const std::optional<std::uint32_t> &value, const QStringList &names,
                    std::uint32_t firstCode = 0);
// 有效同步中省略的字段显示“未提供”。未收到同步或已过期时使用整条读数的占位。
QString reportedName(const std::optional<std::uint32_t> &value, const QStringList &names);
QString float32Text(const std::optional<float> &value, bool preserveSignedZero = false);

// RobotStaticStatus 的连接、上场和存活字段各有自己的零值含义。
inline const QStringList robotConnectionNames{QStringLiteral("未连接"), QStringLiteral("已连接")};
inline const QStringList robotFieldNames{QStringLiteral("已上场"), QStringLiteral("未上场")};
inline const QStringList robotLifeNames{QStringLiteral("未知"), QStringLiteral("存活"), QStringLiteral("战亡")};
inline const QStringList shooterNames{QStringLiteral("未知值 0"), QStringLiteral("冷却优先"), QStringLiteral("爆发优先")};
inline const QStringList chassisNames{QStringLiteral("未知值 0"), QStringLiteral("血量优先"), QStringLiteral("功率优先")};

template<class T>
QString number(const std::optional<T> &value)
{
    if (!value) {
        return missing;
    }
    if constexpr (std::is_same_v<T, bool>) {
        return *value ? QStringLiteral("是") : QStringLiteral("否");
    } else if constexpr (std::is_floating_point_v<T>) {
        return QString::number(*value, 'g', 9);
    } else if constexpr (std::is_signed_v<T>) {
        return QString::number(static_cast<qlonglong>(*value));
    } else {
        return QString::number(static_cast<qulonglong>(*value));
    }
}

// UI 使用会话已标记的新鲜度。返回指针只供本次同步展示，操作前提由会话另行实时复核。
template<class T>
QString status(const domain::BasicSample<T> &sample)
{
    if (!sample.value) {
        return QStringLiteral("未收到");
    }
    return sample.stale ? QStringLiteral("已过期") : QStringLiteral("已收到");
}

template<class T>
const T *fresh(const domain::BasicSample<T> &sample)
{
    return sample.value && !sample.stale ? &*sample.value : nullptr;
}

template<class T>
QString robotSampleStatus(const domain::BasicState &state, const domain::BasicSample<T> &sample)
{
    if (!sample.stale && !fresh(state.robotStatic)) {
        return QStringLiteral("等待本机器人身份");
    }
    return status(sample);
}

template<class T>
QString unavailable(const domain::BasicSample<T> &sample)
{
    return sample.stale ? QStringLiteral("数据已过期，等待新的报文。")
                        : QStringLiteral("尚未收到本会话的数据。缺失值显示为 —。");
}

// 仅传入协议已解释的装配结果。目标列表按原编号查找，索引 0 为未定义值提示。
QString assemblyResultDescription(domain::AssemblyResult result);
const QStringList &dartTargetLabels();

} // namespace rm27::presentation
