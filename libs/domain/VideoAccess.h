#pragma once

#include "OperatorSeat.h"
#include "RunMode.h"

namespace rm27::domain {

// 重装、指挥按单席是否接入主图源选择监听。开关不授予任何控制权限。
inline bool hasOptionalVideo(OperatorSeat seat)
{
    return seat == OperatorSeat::Heavy || seat == OperatorSeat::Commander;
}

// 兼容原配置调用方，旧开关与 video.enabled 使用同一席位范围。
inline bool canPreviewSimulation(OperatorSeat seat)
{
    return hasOptionalVideo(seat);
}

// 步兵始终接收主图传。内置预览、配置错误及未选席位不占用 UDP 端口。
inline bool receivesVideo(OperatorSeat seat, std::optional<RunMode> mode, bool operatorVideoEnabled)
{
    if (!mode || *mode == RunMode::Preview) {
        return false;
    }
    return seat == OperatorSeat::Infantry || (operatorVideoEnabled && hasOptionalVideo(seat));
}

} // namespace rm27::domain
