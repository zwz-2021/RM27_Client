"""AT-020: compare reported seconds and the separate combat flag in Edge, MQTT and Qt."""
from dynamic_status import EditCase, WireCase, run_dynamic_check


def readings(seconds, *, opening=False):
    countdown = "—" if seconds is None else f"{seconds} 秒"
    flag, ammo, level = ("是", "是", 1) if opening else ("否", "否", 4)
    return {
        "staticSummary": rf"等级\s+{level}(?=\s|$)",
        "dynamicSummary": (rf"脱战\s+{flag}\s+·\s+脱战倒计时\s+{countdown}\r?\n"
                           rf"可远程回血\s+是\s+·\s+可远程补弹\s+{ammo}$"),
    }


if __name__ == "__main__":
    case = EditCase(
        field="out_of_combat_countdown", label="seconds", opening=None, opening_view=readings(None, opening=True),
        static_edit={"level": 4}, dynamic_edit={"can_remote_ammo": False},
        draft=6, concurrent_edit={"is_out_of_combat": False}, corrected=3, readings=readings,
    )
    # The rejected reports would also reverse the flag and permissions if partially applied.
    wire = WireCase(
        static_suffix="4004",
        zero="5000580060016800", missing="500060016800", draft="5000580660016800",
        malformed={"50016000680158015a0101": "第 11 字段", "50016000680158015880": "格式错误",
                   "5001600068015880808080105801": "第 11 字段"},
        corrected="50005800580360016800", fresh=("5000580260016800", 2),
    )
    run_dynamic_check(__doc__, case, wire)
