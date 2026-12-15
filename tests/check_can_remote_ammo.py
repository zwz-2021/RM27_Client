"""AT-020: remote ammo permission and independent allowance in Edge, MQTT and both infantry windows."""
from dynamic_status import EditCase, WireCase, run_dynamic_check


def readings(permission, *, opening=False):
    ammo = {True: "是", False: "否", None: "—"}[permission]
    level, remaining, flag, countdown, heal = (1, 0, "是", "—", "是") if opening else (4, 137, "否", "6 秒", "否")
    return {
        "staticSummary": rf"等级\s+{level}(?=\s|$)",
        "dynamicSummary": (rf"剩余允许发弹量\s+{remaining}\r?\n[\s\S]*"
                           rf"脱战\s+{flag}\s+·\s+脱战倒计时\s+{countdown}\r?\n"
                           rf"可远程回血\s+{heal}\s+·\s+可远程补弹\s+{ammo}$"),
    }


if __name__ == "__main__":
    case = EditCase(
        field="can_remote_ammo", label="flag", opening=True, opening_view=readings(True, opening=True),
        static_edit={"level": 4},
        dynamic_edit={"is_out_of_combat": False, "out_of_combat_countdown": 6, "can_remote_heal": False},
        draft=False, concurrent_edit={"remaining_ammo": 137}, corrected=True, readings=readings,
    )
    wire = WireCase(
        static_suffix="4004",
        zero="4889015000580660006800", missing="488901500058066000", draft="4889015000580660006800",
        malformed={"480150015800600168016a0101": "第 13 字段", "48015001580060016880": "格式错误",
                   "480150015800600168026801": "第 13 字段"},
        corrected="48890150005806600068006801", fresh=("4889015000580660006801", True),
    )
    run_dynamic_check(__doc__, case, wire)
