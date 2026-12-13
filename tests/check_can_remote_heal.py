"""AT-020: remote heal permission and independent health in Edge, MQTT and both infantry windows."""
from dynamic_status import EditCase, WireCase, run_dynamic_check


def readings(permission, *, opening=False):
    heal = {True: "是", False: "否", None: "—"}[permission]
    level, health, flag, countdown, ammo = (1, 200, "是", "—", "是") if opening else (4, 137, "否", "6 秒", "否")
    return {
        "staticSummary": rf"等级\s+{level}(?=\s|$)",
        "healthValue": rf"^{health}$",
        "dynamicSummary": (rf"脱战\s+{flag}\s+·\s+脱战倒计时\s+{countdown}\r?\n"
                           rf"可远程回血\s+{heal}\s+·\s+可远程补弹\s+{ammo}$"),
    }


if __name__ == "__main__":
    case = EditCase(
        field="can_remote_heal", label="flag", opening=True, opening_view=readings(True, opening=True),
        static_edit={"level": 4},
        dynamic_edit={"is_out_of_combat": False, "out_of_combat_countdown": 6, "can_remote_ammo": False},
        draft=False, concurrent_edit={"current_health": 137}, corrected=True, readings=readings,
    )
    # A partial acceptance of any malformed sample would also change health and the adjacent fields.
    wire = WireCase(
        static_suffix="4004",
        zero="0889015000580660006800", missing="088901500058066800", draft="0889015000580660006800",
        malformed={"08015001580060016801620101": "第 12 字段", "080150015800600168016080": "格式错误",
                   "080150015800600268016001": "第 12 字段"},
        corrected="08890150005806600060016800", fresh=("0889015000580660016800", True),
    )
    run_dynamic_check(__doc__, case, wire)
