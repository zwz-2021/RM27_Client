"""AT-048/062: drive Edge against a disposable local simulator."""

import asyncio
from datetime import datetime
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from simulator.tools.smoke_test import run_smoke


def exercise(url, *_):
    evidence = ROOT / "logs" / datetime.now().strftime("check-rune-scenario-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-048 evidence: {evidence}", flush=True)
    subprocess.run(["node", "tests/rune_scenario_form.cjs", url, str(evidence)], cwd=ROOT, check=True)


if __name__ == "__main__":
    asyncio.run(run_smoke(exercise=exercise))
