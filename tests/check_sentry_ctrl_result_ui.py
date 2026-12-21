"""AT-006/008/011/014/050/062/063. Manual sentry result in Edge with and without MQTT."""

import argparse
from contextlib import nullcontext
from functools import partial
import json
import socket
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import paho.mqtt.client as mqtt
from urllib.parse import urlsplit

from check_sentry_status_ui import ROOT, observer
from simulator.protocol.rm27_base_pb2 import RobotStaticStatus
from simulator.tools.smoke_test import require, run_smoke
from simulator_publications import run_publication_check
from static_limits import check_closed


async def exercise(directory, *, offline):
    ports, refused = [], []
    publish = mqtt.Client.publish

    def publish_fixture(client, topic, payload=None, *args, **kwargs):
        # Reject exactly one local publication. Other topics go through the actual client.
        if topic == "SentryCtrlResult" and payload == bytes.fromhex("0801107b"):
            refused.append(payload.hex())
            return SimpleNamespace(rc=mqtt.MQTT_ERR_NO_CONN)
        receipt = publish(client, topic, payload, *args, **kwargs)
        if topic != "RobotStaticStatus" or RobotStaticStatus.FromString(payload).robot_id != 6:
            return receipt

        # Mask the real PUBACK only for the new seat until Edge checks the draft.
        # The two processes share this run's isolated evidence directory.
        def confirmed():
            if not receipt.is_published():
                return False
            if (directory / "release-identity").is_file():
                return True
            (directory / "held-identity").touch()
            return False

        return SimpleNamespace(rc=receipt.rc, is_published=confirmed, wait_for_publish=receipt.wait_for_publish)

    def browser(url, host, port, _videos):
        ports.extend((urlsplit(url).port, port))
        with nullcontext() if offline else observer(host, port, directory):
            subprocess.run(["node", "tests/sentry_ctrl_result_form.cjs", url, str(directory),
                            "offline" if offline else "online"], cwd=ROOT, check=True)

    # Do not let an unrelated Broker take the offline fixture's port.
    if offline:
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            await run_smoke(mqtt_port=reserved.getsockname()[1], exercise=browser)
    else:
        with patch.object(mqtt.Client, "publish", publish_fixture):
            await run_smoke(exercise=browser)
        require(refused == ["0801107b"], f"Wrong number of simulated submission errors: {refused}")
    for port in ports:
        check_closed(port)
    result = json.loads((directory / "browser.json").read_text(encoding="utf-8"))
    require(result["mqttConnected"] == (not offline), f"Unexpected browser mode: {result}")
    if not offline:
        rows = [json.loads(line) for line in (directory / "subscriber.jsonl").read_text().splitlines()]
        # The observer is also subscribed to commands and periodic status. No sample is configured.
        expected = [dict(topic="SentryCtrlResult", hex=wire, qos=0, retain=False)
                    for wire in ("08071000", "080810ffffffff0f", "08091001", "080c1003")]
        require(rows == expected, f"Missing, extra or incorrect delivery: {rows}")
        result["deliveries"] = len(rows)
    return dict(result, passed=True, closedPorts=ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-mqtt", action="store_true", help="verify disabled submission without a Broker")
    run_publication_check("AT-006/008/011/014/050/062/063", "sentry-ctrl-result-ui",
                          partial(exercise, offline=parser.parse_args().no_mqtt))
