"""AT-006/051/062/063. Isolated DartCommand delivery, state and no-feedback checks."""
from functools import partial

from check_mqtt_receive import require
from observed_request import ObservedRequest, check_received
from simulator_publications import run_publication_check


COMMAND = "DartCommand"
SYNC = "DartSelectTargetStatusSync"
OTHER = ("dartcommand", COMMAND + "/6", "DartCmd")
SENDER = "isolated_dart_fixture"
REPLAY = "080510001801"

# §§2.2.29–30. Literal request bytes and present fields. None means reject the entire packet.
# The extension is valid at both lengths. Only the second packet exceeds the local 1 MiB cap.
LIMIT = bytes.fromhex("100022faff3f") + bytes((1 << 20) - 6)
OVERSIZE = bytes.fromhex("100022fbff3f") + bytes((1 << 20) - 5)
BATCHES = (
    (6, ("red", 3, 2), (
        ("", {}), ("080010001800", dict(target_id=0, open=False, launch_confirm=False)),
        ("1801", dict(launch_confirm=True)), ("08011001", dict(target_id=1, open=True)),
        ("1002", None), ("10021001", None), ("1802", None), ("18021800", None),
        ("180108021000", dict(target_id=2, open=False, launch_confirm=True)),
        ("0a000801", None), ("080218", None), (LIMIT, dict(open=False)), (OVERSIZE, None),
        (REPLAY, dict(target_id=5, open=False, launch_confirm=True)),
    )),
    (106, ("blue", 5, 0), (
        ("0803", dict(target_id=3)), ("1001", dict(open=True)),
        ("08041000100118011800", dict(target_id=4, open=True, launch_confirm=False)),
        ("0880808080100801", None), ("12001001", None), ("1a001801", None),
        ("08042202ffff18", None), ("0804231801", None),
        ("08ffffffff0f22021002", dict(target_id=4294967295)), ("1800", dict(launch_confirm=False)),
    )),
)


def snapshot(view):
    keys = ("currentRobotId", "selectedDartTeam", "dartStatus", "dartStatusByTeam", "lastEventCommand")
    return dict(round=view["gameStatus"]["current_round"], **{key: view[key] for key in keys})


async def prepare(command, state, robot, settings):
    team, target, gate = settings
    await command("set_dart_gate_status", team=team, target_id=target, open_state=gate)
    before = snapshot(await state())
    require(before["selectedDartTeam"] == team
            and before["dartStatus"] == before["dartStatusByTeam"][team] == dict(target_id=target, open=gate),
            f"Wrong manual fixture: {before}")
    return before


REQUEST = ObservedRequest(COMMAND, SYNC, OTHER, SENDER, REPLAY, "1801")
records = REQUEST.records
exercise = partial(check_received, request=REQUEST, batches=BATCHES, prepare=prepare, snapshot=snapshot)


if __name__ == "__main__":
    run_publication_check("AT-006/051/062/063", "dart-command-receive", exercise)
