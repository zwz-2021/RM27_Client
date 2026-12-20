"""AT-029/062/063. Drive the simulator's performance form in two real Edge sessions."""

import argparse
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import json
from pathlib import Path
import socket
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from simulator.tools.smoke_test import run_smoke
from static_limits import check_closed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-mqtt", action="store_true", help="test editing while the MQTT broker is unavailable")
    args = parser.parse_args()
    directory = ROOT / "logs" / datetime.now().strftime("check-performance-ui-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    print(f"AT-029/062/063 evidence: {directory}", flush=True)
    result = {"passed": False}
    ports = []

    def exercise(url, host, mqtt_port, _videos):
        ports.extend((urlsplit(url).port, mqtt_port))
        mode = "offline" if args.no_mqtt else "online"
        subprocess.run(["node", "tests/performance_form.cjs", url, str(directory), mode], cwd=ROOT, check=True)

    try:
        with (directory / "service.log").open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
            if args.no_mqtt:
                # Reserve the port without listening so this test cannot contact a real broker.
                with socket.socket() as reserved:
                    reserved.bind(("127.0.0.1", 0))
                    asyncio.run(run_smoke(mqtt_port=reserved.getsockname()[1], exercise=exercise))
            else:
                asyncio.run(run_smoke(exercise=exercise))
        for port in ports:
            check_closed(port)
        result.update(json.loads((directory / "browser.json").read_text(encoding="utf-8")))
        result.update(passed=True, closedPorts=ports)
    finally:
        (directory / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                                 encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
