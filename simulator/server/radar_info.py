"""P-001 雷达名单按接收方先敌后己。网页下标不进入报文。"""
from ..protocol import rm27_base_pb2 as pb


# 网页 5 秒超时，入队和等待确认共用 4 秒，留出回传时间。
RADAR_SUBMIT_SECONDS = 4
RED_IDS = (1, 3, 4, 7)
BLUE_IDS = (101, 103, 104, 107)


def _centimetres(value, name):
    # 沿用 RM26 的 round 偶数舍入，米换厘米后再把负数截为 0。
    error = f"雷达 {name} 必须是可换算为厘米的有限数值"
    if type(value) not in (int, float):
        raise ValueError(error)
    try:
        result = max(0, round(float(value) * 100.0))
    except (OverflowError, ValueError) as exc:
        raise ValueError(error) from exc
    if result > 0xFFFFFFFF:
        raise ValueError(f"雷达 {name} 换算为厘米后超出 uint32 范围")
    return result


def radar_order(receiver_id: int) -> tuple[int, ...]:
    if type(receiver_id) is not int or receiver_id <= 0:
        raise ValueError("雷达接收席位编号无效")
    return RED_IDS + BLUE_IDS if receiver_id >= 100 else BLUE_IDS + RED_IDS


def _flag(value):
    if type(value) is not int or value not in (0, 1, 2):
        raise ValueError("雷达标识应为 0、1 或 2")
    return value


def radar_message(robot_ids, positions, receiver_id, robot_index, is_high_light=0):
    """一次位置编辑只给被拖动的机器人写入本次标识。"""
    if (not isinstance(robot_ids, (list, tuple))
            or any(type(rid) is not int or rid <= 0 for rid in robot_ids)
            or len(set(robot_ids)) != len(robot_ids)):
        raise ValueError("雷达机器人名单无效或编号重复")
    if type(receiver_id) is not int or receiver_id not in robot_ids:
        raise ValueError("雷达接收席位不在机器人名单中")
    if type(robot_index) is not int or not 0 <= robot_index < len(robot_ids):
        raise ValueError("雷达位置索引无效")
    if not isinstance(positions, (list, tuple)) or len(positions) > len(robot_ids):
        raise ValueError("雷达位置与机器人名单不匹配")

    focus = robot_ids[robot_index]
    by_id = dict(zip(robot_ids, positions))
    return _encode(radar_order(receiver_id), by_id, {focus: _flag(is_high_light)})


def radar_sample(form: dict) -> pb.RadarInfoToClient:
    """网页独立样本必须逐个核对编号，避免切席后顺序错位。"""
    keys = {"command", "expected_round", "expected_robot_id", "expected_generation",
            "expected_mqtt_generation", "robot_info"}
    if form.get("command") != "set_radar_info" or form.keys() != keys:
        raise ValueError("雷达样本字段不完整或有多余字段，请刷新后重试")
    order = radar_order(form["expected_robot_id"])
    rows = form["robot_info"]
    if not isinstance(rows, list) or len(rows) != len(order):
        raise ValueError("雷达样本必须按当前席位填写八项")
    positions, flags = {}, {}
    for index, (rid, row) in enumerate(zip(order, rows, strict=True), 1):
        if not isinstance(row, dict) or type(row.get("robot_id")) is not int or row["robot_id"] != rid:
            raise ValueError(f"雷达第 {index} 项应为 {rid} 号，请核对席位和顺序")
        if row.keys() == {"robot_id"}:
            continue
        if (row.keys() != {"robot_id", "x", "y", "is_high_light"}
                or row["x"] is None or row["y"] is None):
            raise ValueError(f"雷达 {rid} 号应同时填写 X、Y 和标识，缺位时只保留编号")
        positions[rid] = row
        flags[rid] = _flag(row["is_high_light"])
    return _encode(order, positions, flags)


def _encode(order, by_id, flags) -> pb.RadarInfoToClient:
    message = pb.RadarInfoToClient()
    for rid in order:
        # 缺位也要写一个空子消息，后面的机器人不能前移。
        entry = message.robot_info.add()
        pose = by_id.get(rid)
        if pose is None:
            continue
        if not isinstance(pose, dict):
            raise ValueError(f"雷达 {rid} 号位置格式无效")
        x = None if pose.get("x") is None else _centimetres(pose["x"], f"{rid} 号 X")
        y = None if pose.get("y") is None else _centimetres(pose["y"], f"{rid} 号 Y")
        if x is None or y is None:
            continue
        entry.target_pos_x = x
        entry.target_pos_y = y
        entry.is_high_light = flags.get(rid, 0)
    return message


def radar_receipt(receiver_id, rows):
    # 回读线上整数。普通 proto3 零值和缺位的零值无法区分。
    return {"robot_info": [
        dict(robot_id=rid, target_pos_x=row.target_pos_x, target_pos_y=row.target_pos_y,
             is_high_light=row.is_high_light)
        for rid, row in zip(radar_order(receiver_id), rows, strict=True)
    ]}


def copy_radar(sample: dict | None) -> dict | None:
    if sample is None:
        return None
    return {"robot_info": [row.copy() for row in sample["robot_info"]]}
