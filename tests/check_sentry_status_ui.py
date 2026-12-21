"""AT-049/062/063. Two Edge editors and an independent observer on a loopback simulator."""

import argparse
import asyncio
from contextlib import contextmanager, nullcontext, redirect_stderr, redirect_stdout
from datetime import datetime
import json
from pathlib import Path
import socket
import subprocess
import sys
from threading import Event
from urllib.parse import urlsplit

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from simulator.tools.smoke_test import require, run_smoke
from static_limits import check_closed


@contextmanager
def observer(host, port, directory, *, topics=("SentryStatusSync", "SentryCtrlCommand", "SentryCtrlResult"),
             client_id="sentry_ui_observer"):
    ready, grants = Event(), []
    peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, reconnect_on_failure=False)

    def subscribe(client, _data, _flags, _reason, _props):
        client.subscribe([(topic, 0) for topic in topics])

    def subscribed(_client, _data, _mid, codes, _props):
        grants.extend(code.value for code in codes)
        ready.set()

    with (directory / "subscriber.jsonl").open("w", encoding="utf-8", buffering=1) as log:
        def receive(_client, _data, message):
            log.write(json.dumps(dict(topic=message.topic, hex=message.payload.hex(),
                                      qos=message.qos, retain=message.retain)) + "\n")

        peer.on_connect, peer.on_subscribe, peer.on_message = subscribe, subscribed, receive
        peer.connect(host, port)
        peer.loop_start()
        try:
            require(ready.wait(6) and grants == [0] * len(topics), f"Observer subscriptions failed: {grants}")
            yield
            require(peer.is_connected(), "MQTT observer disconnected during browser exercise")
        finally:
            peer.disconnect()
            peer.loop_stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-mqtt", action="store_true", help="exercise editing without a broker")
    args = parser.parse_args()
    directory = ROOT / "logs" / datetime.now().strftime("check-sentry-status-ui-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    print(f"AT-049/062/063 evidence: {directory}", flush=True)
    result, ports = {"passed": False}, []

    def exercise(url, host, mqtt_port, _videos):
        ports.extend((urlsplit(url).port, mqtt_port))
        mode = "offline" if args.no_mqtt else "online"
        with nullcontext() if args.no_mqtt else observer(host, mqtt_port, directory):
            subprocess.run(["node", "tests/sentry_status_form.cjs", url, str(directory), mode], cwd=ROOT, check=True)

    try:
        with (directory / "service.log").open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
            if args.no_mqtt:
                # Keep the port reserved but not listening for the duration of the offline exercise.
                with socket.socket() as reserved:
                    reserved.bind(("127.0.0.1", 0))
                    asyncio.run(run_smoke(mqtt_port=reserved.getsockname()[1], exercise=exercise))
            else:
                asyncio.run(run_smoke(exercise=exercise))
        for port in ports:
            check_closed(port)
        result.update(json.loads((directory / "browser.json").read_text(encoding="utf-8")))
        if not args.no_mqtt:
            rows = [json.loads(line) for line in (directory / "subscriber.jsonl").read_text().splitlines()]
            require(rows and all(row["topic"] == "SentryStatusSync" and row["qos"] == 0 and not row["retain"]
                                 for row in rows), f"Unexpected command, result or status delivery: {rows}")
            result.update(statusDeliveries=len(rows), emptyPackets=sum(not row["hex"] for row in rows))
        result.update(passed=True, closedPorts=ports)
    finally:
        (directory / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                                 encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
