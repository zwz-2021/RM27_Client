"""RM27 §2.2.28 原始状态样本和旧指令演示。两者独立保存。"""

from ..protocol.rm27_base_pb2 import SentryStatusSync


def checked_sentry_status_sample(sample: dict) -> dict[str, int | bool]:
    """校验整个替换对象，保留字段省略与未知姿态编号。"""
    if type(sample) is not dict or len(sample) > 3:
        raise ValueError("哨兵姿态样本应为至多三项的对象")
    fields = sample.copy()
    for key, value in fields.items():
        if type(key) is not str or key not in ("posture_id", "is_weakened", "is_powered"):
            raise ValueError("哨兵姿态样本含有未定义字段")
        if key == "posture_id":
            if type(value) is not int or not 0 <= value < 1 << 32:
                raise ValueError("SentryStatusSync.posture_id 应为 uint32")
        elif type(value) is not bool:
            raise ValueError(f"SentryStatusSync.{key} 应为布尔值")
    return fields


def encode_sentry_status_sample(sample: dict) -> bytes:
    return SentryStatusSync(**checked_sentry_status_sample(sample)).SerializeToString()


# 兼容旧工具的动作名与姿态。名称只用于观察，不是 §2.2.31 的线上字段。
_CONSOLE_EFFECTS = {
    1: ("supply_hp_ammo", None),
    3: ("remote_ammo", None),
    4: ("remote_heal", None),
    5: ("confirm_respawn", None),
    6: ("pay_respawn", None),
    7: ("attack_posture", 1),
    8: ("defense_posture", 2),
    9: ("move_posture", 3),
    10: ("enhanced_attack_posture", 1),
    11: ("enhanced_defense_posture", 2),
    12: ("enhanced_move_posture", 3),
}


def console_command_effect(command_id: int) -> dict:
    """调用方已校验命令编号。返回演示用的名称和基础姿态，不生成结果报文。"""
    name, posture_id = _CONSOLE_EFFECTS.get(command_id, ("unknown", None))
    return {
        "command_id": command_id,
        "command_name": name,
        "result_code": 0 if command_id in _CONSOLE_EFFECTS else 1,
        "posture_id": posture_id,
    }
