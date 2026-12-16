"""AT-020: current HP, independent limit and eight-entry team reports on both infantry seats."""
from check_current_buffer_energy import energy_pattern
from check_max_health import limit_pattern
from dynamic_status import EditCase, WireCase, run_dynamic_check
from check_mqtt_receive import require


def readings(health, *, opening=False):
    return {
        "staticSummary": limit_pattern(200),
        "healthValue": rf"^{health if health is not None else '—'}$",
        "dynamicSummary": energy_pattern(60 if opening else 27) + r"[\s\S]*可远程回血\s+" + ("是" if opening else "否"),
    }


async def check_team_edits(browser, command, state, window, steps):
    # Editing another cell of the same row must not revert a concurrent HP correction.
    await browser("team-cell", {"label": "热量", "draft": 65.625})
    await command("send_robot_dynamic_status", current_health=149)
    await browser("team-cell", {"label": "热量", "submit": 65.625, "field": "current-heat",
                                "neighbor": "current-health", "saved": 149})
    snapshot = await state()
    require(snapshot["robotDynamicStatus"]["current_health"] == 149, "Stale row reverted current HP")
    await window.observe("editing heat kept corrected HP", healthValue="^149$", dynamicSummary=r"当前热量\s+65\.625\s+·")
    steps.append({"check": "independent team cells", "health": 149, "heat": 65.625})


if __name__ == "__main__":
    case = EditCase(
        field="current_health", label="health", opening=200, opening_view=readings(200, opening=True),
        static_edit={"level": 4}, dynamic_edit={"can_remote_heal": False},
        draft=137, concurrent_edit={"current_buffer_energy": 27}, corrected=444, readings=readings,
        after_reset=check_team_edits,
    )
    wire = WireCase(
        static_suffix="48c801",
        zero="0800281b6000", missing="281b6000", draft="088901281b6000",
        malformed={"2801600108010a0101": "第 1 字段", "280160010880": "格式错误",
                   "280160010880808080100801": "第 1 字段"},
        corrected="080008bc03281b6000", fresh=("0813281b6000", 19),
    )
    run_dynamic_check(__doc__, case, wire)
