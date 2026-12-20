"""AT-020/062/063: edit an infantry fire-rate sample and observe real MQTT submissions."""
from urllib.parse import urlsplit

from check_mqtt_receive import require
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotDynamicStatus
from simulator_publications import publication_console, run_publication_check, wait_for
from static_limits import DYNAMIC, STATIC, check_closed, static_fields


# Fixed communication PDF §2.2.11. Tag 3, wire type 5, little-endian IEEE 754.
FIELD = "last_projectile_fire_rate"
MISSING = ""
ZERO = "1d00000000"
TENTH = "1dcdcccc3d"
TWELVE_HALF = "1d00004841"
MINIMUM = "1d01000000"
MAXIMUM = "1dffff7f7f"


def infantry(rate, marker):
    # Hand-written opening neighbors. The concurrent edit sets heat to 8.5 and a seat-specific buffer.
    heat, energy = ("00000000", 60) if marker is None else ("00000841", marker)
    return f"08c80115{heat}{rate}200028{energy:02x}300038a60440004800500160016801"


def context(view):
    return dict(robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
                expected_generation=view["robotDynamicStatusGeneration"])


async def verify(directory):
    checks, timings, static = [], {}, {}
    concurrent = {STATIC: [], "GameStatus": []}
    async with publication_console(directory, checks, DYNAMIC, additional=concurrent) as session:
        _, url, command, state, app, packets = session
        publisher = app.fastapi_app.state.simulator.mqtt_publisher
        ports = [publisher.broker_port, urlsplit(url).port]
        source = publisher.client_id
        await wait_for(lambda: publisher.connected and packets and concurrent[STATIC] and concurrent["GameStatus"])
        for topic, rows in concurrent.items():
            require(rows[0]["at"] <= packets[0]["at"], f"startup: dynamic sample before {topic}")

        async def transition(label, topic, matches, change, new_wire):
            # A packet already in flight may arrive before the new identity/round. It must still be
            # the old sample. A pause is allowed, but the first packet after the boundary must be new.
            rows = concurrent[topic]
            start, offset, old_wire = len(rows), len(packets), packets[-1]["hex"]
            require(old_wire != new_wire, f"{label}: ambiguous transition fixture")
            await change()
            await wait_for(lambda: any(matches(row["hex"]) for row in rows[start:]))
            anchor = next(row for row in rows[start:] if matches(row["hex"]))
            await wait_for(lambda: packets[-1]["at"] >= anchor["at"])
            for row in packets[offset:]:
                expected = old_wire if row["at"] < anchor["at"] else new_wire
                require(row["hex"] == expected, f"{label}: crossed {topic} boundary {anchor}: {row}")
            checks.append(dict(name=label, offset=offset, count=len(packets) - offset, topic=topic,
                               boundary=anchor["at"], before=old_wire, after=new_wire))

        async def select(robot, rate=ZERO, marker=None):
            await transition(f"switch to {robot}", STATIC, lambda raw: static_fields(raw).get("robot_id") == robot,
                             lambda: command("set_current_robot", robot_id=robot), infantry(rate, marker))
            view = await state()
            require(view["currentRobotId"] == robot, f"could not select {robot}")
            static.setdefault(robot, view["robotStaticStatus"])
            require(static[robot]["robot_id"] == robot, f"wrong static identity for {robot}")

        async def edit(*, draft=None, reject=False, **fields):
            expected = draft or context(await state())
            reply = await command("send_robot_dynamic_status", ok=not reject, **expected, **fields)
            if reject:
                require(reply.get("error"), f"no rejection reason for {fields}")

        async def expect(label, robot, rate, marker=None, *, round_id=1, count=2):
            view = await state()
            wire = infantry(rate, marker)
            sample = RobotDynamicStatus.FromString(bytes.fromhex(wire))
            expected = {field.name: value for field, value in sample.ListFields()}
            require(sample.HasField(FIELD) == bool(rate), f"{label}: incorrect optional field presence")
            require(view["currentRobotId"] == robot and view["gameStatus"]["current_round"] == round_id,
                    f"{label}: wrong robot or round: {context(view)}")
            require(view["robotDynamicStatus"] == expected, f"{label}: wrong HTTP sample {view['robotDynamicStatus']}")
            require(view["robotStaticStatus"] == static[robot], f"{label}: static sample changed")
            start = len(packets)
            await wait_for(lambda: len(packets) >= start + count)
            rows = packets[start:start + count]
            require(all(row["hex"] == wire for row in rows), f"{label}: expected {wire}, got {rows}")
            require(static_fields(concurrent[STATIC][-1]["hex"]) == static[robot], f"{label}: wrong MQTT identity")
            checks.append(dict(name=label, robot=robot, round=round_id, offset=start, count=count, hex=wire))
            if count >= 21:
                gaps = [b["at"] - a["at"] for a, b in zip(rows, rows[1:])]
                mean = sum(gaps) / len(gaps)
                require(.095 <= mean <= .105, f"{robot}: expected 10 Hz, got intervals {gaps}")
                checks[-1]["intervalsSeconds"] = gaps
                timings[robot] = mean
            return context(view)

        saved = {}
        for robot, marker in ((3, 27), (103, 39)):
            await select(robot)
            await expect("opening zero", robot, ZERO)
            await edit(**{FIELD: 12.5})
            draft = await expect("positive", robot, TWELVE_HALF)
            await edit(current_buffer_energy=marker, current_heat=8.5)
            await expect("missing key keeps rate", robot, TWELVE_HALF, marker)
            await edit(draft=draft, **{FIELD: None})
            await expect("null omits only tag 3 and keeps concurrent edits", robot, MISSING, marker)
            await edit(**{FIELD: 0})
            await expect("explicit zero restores tag 3", robot, ZERO, marker)
            await edit(**{FIELD: "1e-45"})
            await expect("minimum positive float32", robot, MINIMUM, marker)
            await edit(**{FIELD: "3.4028235e38"})
            await expect("maximum finite float32", robot, MAXIMUM, marker)
            await edit(**{FIELD: 0.1})
            saved[robot] = await expect("rounded decimal at 10 Hz", robot, TENTH, marker, count=21)
            for bad in (-1, True, "", "NaN", "Infinity", "1e-999", "1e-46", "3.5e38", "1_2", [], {}):
                await edit(reject=True, current_buffer_energy=7, **{FIELD: bad})
                await expect(f"reject whole edit {bad!r}", robot, TENTH, marker, count=1)
            if robot == 3:
                await edit(**{FIELD: None})
                saved[robot] = await expect("red omitted before switch", robot, MISSING, marker)

        await select(3, MISSING, 27)
        await edit(draft=saved[3], reject=True, **{FIELD: 1})
        await expect("red omission survives switch and stale edit", 3, MISSING, 27)
        await select(103, TENTH, 39)
        await edit(draft=saved[103], reject=True, **{FIELD: None})
        await expect("blue rate survives switch and stale clear", 103, TENTH, 39)
        await command("set_round_config", current_round=2)
        before_reset = await expect("manual round correction", 103, TENTH, 39, round_id=2)
        await command("reset_all")
        await edit(draft=before_reset, reject=True, **{FIELD: 1})
        await expect("same-round reset", 103, ZERO, round_id=2)
        await edit(**{FIELD: 12.5})
        await expect("distinct sample before returning to red", 103, TWELVE_HALF, round_id=2)
        await select(3)
        await expect("same-round reset restores omitted field", 3, ZERO, round_id=2)
        await edit(**{FIELD: 12.5})
        before_round = await expect("before normal round change", 3, TWELVE_HALF, round_id=2)
        await command("set_match_stage", stage=5)
        await transition("next round", "GameStatus", lambda raw: GameStatus.FromString(bytes.fromhex(raw)).current_round == 3,
                         lambda: command("start"), infantry(ZERO, None))
        await edit(draft=before_round, reject=True, **{FIELD: None})
        await expect("normal next round", 3, ZERO, round_id=3)

        # The compatibility command calls its zero-based team index "robot_id".
        view = await state()
        index = view["robotIds"].index(3)
        team = view["globalUnitStatus"]
        detail = dict(robot_id=index, level=team["robot_level"][index], heat=0,
                      power=team["robot_power"][index], bullets=team["robot_bullets"][index])
        await command("set_robot_detail", **detail, fire_rate="12.5")
        await expect("legacy detail keeps fraction", 3, TWELVE_HALF, round_id=3)
        await command("set_robot_detail", **detail)
        await expect("legacy detail without rate preserves fraction", 3, TWELVE_HALF, round_id=3)

        def detail_values(view):
            values = view["globalUnitStatus"]
            return [values[key][index] for key in ("robot_level", "robot_heat", "robot_heat_manual_hold",
                                                    "robot_power", "robot_fire_rate", "robot_bullets")]

        original = detail_values(await state())
        for bad in (None, -1, "1e-999", "Inf", "1_2", True):
            reply = await command("set_robot_detail", ok=False, robot_id=index, level=2, heat=12,
                                  hold_heat=True, power=7, bullets=13, fire_rate=bad)
            require(reply.get("error"), f"no legacy rejection reason for {bad!r}")
            require(detail_values(await state()) == original, f"legacy partial write for {bad!r}")
            await expect(f"legacy rejects {bad!r}", 3, TWELVE_HALF, round_id=3, count=1)
        await edit(**{FIELD: None})
        await command("set_robot_detail", **detail, fire_rate=13.375)
        require(detail_values(await state())[4] == 13.375, "missing legacy sample update")
        await expect("team edit cannot restore omitted tag", 3, MISSING, round_id=3)

    for port in ports:
        check_closed(port)
    for row in packets:
        require(row["clientId"] == source and row["topic"] == DYNAMIC and row["qos"] == 1 and not row["retain"],
                f"unexpected simulator publication {row}")
    return dict(passed=True, published=len(packets), checks=len(checks), meanIntervalsSeconds=timings,
                qos=1, retain=False, closedPorts=ports)


if __name__ == "__main__":
    run_publication_check("AT-020/062/063", "fire-rate-publish", verify)
