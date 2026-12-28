#pragma once

#include "domain/PositionAccess.h"

#include <array>
#include <cstddef>

namespace rm27::transport::mqtt {

// 最新值允许覆盖。有序消息不能跳过中间的身份、局次或事件。
// Valid 表示先解码再入队，避免坏包挤掉有效数据。字节块另按最近若干份保留。
enum class Storage { Latest, LatestValid, Ordered, OrderedValid, RecentBlocks };

struct ReceiveTopic {
    const char *name;
    Storage storage = Storage::Latest;
    std::size_t capacity = 1;
    const char *queueLabel = nullptr;
    bool (*fieldAccess)(domain::OperatorSeat, int) = nullptr;
    bool affectsControl = false; // 身份和阶段，影响所有操作
    bool affectsCommand = false; // 离散操作的条件或反馈，不能阻断连续控制

    bool decodeBeforeQueue() const
    {
        return storage == Storage::LatestValid || storage == Storage::OrderedValid
            || storage == Storage::RecentBlocks;
    }
};

// 订阅资格来自领域层。下列容量只限制本机暂存量，不代表协议频率。
inline constexpr std::array<ReceiveTopic, 23> topics{{
    {"GameStatus", Storage::Ordered, 32, "比赛状态", nullptr, true},
    {"GlobalUnitStatus", Storage::Latest, 1, nullptr, nullptr, false, true},
    {"GlobalLogisticsStatus", Storage::LatestValid, 1, nullptr, nullptr, false, true},
    {"RobotStaticStatus", Storage::Ordered, 8, "静态身份", nullptr, true},
    {"RobotDynamicStatus", Storage::LatestValid, 1, nullptr, nullptr, false, true},
    {"RobotModuleStatus"},
    {"RobotInjuryStat", Storage::Ordered, 8, "受伤统计"},
    {"RobotRespawnStatus", Storage::Ordered, 8, "复活状态", nullptr, false, true},
    {"GlobalSpecialMechanism", Storage::Ordered, 8, "全局特殊机制"},
    {"Event", Storage::Ordered, 32, "比赛事件", nullptr, false, true},
    {"RobotPosition", Storage::OrderedValid, 8, "位置", domain::receivesPosition},
    {"RobotPathPlanInfo", Storage::OrderedValid, 32, "路径", domain::receivesPathPlan},
    {"MapClickInfo", Storage::OrderedValid, 32, "地图标记", domain::receivesMapClick, false, true},
    {"RadarInfoToClient", Storage::OrderedValid, 32, "雷达", domain::receivesRadar},
    {"RuneStatusSync", Storage::OrderedValid, 8, "能量机关", domain::receivesRuneStatus},
    {"RobotPerformanceSelectionSync", Storage::OrderedValid, 8, "性能选择",
        domain::receivesPerformanceSelection, false, true},
    {"TechCoreMotionStateSync", Storage::OrderedValid, 8, "科技核心运动状态",
        domain::receivesTechCoreMotionState, false, true},
    {"SentryStatusSync", Storage::OrderedValid, 8, "哨兵姿态", domain::receivesSentryStatus, false, true},
    {"SentryCtrlResult", Storage::OrderedValid, 32, "哨兵干预结果", domain::receivesSentryCtrlResult, false, true},
    {"DartSelectTargetStatusSync", Storage::OrderedValid, 8, "飞镖状态", domain::receivesDartStatus, false, true},
    {"Buff", Storage::OrderedValid, 32, "增益", nullptr, false, true},
    {"PenaltyInfo", Storage::OrderedValid, 32, "判罚"},
    {"CustomByteBlock", Storage::RecentBlocks, 16, "自定义下行"},
}};

} // namespace rm27::transport::mqtt
