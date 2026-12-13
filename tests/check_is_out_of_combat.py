"""AT-020: distinguish explicit true, false and omission in Edge, MQTT and both infantry windows."""
from dynamic_status import EditCase, WireCase, run_dynamic_check


def readings(flag, *, opening=False):
    state = {True: "是", False: "否", None: "—"}[flag]
    level, countdown, heal = (1, "—", "是") if opening else (4, "6 秒", "否")
    return {
        "staticSummary": rf"等级\s+{level}(?=\s|$)",
        "dynamicSummary": (rf"脱战\s+{state}\s+·\s+脱战倒计时\s+{countdown}\r?\n"
                           rf"可远程回血\s+{heal}\s+·\s+可远程补弹\s+是$"),
    }


if __name__ == "__main__":
    case = EditCase(
        field="is_out_of_combat", label="flag", opening=True, opening_view=readings(True, opening=True),
        static_edit={"level": 4}, dynamic_edit={"can_remote_heal": False},
        draft=False, concurrent_edit={"out_of_combat_countdown": 6}, corrected=True, readings=readings,
    )
    # Bad occurrences must not change the flag, countdown or either permission.
    wire = WireCase(
        static_suffix="4004",
        zero="5000580660006801", missing="580660006801", draft="5000580660006801",
        malformed={"5001580060016800520101": "第 10 字段", "50015800600168005080": "格式错误",
                   "50025800600168005001": "第 10 字段"},
        corrected="50005001580660006801", fresh=("5001580660006801", True),
    )
    run_dynamic_check(__doc__, case, wire)
