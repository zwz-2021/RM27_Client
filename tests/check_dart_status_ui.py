"""AT-051/062/063. Two real Edge pages editing the simulator's independent dart fixture."""
import argparse
from contextlib import nullcontext
from functools import partial
import json
import socket
import subprocess
from urllib.parse import urlsplit

from check_sentry_status_ui import ROOT, observer
from simulator.tools.smoke_test import require, run_smoke
from simulator_publications import run_publication_check
from static_limits import check_closed


TOPIC = "DartSelectTargetStatusSync"
TOPICS = (TOPIC, "DartCommand", "Event", "SentryStatusSync")


async def exercise(directory, *, offline):
    ports = []

    def browser(url, host, port, _videos):
        ports.extend((urlsplit(url).port, port))
        with nullcontext() if offline else observer(host, port, directory, topics=TOPICS, client_id="dart_ui_observer"):
            subprocess.run(["node", "tests/dart_status_form.cjs", url, str(directory),
                            "offline" if offline else "online"], cwd=ROOT, check=True, timeout=180)

    if offline:
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            await run_smoke(mqtt_port=reserved.getsockname()[1], exercise=browser)
    else:
        await run_smoke(exercise=browser)
    for port in ports:
        check_closed(port)
    result = json.loads((directory / "browser.json").read_text(encoding="utf-8"))
    require(result["mqttConnected"] is (not offline), f"wrong browser mode: {result}")
    if not offline:
        rows = [json.loads(line) for line in (directory / "subscriber.jsonl").read_text().splitlines()]
        reports = [r["hex"] for r in rows if r["topic"] == TOPIC]
        posture = [r["hex"] for r in rows if r["topic"] == "SentryStatusSync"]
        require(all(r["qos"] == 0 and not r["retain"] for r in rows), "wrong MQTT delivery flags")
        require(len(reports) + len(posture) == len(rows), "unexpected dart request or event")
        require(reports and "" in reports and set(posture) == {"0803"}, "missing empty report or independent posture")
        result.update(statusDeliveries=len(reports), emptyPackets=reports.count(""), posture=len(posture))
    return dict(result, passed=True, closedPorts=ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-mqtt", action="store_true", help="exercise editing without a Broker")
    run_publication_check("AT-051/062/063", "dart-status-ui",
                          partial(exercise, offline=parser.parse_args().no_mqtt))
