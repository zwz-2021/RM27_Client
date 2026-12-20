"""AT-035/043. Compare the C++ interval decision with independently timed loopback requests."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial
import subprocess
from urllib.parse import urlsplit

from amqtt.broker import Broker
import paho.mqtt.client as mqtt

from check_heavy_control_mqtt import qt_probe
from check_hevc_decode import json_file
from check_map_click_cmd_receive import RED, TOPIC, Trace, confirmed, snapshot
from check_mqtt_receive import require
from check_robot_module_status import console_service
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed


# §1.3.1 and §2.2.18. Broadcast list omission is a fixture choice only.
# The second source addresses just its own robot 7, changing the target.
CASES = (
    ("gunner", 6, 500_000_000, (RED[0], "08011801206b3002", "0802180330013d0000803f4500000040")),
    ("semi-automatic", 7, 3_000_000_000,
     ("0800120707000000000000180130013d000000004500007041", "0800120707000000000000180220653002")),
)


@asynccontextmanager
async def clock(directory, configuration, source, actions):
    binary, env = qt_probe(configuration, "RM27_MapClickIntervalCheck.exe")
    with (directory / f"{source}.log").open("wb") as errors:
        process = await asyncio.create_subprocess_exec(
            str(binary), "--" + source, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=errors, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        async def ask(command, expected, wire=None):
            process.stdin.write((command + "\n").encode("ascii"))
            async with asyncio.timeout(8):
                await process.stdin.drain()
                line = await process.stdout.readline()
            require(line, f"{source} exited during {command}, see {errors.name}")
            status, timestamp = line.decode("ascii").split()
            actions.append(dict(source=source, command=command, status=status, ns=int(timestamp), hex=wire))
            require(status == expected, f"{source} {command}: expected {expected}, got {status}")
            return int(timestamp)

        try:
            yield ask
            process.stdin.close()
            require(await asyncio.wait_for(process.wait(), 8) == 0, f"{source} failed, see {errors.name}")
            require(not await process.stdout.read(), f"{source} produced an unrequested decision")
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()


async def exercise(directory, configuration):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{Trace.__module__}.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    actions, seen, expected, intervals = [], [], [], {}
    async with AsyncExitStack() as services:
        for name, data in (("broker", rows), ("decisions", actions), ("callbacks", seen)):
            services.callback(json_file, directory / f"{name}.json", data)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, select, state, app = await services.enter_async_context(console_service(port, include_app=True))
        receiver = app.fastapi_app.state.simulator.mqtt_publisher
        await wait_for(lambda: confirmed(rows, receiver.client_id))
        forward = receiver.client.on_message

        def capture(client, userdata, msg):
            forward(client, userdata, msg)
            seen.append(dict(topic=msg.topic, hex=msg.payload.hex(), qos=msg.qos, retain=msg.retain))

        services.callback(setattr, receiver.client, "on_message", forward)
        receiver.client.on_message = capture
        async with clock(directory, configuration, "unknown", actions) as ask:
            await ask("start", "unknown", RED[0])
            await ask("finish", "inactive")

        for source, robot, limit, wires in CASES:
            await select("set_current_robot", robot_id=robot)
            before = snapshot(await state())
            require(before["robot"] == robot, "Simulator did not select the fixture robot")
            sender_id = "interval_fixture_" + source
            sender = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=sender_id, reconnect_on_failure=False)
            await asyncio.to_thread(sender.connect, "127.0.0.1", port)
            services.push_async_callback(asyncio.to_thread, sender.loop_stop)
            services.push_async_callback(asyncio.to_thread, sender.disconnect)
            sender.loop_start()
            await wait_for(sender.is_connected)
            finish = None
            gaps = []
            async with clock(directory, configuration, source, actions) as ask:
                for i, wire in enumerate(wires):
                    start = await ask("start", "started", wire)
                    if finish is not None:
                        gaps.append(start - finish)
                        require(gaps[-1] >= limit, f"{source} started too soon after completion")
                    expected.append((sender_id, wire))
                    result = sender.publish(TOPIC, bytes.fromhex(wire), qos=0, retain=False)
                    await asyncio.to_thread(result.wait_for_publish, timeout=4)
                    require(result.is_published(), f"{source} did not submit request")
                    await wait_for(lambda: len(seen) >= len(expected))
                    if source == "gunner" and i == 0:
                        # Keep this handoff open beyond a full interval.
                        await asyncio.sleep(.55)
                    alternate = wires[(i + 1) % len(wires)]
                    await ask("start", "busy", alternate)
                    finish = await ask("finish", "finished")
                    early = await ask("start", "too-soon", alternate)
                    require(start <= finish <= early < finish + limit, f"{source} invalid decision times")
                    await asyncio.sleep(limit / 1e9 + .05)
                # Observe silence after the final rejected action, including the server's 1 Hz period.
                await asyncio.sleep(1.05)
            require(snapshot(await state()) == before, f"{source} changed the seat, round or marker receipt")
            intervals[source] = dict(localGapsNs=gaps)

    ports = [port, urlsplit(url).port]
    for target in ports:
        check_closed(target)
    tx = [r for r in rows if r["kind"] == "client-publish"]
    rx = [r for r in rows if r["kind"] == "broker-publish"]
    for (sender_id, wire), sent, received, callback in zip(expected, tx, rx, seen, strict=True):
        require(sent["clientId"] == sender_id and received["clientId"] == receiver.client_id, "Wrong route")
        for event in (sent, received, callback):
            require(event["topic"] == TOPIC and event["hex"] == wire and event["qos"] == 0
                    and not event["retain"], f"Unexpected packet {event}")
    for source, _, limit, wires in CASES:
        times = [r["at"] for r in tx if r["clientId"] == "interval_fixture_" + source]
        gaps = [b - a for a, b in zip(times, times[1:])]
        require(len(times) == len(wires) and min(gaps) >= limit / 1e9, f"{source} broker gaps {gaps}")
        intervals[source]["brokerGapsSeconds"] = gaps
    return dict(passed=True, configuration=configuration, samples=len(tx), intervals=intervals,
                denied=sum(r["command"] == "start" and r["status"] != "started" for r in actions),
                closedPorts=ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-035/043", "map-click-interval", partial(exercise, **vars(parser.parse_args())))
