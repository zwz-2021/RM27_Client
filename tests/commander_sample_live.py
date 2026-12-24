"""Shared browser actions, hand-written bytes and real seat readouts at 1 Hz."""
import asyncio
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from time import monotonic

from check_mqtt_receive import require
from check_rune_live import publications
from commander_live import COMMANDERS, ReadOnlyPair
from seat_sample_live import inspect_wire
from simulator_publications import wait_for
from static_limits import STATIC, static_fields


@dataclass(frozen=True)
class PeriodicPanel:
    pair: ReadOnlyPair
    name: str
    topic: str
    fields: tuple[str, ...]
    text: dict[str, tuple[str, ...]]
    observe: Callable[..., Awaitable[dict]]
    state_key: str = ""

    @property
    def empty(self):
        return ("—",) * len(self.fields)

    async def snapshot(self, window):
        view = await window.action(self.name + "Snapshot")
        values = tuple(view[key] for key in self.fields)
        return view, view[self.name + "Freshness"], values

    async def expiry(self, window, rows, step, previous, check_other):
        # Observe the change while the 5 Hz game and 1 Hz identity continue.
        # The window read has nonzero latency. Record both ends, relative to
        # the last broker delivery to this specific seat.
        last = publications(rows, self.topic, step["robot"])[-1]
        samples = step["expiry"] = []
        async with asyncio.timeout(7):
            while True:
                before = monotonic()
                view, status, values = await self.snapshot(window)
                start, end = round(before - last["at"], 4), round(monotonic() - last["at"], 4)
                if check_other:
                    check_other(view)
                samples.append(dict(start=start, end=end, status=status, values=values))
                if status == "已过期":
                    require(values == self.empty and len(samples) > 1 and 2.9 <= end <= 5,
                            f"unexpected expiry after last delivery: {samples}")
                    return
                require(status == "已收到" and values == self.text[previous] and start < 3.5,
                        f"unexpected values before expiry: {samples}")
                await asyncio.sleep(.06)

    async def disconnect(self, window, broker, rows, step, previous):
        # The form has just been cleared. Qt should still show the last fresh
        # report until the connection is actually lost.
        robot = str(step["robot"])
        old = broker.sessions[robot][1]
        await self.observe(window, step["name"] + "-before", self.text[previous], "已收到")
        step["disconnect"] = len(rows)
        await old.writer.close()
        await self.observe(window, step["name"] + "-waiting", connection="等待重连")
        await wait_for(lambda: robot in broker.sessions and broker.sessions[robot][1] not in (None, old))
        await self.observe(window, step["name"] + "-resubscribed")
        require(not publications(rows[step["settled"]:], self.topic), "unexpected report during reconnect")
        step["reconnected"] = len(rows)

    async def read_window(self, window, robot, step, expired):
        active = robot == step["robot"]
        status = "未收到"
        if not active:
            status = "身份不符"
        elif step["wire"] is not None:
            status = "已收到"
        elif expired:
            status = "已过期"
        values = self.text[step["wire"]] if status == "已收到" else self.empty
        await self.observe(window, step["name"], values, status,
                           identityValue=f"^ID {robot} · {self.pair.identity}$" if active else "^—$",
                           gameSummary=rf"^局号 {step['round']} / 3\s")

    def first_delivery(self, rows, step):
        # The two clients receive identical bytes. Ignore the last tick on the
        # old identity even if its report happens to have the same payload.
        owner = None
        for row in rows[step["before"]:]:
            if row["clientId"] != str(step["robot"]) or row["kind"] != "broker-publish":
                continue
            if row["topic"] == STATIC:
                owner = static_fields(row["hex"])["robot_id"]
            elif row["topic"] == self.topic and owner == step["robot"] and row["hex"] == step["wire"]:
                return row["at"]
        raise AssertionError(f"{step['name']}: no matching delivery")

    @asynccontextmanager
    async def watch_switch(self, windows, rows, step, previous):
        """Sample both panels from the browser click through a complete new tick."""
        if not previous or (previous["robot"], previous["round"]) == (step["robot"], step["round"]):
            yield
            return
        readings = step["transition"] = {str(robot): [] for robot in windows}
        stop = asyncio.Event()

        async def watch(window, robot):
            while not stop.is_set():
                start = monotonic()
                view, status, values = await self.snapshot(window)
                identity = view["identityValue"]
                game = view["gameSummary"].split(" · ")[0].strip()
                readings[str(robot)].append(dict(start=start, end=monotonic(), game=game, identity=identity,
                                                 status=status, values=values))
                if status == "已收到":
                    allowed = [self.text[s["wire"]] for s in (previous, step)
                               if s["robot"] == robot and s["wire"] is not None and game == f"局号 {s['round']} / 3"]
                    require(identity == f"ID {robot} · {self.pair.identity}" and values in allowed, f"{robot}: wrong seat or round {view}")
                else:
                    require(values == self.empty, f"{robot}: unbound values {view}")
                await asyncio.sleep(.05)

        async with asyncio.TaskGroup() as group:
            for robot, window in windows.items():
                group.create_task(watch(window, robot))
            try:
                yield
                if previous["robot"] != step["robot"] and step["wire"] is not None:
                    selected = readings[str(step["robot"])]
                    await wait_for(lambda: any(r["status"] == "已收到" for r in selected))
                    first = next(r["end"] for r in selected if r["status"] == "已收到")
                    delivery = self.first_delivery(rows, step)
                    require(first >= delivery, f"{step['name']}: restored an old value before the new delivery")
                    step["firstReadAfterDelivery"] = round(first - delivery, 5)
            finally:
                stop.set()
        require(all(readings.values()), f"missing transition observations at {step['name']}")

    def steps(self, submit, state, windows, broker, rows, steps):
        robots = self.pair.robots
        key = self.state_key or self.name + "Status"
        selected, current = robots[0], 1
        samples = dict.fromkeys(robots)

        async def run(name, report=None, *, robot=None, next_round=False, expire=False, reconnect=False, count=1,
                      check_other=None, inspect_action="inspect"):
            nonlocal selected, current
            before = len(rows)
            print(f"Checking {name}", flush=True)
            action = inspect_action
            if robot is not None:
                selected = robot
            if next_round:
                current += 1
                samples.update(dict.fromkeys(robots))
            if report is not None or expire or reconnect:
                action = "save" if report is not None else "clear"
                samples[selected] = report
            sample, wire = samples[selected] or (None, None)
            step = dict(name=name, robot=selected, round=current, wire=wire, before=before, action=action)
            steps.append(step)
            async with self.watch_switch(windows, rows, step, steps[-2] if len(steps) > 1 else None):
                if robot is not None:
                    await submit("seat", {"to": selected})
                if next_round:
                    await submit("round", {"to": current, "total": 3})
                form = dict(action=action, step=name, robot=selected, round=current, sample=sample)
                await submit(self.name + "-live", form)
                web = await state()
                saved = web[key + "Sample"]
                require((web["currentRobotId"], web["gameStatus"]["current_round"], saved, web["mqttConnected"])
                        == (selected, current, sample, True)
                        and all(type(saved[k]) is type(v) for k, v in (sample or {}).items()),
                        f"wrong HTTP state at {name}")
                step.update(settled=len(rows), saved=saved, generation=web[key + "Generation"])
                window = windows[selected]
                if reconnect:
                    await self.disconnect(window, broker, rows, step, steps[-2]["wire"])
                async with asyncio.TaskGroup() as group:
                    group.create_task(inspect_wire(rows, step, count, self.topic, robots))
                    if expire:
                        group.create_task(self.expiry(window, rows, step, steps[-2]["wire"], check_other))
            async with asyncio.TaskGroup() as group:
                for seat, client in windows.items():
                    group.create_task(self.read_window(client, seat, step, expire))
            await self.pair.capture(window, name)
            return step

        return run


CommanderPanel = partial(PeriodicPanel, COMMANDERS)
