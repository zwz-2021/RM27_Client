"""AT-007/012/046/061/062/063/065. Observe assembly requests without simulating an assembly."""
from functools import partial

from check_mqtt_receive import require
from observed_request import ObservedRequest, check_received
from simulator_publications import run_publication_check


# Table 2-1, §2.2.21. Raw fields only. No assumptions about valid game actions.
REQUEST = ObservedRequest("AssemblyCommand", "TechCoreMotionStateSync",
                          ("assemblycommand", "AssemblyCommand/1", "AssemblyCmd"),
                          "isolated_assembly_fixture", "08001004", "0802")
LIMIT = bytes.fromhex("10001afaff3f") + bytes((1 << 20) - 6)
OVERSIZE = bytes.fromhex("10001afbff3f") + bytes((1 << 20) - 5)
# None rejects the entire packet. The second element of each batch sets independent legacy values.
BATCHES = (
    (1, (3, 38), (
        ("", {}), ("0800", dict(operation=0)), ("1000", dict(difficulty=0)),
        ("08001000", dict(operation=0, difficulty=0)), ("08001004", dict(operation=0, difficulty=4)),
        ("0801", dict(operation=1)), ("0802", dict(operation=2)), ("10010801", dict(operation=1, difficulty=1)),
        ("0880808080100800", None), ("08001081808080101004", None), ("0a000802", None), ("10011200", None),
        ("080110", None), (LIMIT, dict(difficulty=0)), (OVERSIZE, None), ("0802", dict(operation=2)),
    )),
    (101, (1, 15), (
        ("1003080210040800", dict(operation=0, difficulty=4)), ("1a0408001004", {}),
        ("08ffffffff0f10ffffffff0f", dict(operation=4294967295, difficulty=4294967295)),
        ("08031005", dict(operation=3, difficulty=5)), ("0801" + "1b" * 101 + "1c" * 101, None),
        ("08011b10021c", dict(operation=1)), ("08011b100224", None), ("10041880", None),
        ("100108ffffffffffffffffff02", None), ("10020802", dict(operation=2, difficulty=2)),
        ("08011003", dict(operation=1, difficulty=3)), ("08011003", dict(operation=1, difficulty=3)),
    )),
)


def snapshot(view):
    keys = ("currentRobotId", "techCoreMotionState", "techCoreMotionStateSample",
            "techCoreMotionStateGeneration", "lastEventCommand", "globalLogisticsStatus",
            "robotPerformanceSelectionSync", "dartStatusByTeam")
    return dict(round=view["gameStatus"]["current_round"], **{key: view[key] for key in keys})


async def prepare(command, state, robot, settings):
    position, remaining = settings
    await command("set_tech_core_motion_state", status=position, remain_time_all=remaining)
    before = snapshot(await state())
    legacy = before["techCoreMotionState"]
    require(before["techCoreMotionStateSample"] is None and before["techCoreMotionStateGeneration"]
            and (legacy["basic_state"], legacy["remain_time_all"]) == settings,
            f"Wrong independent demo on {robot}: {before}")
    return before


if __name__ == "__main__":
    exercise = partial(check_received, request=REQUEST, batches=BATCHES, prepare=prepare, snapshot=snapshot)
    run_publication_check("AT-007/012/046/061/062/063/065", "assembly-command-receive", exercise)
