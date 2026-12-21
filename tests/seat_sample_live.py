"""Observe 1 Hz seat samples from the real console through both Qt MQTT connections."""
import asyncio

from check_mqtt_receive import require
from check_rune_live import publications
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator_publications import wait_for
from static_limits import STATIC, static_fields


def game(row):
    msg = GameStatus.FromString(bytes.fromhex(row["hex"]))
    require(msg.total_rounds == 3 and msg.current_round in (1, 2), f"unexpected game: {msg}")
    return msg.current_round


def check_streams(rows, steps, result, topic, robots):
    # Follow the actual ordering on each connection, including web transitions.
    # Both deliberate disconnects happen after clearing, so no missing report
    # is excused. Reconnecting clients must receive fresh context first.
    streams = []
    sent = publications(rows, topic)
    sources = {r["clientId"] for r in sent}
    require(len(sources) == 1 and next(iter(sources)).startswith("rm27_simulator_"),
            f"expected one simulator publisher: {sources}")
    # A static edit or seat switch must not trigger an extra immediate report.
    # Long gaps are expected when the selected seat has no sample.
    gaps = [b["at"] - a["at"] for a, b in zip(sent, sent[1:])]
    require(gaps and min(gaps) >= .8, f"unexpected burst across form operations: {gaps}")
    result["minimumSourceInterval"] = round(min(gaps), 4)
    for robot in (None, *robots):
        stream = []
        owner = current = identity = previous = None
        step = 0
        for i, row in enumerate(rows):
            if robot is not None:
                if row["clientId"] != str(robot):
                    continue
                if row["kind"] == "connect":
                    owner = current = identity = None
                if row["kind"] != "broker-publish":
                    continue
            elif row["kind"] != "client-publish" or row["clientId"] not in sources:
                continue
            if row["topic"] == "GameStatus":
                current = game(row)
            elif row["topic"] == STATIC:
                owner = static_fields(row["hex"])["robot_id"]
                identity = i
            elif row["topic"] == topic:
                require(identity is not None and current and (previous is None or previous < identity),
                        f"{robot}: repeated or unbound report at {i}")
                require(not row["retain"] and row["qos"] in (0, 1), f"invalid delivery: {row}")
                item = (owner, current, row["hex"])
                if robot is None:
                    require(row["qos"] == 0, f"invalid simulator PUBLISH: {row}")
                    while step + 1 < len(steps) and steps[step + 1]["before"] <= i:
                        step += 1
                    # While clicking, one last tick may still belong to the previous form.
                    first = step - 1 if step and i < steps[step]["settled"] else step
                    allowed = [(s["robot"], s["round"], s["wire"]) for s in steps[first:step + 1]]
                    require(item in allowed, f"unexpected report at {i}: {item}, allowed {allowed}")
                stream.append(item)
                previous = i
        streams.append(stream)
    require(streams[0] and all(stream == streams[0] for stream in streams[1:]),
            "source and seat deliveries differ")
    result.update(published=len(streams[0]), delivered=[len(s) for s in streams[1:]],
                  sourceQoS=0, deliveryQoS=sorted({r["qos"] for r in rows if r["kind"] == "broker-publish"
                                                  and r["topic"] == topic}), retained=False)


async def inspect_wire(rows, step, count, topic, robots, static_choices=None):
    start = step.get("reconnected", step["settled"])
    # Use the next complete interval after the form is settled. A static edit
    # may also send an immediate identity, independent of the periodic report.
    await wait_for(lambda: publications(rows[start:], "GameStatus"))
    clock = next(i for i in range(start, len(rows))
                 if rows[i]["kind"] == "client-publish" and rows[i]["topic"] == "GameStatus")
    # The 5 Hz clock can fall between an identity and its 1 Hz report.
    # Start each stream at its next identity, never halfway through a tick.
    # check_streams still accounts for every report preceding this interval.
    expected = step["wire"]
    observed, needed = (STATIC, 2) if expected is None else (topic, count)

    def interval(dest, end=None):
        segment = rows[clock:end]
        identities = publications(segment, STATIC, dest)
        if not identities:
            return []
        return segment[segment.index(identities[0]):]

    await wait_for(lambda: all(len(publications(interval(dest), observed, dest)) >= needed
                               for dest in (None, *robots)))
    if expected is None:
        await asyncio.sleep(.15)
    end = len(rows)
    step.update(clock=clock, end=end)
    for dest in (None, *robots):
        segment = interval(dest, end)
        identities = publications(segment, STATIC, dest)
        sync = publications(segment, topic, dest)
        clocks = publications(rows[clock:end], "GameStatus", dest)
        require(clocks and all(game(r) == step["round"] for r in clocks), f"{dest}: wrong or missing round")
        fields = [static_fields(r["hex"]) for r in identities]
        require(fields and all(f["robot_id"] == step["robot"] for f in fields),
                f"{dest}: unexpected identity at {step}")
        if static_choices is not None:
            require(all(static_choices(f) == step["static"] for f in fields),
                    f"{dest}: unexpected static choices at {step}")
        if expected is None:
            require(len(identities) >= 2 and len(clocks) >= 5 and not sync, f"{dest}: expected live silence at {step}")
            continue
        # A destination may already have begun the following tick. Count
        # completed ticks up to its last report, then check every payload.
        ticks = [r for r in identities if sync and r["at"] <= sync[-1]["at"]]
        require(len(ticks) == len(sync) >= count and all(r["hex"] == expected for r in sync)
                and identities[0]["at"] <= sync[0]["at"], f"{dest}: wrong order or value at {step}: {sync}")
        if len(sync) > 1:
            gaps = [round(b["at"] - a["at"], 4) for a, b in zip(sync, sync[1:])]
            require(all(.8 <= g <= 1.2 for g in gaps), f"{dest}: wrong cadence {gaps}")
            step.setdefault("intervals", {})[str(dest or "source")] = gaps
