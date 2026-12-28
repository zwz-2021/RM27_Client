"""通信协议 §2.2.16 的路径下行与本机四点预览共用字段检查。"""

PATH_OFFSETS = 49
PREVIEW_OFFSETS = 3
FIELD_DM = {"x": 280, "y": 150}
SCALARS = ("intention", "start_pos_x", "start_pos_y", "sender_id")
COLUMNS = ("offset_x", "offset_y")
CONTEXT = ("expected_round", "expected_robot_id", "expected_generation", "expected_mqtt_generation")


def path_fields(form: dict, *, preview: bool = False) -> dict:
    """返回独立副本。只允许省略可选标量，不补齐或截短任一列。"""
    command = "set_robot_path_preview" if preview else "set_robot_path_plan"
    allowed = {"command", *SCALARS, *COLUMNS}
    if not preview:
        allowed.update(CONTEXT)
    if form.get("command") != command or form.keys() - allowed:
        raise ValueError("路径样本包含不支持的操作或字段")
    fields = {}
    for key in SCALARS:
        if key not in form and not preview:
            continue
        value = form.get(key)
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError(f"{key} 必须是 0 到 4294967295 的整数")
        fields[key] = value
    count = PREVIEW_OFFSETS if preview else PATH_OFFSETS
    for key in COLUMNS:
        values = form.get(key)
        if not isinstance(values, list) or len(values) != count:
            raise ValueError(f"{key} 必须是恰好 {count} 项的整数数组")
        column = values.copy()
        for index, value in enumerate(column, 1):
            if type(value) is not int or not -128 <= value <= 127:
                raise ValueError(f"{key} 第 {index} 项必须是 -128 到 127 的整数")
        fields[key] = column
    if preview:
        if fields["intention"] not in (1, 2, 3) or fields["sender_id"] < 1:
            raise ValueError("四点预览要求意图为 1、2 或 3，发送者编号为正整数")
        # MQTT 各点都从同一个起点偏移，不能按串口的逐点累加解释。
        for axis, limit in FIELD_DM.items():
            start = fields[f"start_pos_{axis}"]
            if start > limit or any(not 0 <= start + delta <= limit for delta in fields[f"offset_{axis}"]):
                raise ValueError(f"四点预览的 {axis.upper()} 坐标超出场地范围")
    return fields


def empty_preview() -> dict:
    return dict(intention=1, start_pos_x=0, start_pos_y=0, offset_x=[], offset_y=[], sender_id=7)


def copy_path(sample: dict | None) -> dict | None:
    if sample is None:
        return None
    return {**sample, "offset_x": sample["offset_x"].copy(), "offset_y": sample["offset_y"].copy()}
