"""AT-020/062/063: an ordinary Edge editor, a second console and real MQTT publications."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
import json
from unittest.mock import patch
from urllib.parse import urlsplit

from check_fire_rate_publish import FIELD, MAXIMUM, MINIMUM, MISSING, TENTH, TWELVE_HALF, ZERO, context, infantry
from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, require
from simulator.protocol.rm27_base_pb2 import RobotDynamicStatus
from simulator_publications import publication_console, run_publication_check, wait_for
from static_limits import DYNAMIC, STATIC, check_closed, static_fields


# Decimal text identifying precisely the same binary32 samples as the independent tag bytes.
DISPLAY = {ZERO: "0", TENTH: "0.1", TWELVE_HALF: "12.5", MINIMUM: "1e-45", MAXIMUM: "3.4028235e+38", MISSING: "—"}
COMMAND = "send_robot_dynamic_status"


@asynccontextmanager
async def browser(url, directory):
    log = directory / "browser-driver.log"
    with log.open("wb") as errors:
        driver = await asyncio.create_subprocess_exec(
            "node", str(ROOT / "tests" / "fire_rate_console.cjs"), url, str(directory),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=errors)

        async def expect(reply):
            actual = await asyncio.wait_for(driver.stdout.readline(), 30)
            require(actual.strip() == reply, f"Unexpected response {actual!r}, see {log}")

        async def ui(action, **values):
            driver.stdin.write((json.dumps(dict(action=action, **values)) + "\n").encode())
            await driver.stdin.drain()
            await expect(b"ok")

        try:
            await expect(b"ready")
            yield ui
        finally:
            driver.stdin.close()
            try:
                await asyncio.wait_for(driver.wait(), 30)
            except TimeoutError:
                driver.kill()
                await driver.wait()
                raise
        require(driver.returncode == 0, f"Edge driver failed, see {log}")


async def verify(directory):
    checks, writes, static = [], [], []
    expected = []
    async with publication_console(directory, checks, DYNAMIC, additional={STATIC: static}) as session:
        services, url, command, state, app, packets = session
        publisher = app.fastapi_app.state.simulator.mqtt_publisher
        ports = [publisher.broker_port, urlsplit(url).port]
        source = publisher.client_id
        sio = app.engineio_server
        handlers = sio.handlers["/"]
        referee_ids = set(sio.manager.get_participants("/", None))

        async def close_page():
            # Finish the Socket.IO close handshake before Edge exits. Abrupt TCP
            # resets can leave a Windows Proactor server waiting on a dead socket.
            clients = set(sio.manager.get_participants("/", None)) - referee_ids
            require(len(clients) == 1, f"Expected one active browser, found {clients}")
            sid, engine_id = clients.pop()
            await sio.disconnect(sid)
            await wait_for(lambda: engine_id not in sio.eio.sockets)
            require(set(sio.manager.get_participants("/", None)) == referee_ids, "Referee connection changed")

        original = handlers["referee_command"]

        async def observe(sid, data):
            # Record actual incoming requests, including the second referee's corrections.
            if data["command"] == COMMAND:
                writes.append(data.copy())
            return await original(sid, data)

        editor = await services.enter_async_context(AsyncExitStack())
        editor.callback(json_file, directory / "commands.json", writes)
        editor.enter_context(patch.dict(handlers, referee_command=observe))
        ui = await editor.enter_async_context(browser(url, directory))

        async def edit(fields, *, second=False, **inputs):
            current = context(await state())
            expected.append(dict(command=COMMAND, **current, **fields))
            if second:
                await command(COMMAND, **current, **fields)
            else:
                await ui("save", **inputs)
            require(writes == expected, f"Unexpected edit, expected {expected[-1]}, received {writes[-2:]}")

        async def read(label, robot, rate, marker, *, draft=None, energy=None, capture=None, round_id=1):
            text = "" if rate == MISSING else DISPLAY[rate]
            await ui("read", robot=robot, raw=draft if draft is not None else text,
                     energy=energy if energy is not None else marker or 60, saved=DISPLAY[rate],
                     pending=draft is not None or energy is not None, capture=capture)
            view = await state()
            wire = infantry(rate, marker)
            sample = RobotDynamicStatus.FromString(bytes.fromhex(wire))
            require(view["currentRobotId"] == robot and view["gameStatus"]["current_round"] == round_id,
                    f"{label}: wrong context {context(view)}")
            require(view["robotDynamicStatus"] == {field.name: value for field, value in sample.ListFields()},
                    f"{label}: unexpected HTTP sample {view['robotDynamicStatus']}")
            await wait_for(lambda: static and static_fields(static[-1]["hex"]).get("robot_id") == robot)
            start = len(packets)
            await wait_for(lambda: len(packets) >= start + 2)
            rows = packets[start:start + 2]
            require(all(row["hex"] == wire for row in rows), f"{label}: expected {wire}, got {rows}")
            require(writes == expected, f"{label}: an unrequested write was sent {writes[-1:]}")
            checks.append(dict(label=label, **context(view), hex=wire, offset=start, count=2, draft=draft,
                               pendingEnergy=energy, writes=len(writes), capture=capture))

        for robot, marker in ((3, 27), (103, 39)):
            await ui("select", robot=robot)
            await read("clean seat", robot, ZERO, None)
            await ui("draft", raw="12.5")
            await edit(dict(current_buffer_energy=marker, current_heat=8.5), second=True)
            await read("draft across updated heat and energy", robot, ZERO, marker, draft="12.5")
            await edit({FIELD: "12.5"})
            await read("submit without stale neighbors", robot, TWELVE_HALF, marker)
            for raw, rate in (("0.1", TENTH), ("1e-45", MINIMUM), ("3.4028235e38", MAXIMUM),
                              ("", MISSING), ("0", ZERO)):
                await edit({FIELD: raw or None}, raw=raw)
                await read("save " + (raw or "omission"), robot, rate, marker,
                           capture=f"omitted-{robot}" if not raw else None)
            # Keep a second valid draft alongside a malformed float. Neither field may be sent.
            for raw in ("-1", " ", "1_2", "NaN", "Infinity", "1e-999", "1e-46", "3.5e38"):
                await ui("reject", raw=raw, energy=47, capture=f"invalid-{robot}" if raw == "1e-999" else None)
                await read("reject " + repr(raw), robot, ZERO, marker, draft=raw, energy=47)
            await edit({FIELD: "0.1", "current_buffer_energy": 47}, raw="0.1")
            await read("correct both drafts", robot, TENTH, 47, capture=f"corrected-{robot}")
            await ui("draft", energy=marker)
            await edit({FIELD: 12.5}, second=True)
            await read("live rate during energy edit", robot, TWELVE_HALF, 47, energy=marker)
            await edit(dict(current_buffer_energy=marker))
            await read("edit energy without reverting rate", robot, TWELVE_HALF, marker)
            await ui("draft", raw="88")

        await command("set_round_config", current_round=2)
        await read("round change drops draft", 103, TWELVE_HALF, 39, round_id=2)
        await ui("draft", raw="77")
        await ui("offline")
        await command("set_current_robot", robot_id=3)
        await edit({FIELD: None}, second=True)
        await ui("online")
        await read("reconnect to corrected seat", 3, MISSING, 27, round_id=2)
        await edit({FIELD: "0"}, raw="0")
        await read("edit after reconnect", 3, ZERO, 27, round_id=2)
        await close_page()
        await ui("disconnected")
        await editor.aclose()
        published = len(packets)

        # The compatibility controls use another page and the unmodified server handlers.
        log = directory / "details-driver.log"
        with log.open("wb") as output:
            process = await asyncio.create_subprocess_exec(
                "node", str(ROOT / "tests" / "fire_rate_details.cjs"), url, str(directory),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=output)
            try:
                async with asyncio.timeout(120):
                    # Use the existing referee connection for concurrent corrections.
                    # The browser still edits the actual page via its own Socket.IO client.
                    while line := await process.stdout.readline():
                        request = json.loads(line)
                        if request["command"] == "close_page":
                            await close_page()
                            reply = {"ok": True}
                        elif request["command"] == "state":
                            current = await state()
                            reply = {key: current[key] for key in ("currentRobotId", "robotIds", "globalUnitStatus",
                                                                  "robotDynamicStatus", "robotDynamicStatusGeneration")}
                        else:
                            reply = await command(request["command"], **request["fields"])
                        process.stdin.write((json.dumps(reply) + "\n").encode())
                        await process.stdin.drain()
                    code = await process.wait()
            finally:
                process.stdin.close()
                if process.returncode is None:
                    process.kill()
                    await process.wait()
        require(code == 0, f"Compatibility editor failed, see {log}")
        details = json.loads((directory / "details.json").read_text(encoding="utf-8"))
        require(details.get("passed"), f"Compatibility checks failed: {details}")

    for port in ports:
        check_closed(port)
    require(writes == expected, "Unexpected final command")
    require(all(row["clientId"] == source and row["qos"] == 1 and not row["retain"] for row in packets[:published]),
            "Unexpected dynamic publisher or MQTT flags")
    return dict(passed=True, checks=len(checks), dynamicCommands=len(writes), published=published,
                captures=len(list(directory.glob("*.png"))), detailChecks=len(details["checks"]),
                detailCommands=len(details["commands"]), closedPorts=ports)


if __name__ == "__main__":
    run_publication_check("AT-020/062/063", "fire-rate-console", verify)
