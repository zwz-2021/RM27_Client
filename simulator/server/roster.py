"""RM27 选机表与协议中的场地单位。事件所含的其他单位另按协议解释。"""


# RM27 附录二，2/102 保留。指挥席使用 6/106，不能按位置归属号 7/107 代替。
HEAVY_IDS = (1, 101)
INFANTRY_IDS = (3, 4, 103, 104)
COMMANDER_IDS = (6, 106)
CLIENT_IDS = tuple(sorted(HEAVY_IDS + INFANTRY_IDS + COMMANDER_IDS))

# 保留协议位置与编辑下标。5/105 和哨兵可出现在场上，不作为可接入席位。
BASIC_ROBOT_IDS = (1, 3, 4, 5, 6, 7, 101, 103, 104, 105, 106, 107)


def team_for_robot(robot_id: int) -> str:
    """仅用于已确认的机器人编号。蓝方在同类编号上增加 100。"""
    return "blue" if robot_id >= 100 else "red"
