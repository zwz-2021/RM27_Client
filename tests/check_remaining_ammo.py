"""AT-020: optional remaining allowance in Edge, MQTT and both infantry windows."""
from dynamic_status import EditCase, WireCase, run_dynamic_check


def readings(remaining, fired=37, *, opening=False):
    level, permission = (1, "是") if opening else (4, "否")
    return {
        "staticSummary": rf"等级\s+{level}(?=\s|$)",
        "dynamicSummary": (rf"剩余允许发弹量\s+{remaining if remaining is not None else '—'}\r?\n[\s\S]*"
                           rf"累计发弹\s+{fired if fired is not None else '—'}\r?\n[\s\S]*"
                           rf"可远程补弹\s+{permission}$"),
    }


if __name__ == "__main__":
    case = EditCase(
        field="remaining_ammo", label="remaining", opening=0, opening_view=readings(0, 0, opening=True),
        static_edit={"level": 4}, dynamic_edit={"can_remote_ammo": False},
        draft=137, concurrent_edit={"total_projectiles_fired": 37}, corrected=17, readings=readings,
        check_team_counts=True,
    )
    wire = WireCase(
        static_suffix="4004",
        zero="402548006800", missing="40256800", draft="40254889016800",
        malformed={"4001680148014a0101": "第 9 字段", "400168014880": "格式错误",
                   "400168014880808080104801": "第 9 字段"},
        corrected="4025480048116800", fresh=("402548136800", 19),
    )
    run_dynamic_check(__doc__, case, wire)
