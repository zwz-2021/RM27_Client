#pragma once

#include "OperatorSeat.h"

#include <array>
#include <cstddef>
#include <string_view>

namespace rm27::domain {

// 本机允许的业务种类。普通键鼠、步兵性能选择和机关激活由官方侧负责。
enum class Operation {
    CustomControl, Assembly, Exchange17mm, Exchange42mm,
    ConfirmRespawn, ImmediateRespawn, RemoteAmmo17mm, RemoteAmmo42mm, RemoteHeal,
    MapClick, SentryMode, SentryControl, DartTarget, DartGate, DartLaunch,
    Count
};

struct OperationSpec {
    Operation action;
    OperatorSeat seat;
    const char *key;
    const char *title;
    // 登记配置不等于知道如何发送。确认协议及接通入口后再移除对应缺口。
    const char *protocolGap = nullptr;
};

inline constexpr std::size_t operationCount = static_cast<std::size_t>(Operation::Count);
inline constexpr std::array<OperationSpec, operationCount> operationSpecs{{
    {Operation::CustomControl, OperatorSeat::Heavy, "customControl", "重装控制器"},
    {Operation::Assembly, OperatorSeat::Heavy, "assembly", "装配",
        "待确认操作 0 的含义、难度编号和确认或取消时的填法"},
    {Operation::Exchange17mm, OperatorSeat::Heavy, "exchange17mm", "17 mm 普通兑换"},
    {Operation::Exchange42mm, OperatorSeat::Heavy, "exchange42mm", "42 mm 普通兑换"},
    {Operation::ConfirmRespawn, OperatorSeat::Heavy, "confirmRespawn", "确认免费复活"},
    {Operation::ImmediateRespawn, OperatorSeat::Heavy, "immediateRespawn", "付费立即复活"},
    {Operation::RemoteAmmo17mm, OperatorSeat::Heavy, "remoteAmmo17mm", "17 mm 远程补弹"},
    {Operation::RemoteAmmo42mm, OperatorSeat::Heavy, "remoteAmmo42mm", "42 mm 远程补弹"},
    {Operation::RemoteHeal, OperatorSeat::Heavy, "remoteHeal", "远程回血"},
    {Operation::MapClick, OperatorSeat::Commander, "mapClick", "大地图指挥标记"},
    {Operation::SentryMode, OperatorSeat::Commander, "sentryMode", "哨兵控制方式",
        "待确认发送席位、选择字段组合和生效反馈"},
    {Operation::SentryControl, OperatorSeat::Commander, "sentryControl", "哨兵干预"},
    {Operation::DartTarget, OperatorSeat::Commander, "dartTarget", "选择飞镖目标"},
    {Operation::DartGate, OperatorSeat::Commander, "dartGate", "飞镖闸门"},
    {Operation::DartLaunch, OperatorSeat::Commander, "dartLaunch", "飞镖发射确认"},
}};

static_assert([] {
    for (std::size_t index = 0; index < operationCount; ++index) {
        if (static_cast<std::size_t>(operationSpecs[index].action) != index) {
            return false;
        }
    }
    return true;
}(), "操作清单顺序必须与 Operation 对齐");

inline const OperationSpec *operationForKey(std::string_view key)
{
    for (const auto &spec : operationSpecs) {
        if (key == spec.key) {
            return &spec;
        }
    }
    return nullptr;
}

inline const OperationSpec *operationSpec(Operation action)
{
    const auto index = static_cast<std::size_t>(action);
    if (index >= operationSpecs.size() || operationSpecs[index].action != action) {
        return nullptr;
    }
    return &operationSpecs[index];
}

// 记录现场已确认的清单，不代替官方授权。连接模式与地址不会赋权。
// 一份清单只绑定一个接入编号。会话还要逐次复核身份、时效、阶段与操作条件。
class OperationGrants {
public:
    bool operator==(const OperationGrants &other) const
    {
        return robotId_ == other.robotId_ && enabled_ == other.enabled_;
    }

    bool record(Operation action, OperatorSeat seat, int robotId)
    {
        const auto *spec = operationSpec(action);
        if (!spec || spec->seat != seat || !isOperatorSeat(seat, robotId)
            || (robotId_ != 0 && robotId_ != robotId)) {
            return false;
        }
        robotId_ = robotId;
        enabled_[static_cast<std::size_t>(action)] = true;
        return true;
    }

    bool allows(Operation action, OperatorSeat seat, int robotId) const
    {
        const auto *spec = operationSpec(action);
        return spec && spec->seat == seat && isOperatorSeat(seat, robotId)
            && robotId_ == robotId && enabled_[static_cast<std::size_t>(action)];
    }

private:
    int robotId_ = 0;
    std::array<bool, operationCount> enabled_{};
};

} // namespace rm27::domain
