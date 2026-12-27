# SPDX-License-Identifier: MIT
"""模拟器开局读数。协议缺项与旧工具的数组占位分开处理。"""

from .performance_sync import INFANTRY_IDS


# 表 5-16～18 和表 3-6。步兵取一级血量优先，哨兵取自动方式，未给出的角色不补上限。
MAX_HEALTH = {1: 400, 3: 200, 4: 200, 5: 200, 7: 400}
MAX_POWER_WATTS = {1: 50, 3: 45, 4: 45, 5: 45, 7: 100}
HEAT_LIMIT_AND_COOLING_PER_SECOND = {3: (40, 12.0), 4: (40, 12.0), 5: (40, 12.0), 7: (260, 30.0)}

# 表 2-1、§5.1.4 和表 3-3、3-5、3-6。当前缓冲能量和能量上限只在初始化时相同。
BUFFER_ENERGY_JOULES = dict.fromkeys((1, 3, 4, 5, 7), 60)
REMAINING_AMMO = {1: 0, 3: 0, 4: 0, 5: 0, 7: 300}


def static_limits(role: int) -> dict:
    """按去掉阵营偏移的类型返回已知上限，§2.2.10 未给出开局底盘能量上限。"""
    fields = {}
    if role in MAX_HEALTH:
        fields["max_health"] = MAX_HEALTH[role]
    if role in HEAT_LIMIT_AND_COOLING_PER_SECOND:
        fields["max_heat"], fields["heat_cooldown_rate"] = HEAT_LIMIT_AND_COOLING_PER_SECOND[role]
    if role in MAX_POWER_WATTS:
        fields["max_power"] = MAX_POWER_WATTS[role]
    if role in BUFFER_ENERGY_JOULES:
        fields["max_buffer_energy"] = BUFFER_ENERGY_JOULES[role]
    return fields


def dynamic_readings(robot_id: int) -> dict:
    """按场上编号返回独立动态读数。规则给出脱战标志，未给出开局倒计时。"""
    role = robot_id % 100
    fields = {
        "current_heat": 0.0,
        "last_projectile_fire_rate": 0.0,
        "reserved": 0,
        "is_out_of_combat": True,
        "can_remote_heal": True,
        "can_remote_ammo": True,
    }
    if role in MAX_HEALTH:
        fields["current_health"] = MAX_HEALTH[role]
    if role in REMAINING_AMMO:
        fields.update(total_projectiles_fired=0, remaining_ammo=REMAINING_AMMO[role])
    if role in BUFFER_ENERGY_JOULES:
        fields["current_buffer_energy"] = BUFFER_ENERGY_JOULES[role]
    if robot_id in INFANTRY_IDS:
        # 表 5-15。升级所需经验仅是开局读数，后续不由当前经验反推。
        fields.update(current_experience=0, experience_for_upgrade=550)
    return fields


def console_defaults(*, reset: bool) -> dict:
    """旧工具初始化用浮点零，换局原地清空时沿用整数零。"""
    zero = 0 if reset else 0.0
    return {
        "robot_bullets": 0,
        "robot_heat": zero,
        "robot_heat_manual_hold": True,
        "robot_fire_rate": zero,
        "robot_speed_over_limit": False,
        "robot_power_over_limit": False,
        "robot_level": 1,
        "robot_power": 0,
    }


def console_columns(opening_hp: list[int]) -> dict:
    """各列按同一名单排列。血量编辑不得连带改变上限。"""
    fields = {"robot_health": opening_hp.copy(), "robot_max_hp": opening_hp}
    for name, default in console_defaults(reset=False).items():
        fields[name] = [default] * len(opening_hp)
    return fields
