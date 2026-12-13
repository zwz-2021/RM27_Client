"""AT-020: compare optional current buffer energy in Edge, live MQTT and both infantry windows."""
from check_max_heat import pattern
from check_max_power import limits
from dynamic_status import EditCase, WireCase, run_dynamic_check


def energy_pattern(joules):
    text = "—" if joules is None else f"{joules} J"
    return rf"当前缓冲能量\s+{text}(?=\r?\n|$)"


def readings(joules):
    return {"staticSummary": limits(80, 52, 137),
            "dynamicSummary": pattern("当前热量", 65.625) + r"[\s\S]*" + energy_pattern(joules)}


if __name__ == "__main__":
    case = EditCase(
        field="current_buffer_energy", label="joules", opening=60,
        opening_view={"staticSummary": limits(45, 60, None), "dynamicSummary": energy_pattern(60)},
        static_edit={"max_power": 80, "max_buffer_energy": 52, "max_chassis_energy": 137},
        dynamic_edit={"current_experience": 17, "current_heat": 12.5},
        draft=300, concurrent_edit={"current_heat": 65.625}, corrected=27, readings=readings,
    )
    heat = "1500408342"  # 65.625, little-endian float32
    wire = WireCase(
        static_suffix="60506834708901",
        zero=heat + "200028003011", missing=heat + "20003011", draft=heat + "200028ac023011",
        malformed={"28012a0101": "第 5 字段", "28012880": "格式错误", "28012880808080102801": "第 5 字段"},
        corrected=heat + "2800281b", fresh=(heat + "2813", 19),
    )
    run_dynamic_check(__doc__, case, wire)
