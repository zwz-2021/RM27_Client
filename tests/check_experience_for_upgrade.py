"""AT-020: optional experience still needed for upgrade in Edge, MQTT and both Qt windows."""
from check_current_experience import readings
from dynamic_status import EditCase, WireCase, run_dynamic_check


if __name__ == "__main__":
    case = EditCase(
        field="experience_for_upgrade", label="needed", opening=550, opening_view=readings(0, 550, 60, 1),
        static_edit={"level": 4}, dynamic_edit={"current_buffer_energy": 27},
        draft=300, concurrent_edit={"current_experience": 550}, corrected=17,
        readings=lambda needed: readings(550, needed),
    )
    # Changing fields 5 and 6 in the rejected reports makes a partial update visible.
    wire = WireCase(
        static_suffix="4004",
        zero="281b30a6043800", missing="281b30a604", draft="281b30a60438ac02",
        malformed={"2801300238013a0101": "第 7 字段", "2801300238013880": "格式错误",
                   "2801300238013880808080103801": "第 7 字段"},
        corrected="281b30a60438003811", fresh=("281b30a6043813", 19),
    )
    run_dynamic_check(__doc__, case, wire)
