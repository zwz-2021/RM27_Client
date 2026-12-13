"""AT-020: optional current experience in Edge, live MQTT and both infantry windows."""
from check_current_buffer_energy import energy_pattern
from check_max_heat import pattern
from dynamic_status import EditCase, WireCase, run_dynamic_check


def readings(experience, needed=37, joules=27, level=4):
    return {
        "staticSummary": rf"等级\s+{level}(?=\s|$)",
        "dynamicSummary": (energy_pattern(joules) + r"\s+" + pattern("当前经验", experience)
                           + r"\s+" + pattern("距下级仍需", needed)),
    }


if __name__ == "__main__":
    case = EditCase(
        field="current_experience", label="experience", opening=0, opening_view=readings(0, 550, 60, 1),
        static_edit={"level": 4}, dynamic_edit={"current_buffer_energy": 27},
        draft=550, concurrent_edit={"experience_for_upgrade": 37}, corrected=17, readings=readings,
    )
    # Bad field 6 must also prevent changes to fields 5 and 7.
    wire = WireCase(
        static_suffix="4004",
        zero="281b30003825", missing="281b3825", draft="281b30a6043825",
        malformed={"280138023001320101": "第 6 字段", "2801380230013080": "格式错误",
                   "2801380230013080808080103001": "第 6 字段"},
        corrected="281b300030113825", fresh=("281b30133825", 19),
    )
    run_dynamic_check(__doc__, case, wire)
