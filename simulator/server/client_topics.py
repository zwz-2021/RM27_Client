"""RM27 模拟端的可测试范围。与 libs/transport/MqttTopics.h 和席位许可表核对。"""

from .roster import COMMANDER_IDS, HEAVY_IDS, INFANTRY_IDS

# 键使用线上 Topic。共用项与各席增量用于实际分发、网页定位以及订阅拒绝测试。
COMMON_REPORTS = (
    "GameStatus", "GlobalUnitStatus", "GlobalLogisticsStatus", "GlobalSpecialMechanism",
    "RobotStaticStatus", "RobotDynamicStatus", "RobotModuleStatus", "RobotInjuryStat",
    "RobotRespawnStatus", "Event", "Buff", "PenaltyInfo", "CustomByteBlock", "RobotPosition",
)
INFANTRY_REPORTS = (
    "RobotPathPlanInfo", "RadarInfoToClient", "RuneStatusSync",
    "RobotPerformanceSelectionSync", "MapClickInfo",
)
COMMANDER_REPORTS = (
    "RobotPerformanceSelectionSync", "MapClickInfo", "SentryStatusSync",
    "SentryCtrlResult", "DartSelectTargetStatusSync",
)
HEAVY_REPORTS = ("TechCoreMotionStateSync",)
REPORTS = tuple(dict.fromkeys(COMMON_REPORTS + HEAVY_REPORTS + INFANTRY_REPORTS + COMMANDER_REPORTS))

# 两类独立协议上行 KeyboardMouseControl / RuneActivateCommand 不授予任何产品席位。
HEAVY_REQUESTS = ("CustomControl", "CommonCommand", "AssemblyCommand")
COMMANDER_REQUESTS = ("MapClickCmd", "RobotPerformanceSelectionCommand", "SentryCtrlCommand", "DartCommand")
REQUESTS = HEAVY_REQUESTS + COMMANDER_REQUESTS


def client_reports(robot_id: int) -> tuple[str, ...]:
    if robot_id in HEAVY_IDS:
        return COMMON_REPORTS + HEAVY_REPORTS
    if robot_id in INFANTRY_IDS:
        return COMMON_REPORTS + INFANTRY_REPORTS
    if robot_id in COMMANDER_IDS:
        return COMMON_REPORTS + COMMANDER_REPORTS
    return ()


def client_requests(robot_id: int) -> tuple[str, ...]:
    if robot_id in HEAVY_IDS:
        return HEAVY_REQUESTS
    if robot_id in COMMANDER_IDS:
        return COMMANDER_REQUESTS
    return ()
