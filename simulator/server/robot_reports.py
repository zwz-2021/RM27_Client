# SPDX-License-Identifier: MIT
"""模拟器机器人快照转 RM27 静态、动态与模块状态。"""

from ..protocol import rm27_base_pb2 as pb


def _copy_present_fields(report, source: dict, names) -> None:
    # 省略字段保留未提供的含义，显式 0、False 也要写入协议。
    for name in names:
        if name in source:
            setattr(report, name, source[name])


STATIC_DEFAULTS = {
    "connection_state": 1,
    "field_state": 0,
    "alive_state": 1,
    "performance_system_shooter": 1,
    "performance_system_chassis": 1,
    "level": 1,
}
STATIC_LIMITS = (
    "max_health", "max_heat", "heat_cooldown_rate", "max_power",
    "max_buffer_energy", "max_chassis_energy",
)


def static_status(source: dict, current_robot_id: int) -> pb.RobotStaticStatus:
    """功率单位为 W，缓冲能量为 J，冷却速度按每秒计。未提供的上限不填零。"""
    report = pb.RobotStaticStatus()
    for key, default in STATIC_DEFAULTS.items():
        setattr(report, key, max(0, int(source.get(key, default))))
    report.robot_id = max(1, int(source.get("robot_id", current_robot_id or 1)))
    # P-003 沿用 RM26 静态类型约定，去掉蓝方的百位偏移。
    report.robot_type = int(source.get("robot_type", report.robot_id % 100))
    _copy_present_fields(report, source, STATIC_LIMITS)
    return report


DYNAMIC_READINGS = (
    "current_health", "last_projectile_fire_rate", "current_buffer_energy",
    "current_experience", "experience_for_upgrade", "total_projectiles_fired",
    "remaining_ammo", "is_out_of_combat", "out_of_combat_countdown",
    "can_remote_heal", "can_remote_ammo",
)


def dynamic_status(source: dict) -> pb.RobotDynamicStatus:
    """§2.2.11 第 4 字段为保留位，不能写入旧版底盘能量。"""
    report = pb.RobotDynamicStatus(reserved=0)
    report.current_heat = max(0.0, float(source.get("current_heat", 0.0)))
    _copy_present_fields(report, source, DYNAMIC_READINGS)
    return report


def module_status(source: dict, state_manager) -> pb.RobotModuleStatus:
    """发送边界与控制台使用同一字段表和取值范围。"""
    report = pb.RobotModuleStatus()
    for name in state_manager.MODULE_STATUS_FIELDS:
        value = source.get(name)
        if value is not None:
            setattr(report, name, state_manager.check_module_value(name, value))
    return report
