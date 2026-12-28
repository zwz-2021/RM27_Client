# SPDX-License-Identifier: MIT
"""模拟器机器人快照转 RM27 静态、动态与模块状态。"""

from ..protocol import rm27_base_pb2 as pb
from .robot_readings import DYNAMIC_FLAGS, DYNAMIC_INTEGERS


def _copy_present_fields(report, source: dict, names) -> None:
    # 省略字段保留未提供的含义，显式 0、False 也要写入协议。
    for name in names:
        if name in source:
            setattr(report, name, source[name])


def static_status(source: dict, state_fields) -> pb.RobotStaticStatus:
    """字段表与控制台共用。功率单位为 W，缓冲能量为 J，冷却速度按每秒计。"""
    report = pb.RobotStaticStatus()
    names = (*state_fields, "robot_id", "robot_type", "heat_cooldown_rate")
    _copy_present_fields(report, source, names)
    return report


DYNAMIC_READINGS = (*DYNAMIC_INTEGERS, "last_projectile_fire_rate", *DYNAMIC_FLAGS)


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
