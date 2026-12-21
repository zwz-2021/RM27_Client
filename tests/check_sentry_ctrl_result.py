"""AT-006/050/062/063. Manual demo results via Socket.IO, HTTP and an isolated MQTT observer."""
import asyncio
from contextlib import AsyncExitStack
from urllib.parse import urlsplit

from amqtt.broker import Broker
import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import require
from check_robot_module_status import console_service
from check_sentry_ctrl_receive import check_result_order, check_status, confirmed, snapshot
from check_sentry_status_publish import BLUE, COMMAND, RED, RESULT, TOPIC as STATUS, wait_ctrl_ready
from simulator.tools.smoke_test import check_stopped
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed


OBSERVER = "isolated_sentry_demo_observer"
ACTION = "send_sentry_ctrl_result"


def draft(view, number=8, code=0):
    return dict(command_id=number, result_code=code, expected_generation=view["sentryCtrlGeneration"],
                expected_mqtt_generation=view["mqttGeneration"])


def invalid_forms(valid):
    for key in valid:
        yield {k: v for k, v in valid.items() if k != key}
    yield dict(valid, extra=True)
    for key, bad in (
            ("command_id", (None, True, 7.0, 7.8, "7", [], {}, -1, 0, 2, 13, 4294967295, 4294967303)),
            ("result_code", (None, False, True, 0.0, 0.9, "0", [], {}, -1, 4294967296)),
            ("expected_generation", (None, "outdated")),
            ("expected_mqtt_generation", (None, True, float(valid["expected_mqtt_generation"])))):
        for value in bad:
            yield {**valid, key: value}


