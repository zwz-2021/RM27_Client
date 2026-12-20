"""AT-020/062/063: compare the fire-rate editor, MQTT bytes and normal Qt windows for both teams."""
from itertools import groupby
import json

from check_current_buffer_energy import energy_pattern
from check_fire_rate_publish import FIELD, MAXIMUM, MINIMUM, MISSING, TENTH, TWELVE_HALF, ZERO, infantry
from check_max_heat import pattern, static_pattern
from check_mqtt_receive import require
from dynamic_status import EditCase, WireCase, verify_seat
from simulator.protocol.rm27_base_pb2 import GameStatus
from static_limits import DYNAMIC, STATIC, run_limit_check, static_fields


def readings(rate, *, opening=False):
    return {
        "staticSummary": static_pattern(40, 12 if opening else 12.375),
        "dynamicSummary": (pattern("当前热量", 0 if opening else 8.5) + r"[\s\S]*"
                           + pattern("上次弹丸射速", rate) + r"\s+" + energy_pattern(60 if opening else 27)),
    }


EDIT = EditCase(
    field=FIELD, label="rate", opening=0, opening_view=readings(0, opening=True),
    static_edit={"heat_cooldown_rate": 12.375}, dynamic_edit={"current_heat": 8.5},
    draft=12.5, concurrent_edit={"current_buffer_energy": 27}, corrected=13.375, readings=readings,
)
HEAT = "1500000841"  # 8.5
CORRECTED = "1d00005641"  # 13.375
WIRE = WireCase(
    static_suffix="50285d00004641",
    zero=HEAT + ZERO + "281b", missing=HEAT + "281b", draft=HEAT + TWELVE_HALF + "281b",
    malformed={"28011801": "第 3 字段", "28011d0040": "格式错误",
               "28011d0000807f": "第 3 字段", "28011d00": "格式错误",
               "28011d0000807f1d00000000": "第 3 字段", "28011d000000": "格式错误",
               "28011d000000001a00": "第 3 字段"},
    corrected=HEAT + ZERO + CORRECTED + "281b", fresh=(HEAT + "1d000000bf281b", -0.5),
)


async def check_seat(robot, configuration, directory, broker, port, packets):
    start = len(packets)
    result = await verify_seat(robot, configuration, directory, broker, port, packets, case=EDIT, wire_case=WIRE)
    steps = json.loads((directory / "steps.json").read_text(encoding="utf-8"))
    fields = {0: ZERO, None: MISSING, 12.5: TWELVE_HALF, 13.375: CORRECTED,
              0.10000000149011612: TENTH, 2.0 ** -149: MINIMUM, 3.4028234663852886e38: MAXIMUM}
    saved_frames = 0
    for step in steps:
        if DYNAMIC in step:
            expected = infantry(fields[step["rate"]], 27) if "rate" in step else infantry(ZERO, None)
            require(step[DYNAMIC] == expected, f"Wrong wire sample for {step['check']}: {step[DYNAMIC]}")
            if "rate" in step:
                begin, end = step["savedRange"]
                saved = [p["hex"] for p in packets[begin:end] if p["kind"] == "broker-publish"
                         and p["clientId"] == str(robot) and p["topic"] == DYNAMIC]
                require(saved and all(wire == expected for wire in saved),
                        f"Wrong sample after saving {step['check']}: {saved}")
                saved_frames += len(saved)

    # Also check all transitions between UI observations, including startup and the round boundary.
    rows = [p for p in packets[start:] if p["kind"] == "broker-publish"
            and p["clientId"] == str(robot) and p["topic"] in (STATIC, DYNAMIC, "GameStatus")]
    injected = [(s["injected"], s["wire"]) for s in steps if "injected" in s]
    require(injected and [(p["topic"], p["hex"]) for p in rows[-len(injected):]] == injected,
            "Unexpected independent sample delivery")
    simulated, rounds = [], []
    identity, before_selection = None, 0
    for row in rows[:-len(injected)]:
        wire = row["hex"]
        if row["topic"] == STATIC:
            identity = static_fields(wire).get("robot_id")
            require(identity == robot or (identity == 1 and not simulated), f"Unexpected identity {identity}")
        elif row["topic"] == "GameStatus":
            current = GameStatus.FromString(bytes.fromhex(wire)).current_round
            if not rounds or current != rounds[-1]:
                rounds.append(current)
        elif identity == 1:
            # console_service starts on red 1. Its default sample may arrive before selecting the test seat.
            require(rounds == [1] and wire == "08900315000000001d000000002000283c40004800500160016801",
                    f"Unexpected initial hero data: {wire}")
            before_selection += 1
        else:
            require(identity == robot and rounds, "Dynamic sample preceded identity or round")
            if len(rounds) == 3:
                require(wire == infantry(CORRECTED, 27), f"Editing the round reset the sample early: {wire}")
            if len(rounds) == 4:
                require(wire == infantry(ZERO, None), f"Stale sample after the new round: {wire}")
            simulated.append(wire)
    require(rounds == [1, 2, 1, 2], f"Unexpected round changes: {rounds}")
    changes = [wire for wire, _ in groupby(simulated)]
    expected = [infantry(ZERO, None)]
    # The next 10 Hz tick can fall between editing heat and editing the buffer.
    if changes[1:2] == [infantry(ZERO, 60)]:
        expected.append(infantry(ZERO, 60))
    expected.extend(infantry(field, 27) for field in
                    (ZERO, TWELVE_HALF, ZERO, MISSING, TENTH, MINIMUM, MAXIMUM, CORRECTED))
    expected.append(infantry(ZERO, None))
    require(changes == expected, f"Unexpected dynamic transitions: {changes}")
    return {**result, "simulatorFramesChecked": len(simulated),
            "afterSaveFramesChecked": saved_frames, "beforeSelection": before_selection, "rounds": rounds,
            "independentFramesChecked": sum(t == DYNAMIC for t, _ in injected),
            "distinctRuns": changes}


if __name__ == "__main__":
    run_limit_check("last-projectile-fire-rate", __doc__, check_seat, (STATIC, DYNAMIC), acceptance="AT-020/062/063")
