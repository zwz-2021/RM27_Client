"""模拟器可选席位与本机状态列的固定顺序。事件所含的其他单位另按协议解释。"""


# RM27 附录二，2/102 保留。指挥席使用 6/106，不能按位置归属号 7/107 代替。
BASIC_ROBOT_IDS = (1, 3, 4, 5, 6, 7, 101, 103, 104, 105, 106, 107)


def team_for_robot(robot_id: int) -> str:
    """仅用于已确认的机器人编号。蓝方在同类编号上增加 100。"""
    return "blue" if robot_id >= 100 else "red"


def legacy_panel_team(value) -> str:
    """旧网页仅识别 blue，其他值沿用红方。正式事件和席位表单不使用此默认值。"""
    return "blue" if str(value).strip().lower() == "blue" else "red"
