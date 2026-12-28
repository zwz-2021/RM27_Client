# SPDX-License-Identifier: MIT
"""§2.2.17 地图标记样本。保留缺失字段与显式零的区别。"""

from .robot_position import check_position_value


# 下行没有发起席位，按 §1.3.1 较长的间隔限制本机提交。
MIN_INTERVAL_SECONDS = 3
RECIPIENT_BYTES = 7
ICON_CODES = b"CDEFGHIJKLNOQRSTUVWXYZ"
_FIELDS = {"is_send_all", "robot_id", "mode", "enemy_id", "ascii", "type", "map_x", "map_y"}
_CONTEXT = {"command", "expected_round", "expected_robot_id", "expected_generation", "expected_mqtt_generation"}


def _recipient_bytes(values):
    if not isinstance(values, list) or len(values) != RECIPIENT_BYTES:
        raise ValueError("robot_id 必须是恰好 7 个字节的编号数组，末尾用 0 补齐")
    padding = False
    for index, value in enumerate(values, 1):
        if type(value) is not int or not 0 <= value <= 255:
            raise ValueError(f"robot_id 第 {index} 项必须是 0 到 255 的整数")
        if padding and value:
            raise ValueError(f"robot_id 第 {index} 项位于补零之后，只能填 0")
        padding = value == 0
    return bytes(values)


def map_click_fields(form):
    """校验提交表单，编号列表省略和显式七个零分别编码。"""
    if form.get("command") != "set_map_click_info" or form.keys() - _CONTEXT - _FIELDS:
        raise ValueError("地图标记样本包含不支持的操作或字段")
    fields = {}
    for key, low, high in (("is_send_all", 0, 2), ("mode", 1, 4), ("type", 1, 2), ("enemy_id", 0, 0xFFFFFFFF)):
        if key not in form:
            continue
        value = form[key]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{key} 必须是 {low} 到 {high} 的整数")
        fields[key] = value
    if "robot_id" in form:
        fields["robot_id"] = _recipient_bytes(form["robot_id"])
    if "ascii" in form:
        code = form["ascii"]
        if fields.get("mode") != 4:
            raise ValueError("仅自定义标记（mode=4）可填写 ascii")
        if type(code) is not int or not 0 <= code <= 255 or code not in ICON_CODES:
            raise ValueError("ascii 必须是大写字母 C–L、N、O、Q–Z 的整数码")
        fields["ascii"] = code
    for name in ("map_x", "map_y"):
        if name in form:
            fields[name] = check_position_value(form[name], name)
    return fields


def copy_map_click(sample):
    if sample is None:
        return None
    result = sample.copy()
    if "robot_id" in result:
        result["robot_id"] = result["robot_id"].copy()
    return result
