#include "ClientViewModel.h"

#include "DisplayText.h"
#include "domain/ModuleApplicability.h"

#include <array>

namespace rm27::presentation {

namespace {

struct ModuleField {
    const char *name;
    const char *label;
    domain::ModuleMember member;
};

using Data = domain::RobotModuleData;
constexpr std::array<ModuleField, 11> moduleFields{{
    {"power_manager", "电源管理", &Data::power_manager},
    {"rfid", "RFID / 场地交互", &Data::rfid},
    {"light_strip", "灯条", &Data::light_strip},
    {"small_shooter", "17mm 测速", &Data::small_shooter},
    {"big_shooter", "42mm 测速", &Data::big_shooter},
    {"uwb", "定位", &Data::uwb},
    {"armor", "装甲模块（整体）", &Data::armor},
    {"video_transmission", "图传模块", &Data::video_transmission},
    {"capacitor", "电容", &Data::capacitor},
    {"main_controller", "主控", &Data::main_controller},
    {"modular_42mm", "模块化 42mm 安装权限", &Data::modular_42mm}
}};

std::optional<domain::RobotRole> matchingRole(const application::ClientSession &session)
{
    const auto *identity = fresh(session.basicState().robotStatic);
    if (!identity || identity->robot_id != static_cast<std::uint32_t>(session.robotId())) {
        return std::nullopt;
    }
    // 只让匹配的报文编号决定适用性。缺号时不能单看 robot_type。
    const auto robot = identity->identity();
    return robot ? std::optional{robot->role} : std::nullopt;
}

struct ModuleDisplay {
    QString state;
    QString text;
};

ModuleDisplay describeModule(std::optional<bool> applicable, std::optional<std::uint32_t> value,
                             bool stale, bool permission)
{
    if (!applicable) {
        return {"waiting_identity", QStringLiteral("等待本机器人身份")};
    }
    if (!*applicable) {
        auto text = QStringLiteral("不适用");
        if (value && !stale) {
            text += QStringLiteral("（收到原值 %1）").arg(*value);
        }
        return {"not_applicable", text};
    }
    if (stale) {
        return {"stale", QStringLiteral("数据已过期")};
    }
    if (!value) {
        return {"missing", QStringLiteral("未收到")};
    }
    // §2.2.12 第 11 字段为安装权限。零表示无权限，与普通模块离线不同。
    if (permission) {
        if (*value) {
            return {"permission_granted", QStringLiteral("拥有安装权限（1）")};
        }
        return {"permission_denied", QStringLiteral("未拥有安装权限（0）")};
    }
    static const std::array<ModuleDisplay, 3> states{{
        {"offline", QStringLiteral("离线（0）")},
        {"online", QStringLiteral("在线（1）")},
        {"installation_invalid", QStringLiteral("安装不规范，视为离线（2）")}
    }};
    return states.at(*value);
}

} // namespace

QString ClientViewModel::moduleStatusText() const
{
    return status(session_.basicState().robotModule);
}

QString ClientViewModel::moduleSummary() const
{
    return QStringLiteral("装甲为协议提供的整体模块状态，不代表四块装甲分别在线。\n"
                          "42mm 安装权限独立于测速模块状态；不适用项不计作离线故障。");
}

QVariantList ClientViewModel::buildModuleRows() const
{
    const auto &sample = session_.basicState().robotModule;
    const auto role = matchingRole(session_);
    QVariantList rows;
    for (const auto &field : moduleFields) {
        const auto value = sample.value ? (*sample.value).*field.member : std::nullopt;
        const auto applicable = domain::moduleApplicable(role, field.member);
        const auto display = describeModule(applicable, value, sample.stale, field.member == &Data::modular_42mm);
        rows.append(QVariantMap{
            {"field", QString::fromLatin1(field.name)},
            {"label", QString::fromUtf8(field.label)},
            {"state", display.state},
            {"text", display.text},
            {"applicable", applicable ? QVariant(*applicable) : QVariant()},
            {"value", value ? QVariant::fromValue(*value) : QVariant()}
        });
    }
    return rows;
}

} // namespace rm27::presentation
