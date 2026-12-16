"""AT-020: optional cumulative count in Edge, MQTT and both infantry windows."""
from check_remaining_ammo import readings
from dynamic_status import EditCase, WireCase, run_dynamic_check


if __name__ == "__main__":
    case = EditCase(
        field="total_projectiles_fired", label="total", opening=0, opening_view=readings(0, 0, opening=True),
        static_edit={"level": 4}, dynamic_edit={"can_remote_ammo": False},
        draft=37, concurrent_edit={"remaining_ammo": 137}, corrected=17, readings=lambda value: readings(137, value),
        check_team_counts=True,
    )
    wire = WireCase(
        static_suffix="4004",
        zero="40004889016800", missing="4889016800", draft="40254889016800",
        malformed={"480168014001420101": "第 8 字段", "480168014080": "格式错误",
                   "480168014080808080104001": "第 8 字段"},
        corrected="402540114889016800", fresh=("40134889016800", 19),
    )
    run_dynamic_check(__doc__, case, wire)
