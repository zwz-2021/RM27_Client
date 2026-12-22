"""AT-011/014/049/062/063. Edge sample editor to two real read-only commander windows."""
import argparse
from functools import partial

from check_sentry_status_panel import MOVING, panel
from check_sentry_status_publish import BLUE, EMPTY as OMITTED, RED, ZERO
from check_sentry_status_receive import TOPIC
from commander_live import ROBOTS, run_commanders
from commander_sample_live import CommanderPanel
from seat_sample_live import check_streams
from simulator_publications import run_publication_check


# §2.2.28. Form data and hand-written bytes, independent of both codecs.
ATTACK = (dict(posture_id=1, is_weakened=True, is_powered=True), "080110011801")
DEFENSE = (dict(posture_id=2, is_weakened=True, is_powered=False), "080210011800")
BARE = (dict(posture_id=2), "0802")
POWERED = (dict(is_powered=False), "1800")
TEXT = {ATTACK[1]: ("进攻", "是", "是"), DEFENSE[1]: ("防御", "是", "否"), RED[1]: MOVING,
        ZERO[1]: ("未知值 0", "否", "未提供"), BLUE[1]: ("未知值 4294967295", "是", "是"),
        BARE[1]: ("防御", "未提供", "未提供"), POWERED[1]: ("未提供", "未提供", "否"),
        OMITTED[1]: ("未提供", "未提供", "未提供")}


async def exercise(submit, state, windows, broker, rows, steps):
    posture = CommanderPanel("sentry", TOPIC, ("sentryPosture", "sentryWeakened", "sentryPowered"), TEXT, panel)
    run = posture.steps(submit, state, windows, broker, rows, steps)
    await run("red-opening")
    await run("red-moving", RED, count=4)
    await run("blue-opening", robot=106)
    await run("blue-defending", DEFENSE, count=4)
    await run("red-restored", robot=6)
    await run("blue-restored", robot=106)
    for robot, side in zip(ROBOTS, ("red", "blue")):
        await run(side + "-selected", robot=robot)
        await run(side + "-attack", ATTACK)
        await run(side + "-defense", DEFENSE)
        await run(side + "-bare", BARE)
        await run(side + "-movement", RED)
        await run(side + "-zero", ZERO)
        await run(side + "-powered-only", POWERED)
        await run(side + "-unknown", BLUE)
        await run(side + "-empty", OMITTED, count=3)
        await run(side + "-expired", expire=True)
        await run(side + "-recovered", RED)
        await run(side + "-reconnected", reconnect=True)
        await run(side + "-new", ATTACK if robot == 6 else DEFENSE)
    # Change the round with a fresh value still visible, then revisit the
    # other seat, which also had a stored sample.
    await run("blue-round-two", next_round=True)
    await run("blue-round-two-new", RED)
    await run("red-round-two", robot=6)
    await run("red-round-two-new", DEFENSE)
    await run("blue-final", robot=106)
    await run("blue-final-expired", expire=True)


async def verify(folder, *, configuration):
    return await run_commanders(folder, configuration, topic=TOPIC, exercise=exercise, panel=panel,
                                check=partial(check_streams, topic=TOPIC))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    run_publication_check("AT-011/014/049/062/063", "sentry-status-live",
                          partial(verify, configuration=args.configuration))