async def exercise(directory):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_sentry_ctrl_receive.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    checks, observed, expected, grants = [], [], [], []
    async with AsyncExitStack() as services:
        for name, data in (("broker", rows), ("subscriber", observed), ("checks", checks)):
            services.callback(json_file, directory / f"{name}.json", data)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, command, state, app = await services.enter_async_context(console_service(port, include_app=True))
        publisher = app.fastapi_app.state.simulator.mqtt_publisher
        source = publisher.client_id
        await wait_for(lambda: confirmed(rows, source))
        peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=OBSERVER, reconnect_on_failure=False)
        peer.on_subscribe = lambda client, data, mid, codes, props: grants.extend(code.value for code in codes)
        peer.on_message = lambda client, data, msg: observed.append(
            dict(topic=msg.topic, wire=msg.payload.hex(), qos=msg.qos, retain=msg.retain))
        await asyncio.to_thread(peer.connect, "127.0.0.1", port)
        services.push_async_callback(asyncio.to_thread, peer.loop_stop)
        services.push_async_callback(asyncio.to_thread, peer.disconnect)
        peer.loop_start()
        await wait_for(peer.is_connected)
        require(peer.subscribe(RESULT, qos=0)[0] == mqtt.MQTT_ERR_SUCCESS, "Result subscription failed")
        await wait_for(lambda: grants == [0])

        def validate_results():
            for kind, client in (("client-publish", source), ("broker-publish", OBSERVER)):
                packets = [r for r in rows if r["kind"] == kind and r["topic"] == RESULT]
                require([r["wire"] for r in packets] == expected
                        and all(r["qos"] == 0 and not r["retain"] and r["clientId"] == client for r in packets),
                        f"Unexpected {kind}: {packets}, expected {expected}")
            require(observed == [dict(topic=RESULT, wire=w, qos=0, retain=False) for w in expected],
                    f"Unexpected subscriber results: {observed}")

        async def submit(name, form, wire=None, posture=None):
            before = snapshot(await state())
            reply = await command(ACTION, ok=wire is not None, **form)
            after = snapshot(await state())
            checks.append(dict(name=name, form=form, reply=reply, before=before, after=after, wire=wire))
            target = before.copy()
            if wire is None:
                require(reply.get("ok") is False and isinstance(reply.get("error"), str) and reply["error"].strip(),
                        f"{name}: expected a rejection reason: {reply}")
            else:
                require(reply.get("ok") is True and reply.get("outcome") == "submitted",
                        f"{name}: missing submission feedback: {reply}")
                target["result"] = dict(command_id=form["command_id"], result_code=form["result_code"])
                if posture is not None:
                    target["demo"] = dict(posture_id=posture, is_weakened=False, is_powered=False)
                expected.append(wire)
                await wait_for(lambda: len(observed) >= len(expected))
            require(after == target, f"{name}: unexpected state {after}, expected {target}")
            validate_results()

        async def select(robot):
            await command("set_current_robot", robot_id=robot)
            view = await state()
            require(view["currentRobotId"] == robot and view["lastSentryCtrlResult"] == {},
                    f"Old result visible on seat {robot}")

        async def sample(fixture):
            view = await state()
            await command("set_sentry_status_sample", sample=fixture[0], expected_robot_id=view["currentRobotId"],
                          expected_round=view["gameStatus"]["current_round"],
                          expected_generation=view["sentryStatusGeneration"])
            require((await state())["sentryStatusSample"] == fixture[0], "Periodic sample was not saved")

        async def two_ticks():
            offset = len(rows)
            await wait_for(lambda: sum(r["kind"] == "client-publish" and r["topic"] == STATUS
                                       for r in rows[offset:]) >= 2)
            validate_results()

        require((await state())["lastSentryCtrlResult"] == {}, "Initial state fabricated a result")
        await select(6)
        await sample(RED)
        await command("set_sentry_status_sync", posture_id=2, is_weakened=True, is_powered=True)
        # §2.2.32. Hand-written bytes independent of the simulator's serializer.
        await submit("success", draft(await wait_ctrl_ready(state), 7, 0), "08071000", 1)
        for form in invalid_forms(draft(await state())):
            await submit("malformed", form)
        await submit("failure", draft(await state(), 8, 1), "08081001")
        await submit("max failure", draft(await state(), 9, 4294967295), "080910ffffffff0f")
        await two_ticks()

        old = draft(await state())
        await select(106)
        await select(6)
        # Keep the rapid round trip. Reject stale forms even after the new context is eligible.
        await wait_ctrl_ready(state)
        await submit("seat changed and back", old)
        await submit("recovery", draft(await state()), "08081000", 2)
        await select(106)
        await sample(BLUE)
        await submit("blue", draft(await wait_ctrl_ready(state), 12, 0), "080c1000", 3)
        old = draft(await state())
        start = len(rows)
        publisher.client.reconnect_delay_set(min_delay=3, max_delay=3)
        await broker._sessions[source][1].writer.close()
        await wait_for(lambda: not publisher.connected)
        await submit("disconnected", old)
        await wait_for(lambda: publisher.connected and confirmed(rows[start:], source))
        view = await wait_ctrl_ready(state)
        require(view["mqttGeneration"] != old["expected_mqtt_generation"], "MQTT epoch unchanged")
        await submit("old connection", old)
        await submit("new connection", draft(await state(), 7, 128), "0807108001")
        await two_ticks()

        old = draft(await state())
        for number in (2, 1):
            await command("set_round_config", current_round=number)
            view = await state()
            require(view["gameStatus"]["current_round"] == number and view["lastSentryCtrlResult"] == {},
                    f"Old result visible in round {number}")
        await wait_ctrl_ready(state)
        await submit("round changed and back", old)
        await submit("non-posture", draft(await state(), 1, 0), "08011000")
        old = draft(await state())
        await command("reset_all")
        require((await state())["lastSentryCtrlResult"] == {}, "Old result visible after reset")
        await wait_ctrl_ready(state)
        await submit("before reset", old)
        await submit("after reset", draft(await state(), 7, 0), "08071000", 1)
        await asyncio.to_thread(publisher.stop)
        check_stopped(publisher)
        await submit("stopped", draft(await state()))
        require(peer.is_connected(), "Observer disconnected before shutdown")

    ports = [port, urlsplit(url).port]
    for target in ports:
        check_closed(target)
    require(not peer.is_connected(), "Observer did not close")
    require([r["clientId"] for r in rows if r["kind"] == "connect"] == [source, OBSERVER, source],
            "Unexpected MQTT connections")
    require(not any(r.get("topic") == COMMAND for r in rows), "Demo fabricated an upstream request")
    validate_results()
    check_result_order(rows, source, (c["before"] for c in checks if c["wire"] is not None))
    return dict(passed=True, checks=len(checks), submitted=len(expected), received=len(observed),
                malformed=sum(c["name"] == "malformed" for c in checks), rejected=len(checks) - len(expected),
                periodicSamples=check_status(rows, source), connections=2, stopped=True, closedPorts=ports)


if __name__ == "__main__":
    run_publication_check("AT-006/050/062/063", "sentry-ctrl-result", exercise)
