"""通信协议 §2.2.16 的完整路径下行字段检查。"""

PATH_OFFSETS = 49
SCALARS = ("intention", "start_pos_x", "start_pos_y", "sender_id")
COLUMNS = ("offset_x", "offset_y")
CONTEXT = ("expected_round", "expected_robot_id", "expected_generation", "expected_mqtt_generation")


def path_fields(form: dict) -> dict:
    """返回独立副本。只允许省略可选标量，不补齐或截短任一列。"""
    command = "set_robot_path_plan"
    allowed = {"command", *SCALARS, *COLUMNS, *CONTEXT}
    if form.get("command") != command or form.keys() - allowed:
        raise ValueError("路径样本包含不支持的操作或字段")
    fields = {}
    for key in SCALARS:
        if key not in form:
            continue
        value = form.get(key)
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError(f"{key} 必须是 0 到 4294967295 的整数")
        fields[key] = value
    for key in COLUMNS:
        values = form.get(key)
        if not isinstance(values, list) or len(values) != PATH_OFFSETS:
            raise ValueError(f"{key} 必须是恰好 {PATH_OFFSETS} 项的整数数组")
        column = values.copy()
        for index, value in enumerate(column, 1):
            if type(value) is not int or not -128 <= value <= 127:
                raise ValueError(f"{key} 第 {index} 项必须是 -128 到 127 的整数")
        fields[key] = column
    return fields


def copy_path(sample: dict | None) -> dict | None:
    if sample is None:
        return None
    return {**sample, "offset_x": sample["offset_x"].copy(), "offset_y": sample["offset_y"].copy()}
