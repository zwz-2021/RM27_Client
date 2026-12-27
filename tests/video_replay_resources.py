"""Read-only resource evidence for one Windows Qt receiver and its own software decoder."""
import asyncio
from datetime import datetime
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from live_resources import INTERVAL, MIB, require


LIMITS = {
    "client": dict(privateBytes=512 * MIB, peakWorkingSetBytes=512 * MIB, handles=1600, threads=96),
    "decoder": dict(privateBytes=384 * MIB, peakWorkingSetBytes=384 * MIB, handles=512, threads=48),
}
PAIR_BYTES = 768 * MIB
PAIR_CORES = 4
LOG_BYTES = 2 * MIB


def identity(process):
    return dict(pid=process.pid, parentPid=process.ppid(), startedUs=round(process.create_time() * 1_000_000),
                executable=process.exe())


def measure(process):
    with process.oneshot():
        data = identity(process)
        memory = process.memory_info()
        cpu = process.cpu_times()
        data.update(privateBytes=memory.private, workingSetBytes=memory.rss, peakWorkingSetBytes=memory.peak_wset,
                    handles=process.num_handles(), threads=process.num_threads(),
                    cpuUs=round((cpu.user + cpu.system) * 1_000_000), pageFaults=memory.num_page_faults)
    require(process.is_running(), "Process disappeared or PID was reused while sampling")
    return data


def own_decoder(client, ffmpeg):
    candidates = [child for child in client.children() if child.name().lower() == "ffmpeg.exe"]
    require(len(candidates) == 1, "Expected exactly one FFmpeg child of the client")
    decoder, = candidates
    require(Path(decoder.exe()).resolve() == ffmpeg and decoder.ppid() == client.pid,
            "Wrong decoder executable or parent")
    args = decoder.cmdline()
    pairs = set(zip(args, args[1:]))
    require({("-i", "pipe:0"), ("-f", "hevc"), ("-f", "yuv4mpegpipe"), ("-hwaccel", "none")} <= pairs,
            "Client child is not the live HEVC software decoder")
    for option, count in (("-threads", "2"), ("-filter_threads", "1")):
        require(args.count(option) == 1 and args.index(option) < args.index("-i")
                and (option, count) in pairs, f"Unexpected decoder threads option {option}")
    return decoder


def read_processes(client_exe, ffmpeg):
    """Run process enumeration outside the interpreter that sends the UDP datagrams."""
    import psutil

    client = decoder = sender = None
    for line in sys.stdin:
        request = json.loads(line)
        if request["phase"] == "closed":
            require(all((client, decoder, sender)), "Missing active process sample")
            result = {name: not proc.is_running() for name, proc in (
                ("client", client), ("decoder", decoder), ("sender", sender))}
            print(json.dumps(result), flush=True)
            return
        if client is None:
            require(request["phase"] == "before", "Missing initial process sample")
            client = psutil.Process(request["pid"])
            require(Path(client.exe()).resolve() == client_exe, "Unexpected test client path")
        require(client.is_running() and request["pid"] == client.pid, "Client changed during playback")
        result = {}
        if request["phase"] == "playing":
            child = own_decoder(client, ffmpeg)
            if decoder is None:
                decoder = child
                sender = psutil.Process(request["source"])
            require(decoder == child and decoder.is_running(), "Decoder changed during playback")
            require(sender.pid == request["source"] and sender.is_running(), "Sender changed during playback")
            result.update(decoder=measure(decoder), sender=identity(sender))
        else:
            require(not any(p.name().lower() == "ffmpeg.exe" for p in client.children()), "Unexpected idle decoder")
            require(sender is None or not sender.is_running(), "Sender still running after drain")
        result["client"] = measure(client)
        memory = psutil.virtual_memory()
        result["host"] = dict(availableBytes=memory.available, totalBytes=memory.total,
                              logicalProcessors=psutil.cpu_count(), monitorPid=os.getpid())
        print(json.dumps(result), flush=True)


class ReplayResources:
    """One read-only monitor per test, with PID and window checks from the existing driver."""

    def __init__(self, evidence, client_exe):
        self.folder = evidence
        self.client_exe = client_exe.resolve()
        tool = shutil.which("ffmpeg")
        require(tool is not None, "Resource check needs FFmpeg on PATH")
        self.ffmpeg = Path(tool).resolve()
        self.file = evidence / "process-resources.jsonl"
        self.next_offset = INTERVAL

    async def __aenter__(self):
        require(not self.file.exists(), "Refusing to mix resource sessions")
        with (self.folder / "resource-monitor.log").open("xb") as errors:
            self.probe = await asyncio.create_subprocess_exec(
                sys.executable, "-B", str(Path(__file__).resolve()), str(self.client_exe), str(self.ffmpeg),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=errors,
                creationflags=subprocess.CREATE_NO_WINDOW)
        return self

    async def query(self, phase, **args):
        async with asyncio.timeout(5):
            self.probe.stdin.write((json.dumps(dict(phase=phase, **args)) + "\n").encode("ascii"))
            await self.probe.stdin.drain()
            response = await self.probe.stdout.readline()
            require(response, "Resource monitor closed. See resource-monitor.log")
            return json.loads(response)

    async def __aexit__(self, exc_type, failure, tb):
        try:
            if failure is None:
                self.exited = await self.query("closed")
        except BaseException as error:
            failure = error
            raise
        finally:
            self.probe.stdin.close()
            forced = False
            try:
                code = await asyncio.wait_for(self.probe.wait(), 5)
            except asyncio.TimeoutError:
                forced = True
                self.probe.kill()  # Only this test's monitor, never an observed application.
                code = await self.probe.wait()
            if code or forced:
                message = f"Resource monitor exited with code {code}, forced={forced}. See resource-monitor.log"
                if failure is None:
                    raise AssertionError(message)
                failure.add_note(message)

    async def record(self, window, phase, **extra):
        requested = time.monotonic()
        driver = await window.action("processSample")
        result = await self.query(phase, pid=driver["productPid"], **extra)
        row = dict(phase=phase, requestedAt=requested, at=time.monotonic(), driver=driver, **result)
        if phase == "playing":
            row["offset"] = self.next_offset
        with self.file.open("a", encoding="utf-8") as log:
            log.write(json.dumps(row, ensure_ascii=False) + "\n")

    async def before(self, window):
        await self.record(window, "before")

    async def sample_if_due(self, window, streamer):
        first = streamer.sock.first_at
        if first is None or time.monotonic() < first + self.next_offset:
            return
        source = streamer.ffmpeg_process
        require(source is not None and source.poll() is None, "No live sender during playback")
        await self.record(window, "playing", source=source.pid)
        self.next_offset += INTERVAL

    async def drained(self, window):
        await self.record(window, "drained")

    def finish(self, trace, client_log, *, stability=False):
        receipt = json.loads((self.folder / "closed.json").read_bytes())
        require(client_log.stem.endswith(f"-{receipt['productPid']}"), "Log belongs to a different client")
        rows = [json.loads(line) for line in self.file.read_bytes().splitlines()]
        return summarize(rows, trace.first_at, trace.last_at, receipt, self.client_exe, self.ffmpeg,
                         os.getpid(), client_log.stat().st_size, self.exited, stability=stability)


def positive(value):
    return type(value) is int and value > 0


def valid_time(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def check_process(row, path, parent_pid):
    require(positive(row["pid"]) and positive(row["parentPid"]) and positive(row["startedUs"])
            and row["parentPid"] == parent_pid and Path(row["executable"]).resolve() == path,
            "Unexpected PID, parent, creation time or executable")
    return row["pid"], row["startedUs"]


def usage(rows, role, *, include_driver=True):
    samples = []
    for row in rows:
        if role == "client" and include_driver:
            # The Windows driver and psutil read at slightly different instants.
            # Count both observations in the maxima without requiring exact agreement.
            samples.append(row["driver"])
        samples.append(row[role])
    for item in samples:
        require(all(positive(item[key]) for key in (*LIMITS[role], "workingSetBytes"))
                and item["workingSetBytes"] <= item["peakWorkingSetBytes"], f"Invalid {role} counters")
    times = [r[role]["cpuUs"] for r in rows]
    faults = [r[role]["pageFaults"] for r in rows]
    require(all(type(t) is int and t >= 0 for t in faults) and faults == sorted(faults),
            f"Invalid or reversed {role} page faults")
    peaks = [sample["peakWorkingSetBytes"] for sample in samples]
    require(all(type(t) is int and t >= 0 for t in times) and times == sorted(times) and peaks == sorted(peaks),
            f"Invalid or reversed {role} counters")
    return {key: max(item[key] for item in samples) for key in (*LIMITS[role], "workingSetBytes")}


def summarize(rows, first, last, receipt, client_exe, ffmpeg, owner, log_bytes, exited, *, stability=False):
    """Validate ownership and coverage before applying the local replay limits."""
    require(valid_time(first) and valid_time(last) and first < last and positive(owner), "Invalid replay boundary")
    require(receipt["observation"] == "closed" and positive(receipt["productPid"]) and positive(receipt["launcherPid"])
            and type(receipt["exitMs"]) is int and receipt["exitMs"] >= 0, "Invalid client receipt")
    require(all(exited[role] is True for role in ("client", "decoder", "sender")), "Replay process still running")
    require(len(rows) >= 4 and rows[0]["phase"] == "before" and rows[-1]["phase"] == "drained",
            "Missing before, active or drain samples")
    require(rows[0]["at"] <= first and last <= rows[-1]["requestedAt"], "Idle samples overlap playback")
    host = rows[0]["host"]
    for item in rows:
        info = item["host"]
        require(all(positive(info[k]) and info[k] == host[k] for k in ("monitorPid", "totalBytes", "logicalProcessors"))
                and type(info["availableBytes"]) is int and 0 <= info["availableBytes"] <= info["totalBytes"],
                "Invalid system memory sample or monitor identity")
    client_pid = receipt["productPid"]
    identities = set()
    previous = 0
    for row in rows:
        require(valid_time(row["requestedAt"]) and valid_time(row["at"])
                and previous <= row["requestedAt"] <= row["at"], "Disordered process observations")
        previous = row["at"]
        client, driver = row["client"], row["driver"]
        key = check_process(client, client_exe, receipt["launcherPid"])
        started = datetime.fromisoformat(driver["startedUtc"])
        require(started.tzinfo is not None and abs(started.timestamp() * 1_000_000 - key[1]) <= 1000
                and positive(driver["productPid"]) and driver["productPid"] == key[0] == client_pid
                and type(driver["hwnd"]) is int and driver["hwnd"] != 0
                and Path(driver["executable"]).resolve() == client_exe, "Driver and sampled client disagree")
        identities.add((key, driver["hwnd"], driver["startedUtc"]))
    require(len(identities) == 1, "Window or client changed during playback")
    for edge in (rows[0], rows[-1]):
        require(not {"decoder", "sender", "offset"}.intersection(edge), "Unexpected active process in idle sample")
    active = rows[1:-1]
    peers = set()
    for i, row in enumerate(active, 1):
        offset = i * INTERVAL
        require(row["phase"] == "playing" and type(row["offset"]) is int and row["offset"] == offset
                and first + offset <= row["requestedAt"] <= row["at"] <= min(last, first + offset + 1),
                f"Missing, late or misplaced sample at {offset}s")
        decoder = check_process(row["decoder"], ffmpeg, client_pid)
        sender = check_process(row["sender"], ffmpeg, owner)
        require(len({client_pid, receipt["launcherPid"], owner, decoder[0], sender[0], host["monitorPid"]}) == 6
                and decoder[1] >= row["client"]["startedUs"], "Ambiguous decoder or sender")
        peers.add((decoder, sender))
    require(len(peers) == 1 and last - first < (len(active) + 1) * INTERVAL + 1,
            "Missing final sample or changed sender/decoder")
    (_, sender), = peers
    span = active[-1]["at"] - active[0]["at"]
    summary = {}
    violations = []
    for role, data in (("client", rows), ("decoder", active)):
        high = usage(data, role)
        cpu = active[-1][role]["cpuUs"] - active[0][role]["cpuUs"]
        require(cpu > 0, f"No CPU progress for {role}")
        faults = active[-1][role]["pageFaults"] - active[0][role]["pageFaults"]
        summary[role] = dict(pid=data[0][role]["pid"], maxima=high, cpuUs=cpu,
                             meanCores=cpu / (span * 1e6), pageFaults=faults)
        violations.extend(f"{role}.{key}" for key, limit in LIMITS[role].items() if high[key] > limit)
    combined = max(max(r["client"]["privateBytes"], r["driver"]["privateBytes"]) + r["decoder"]["privateBytes"]
                   for r in active)
    if combined > PAIR_BYTES:
        violations.append("pair.privateBytes")
    if sum(x["cpuUs"] for x in summary.values()) > PAIR_CORES * span * 1e6:
        violations.append("pair.cpu")
    if not positive(log_bytes) or log_bytes > LOG_BYTES:
        violations.append("client.logBytes")
    if stability:
        from video_replay_stability import assess
        summary["stability"] = assess(active)
        violations.extend("stability." + name for name in summary["stability"]["violations"])
    return dict(**summary, samples=len(active), hwnd=rows[0]["driver"]["hwnd"],
                firstFrameAt=first, lastFrameAt=last, cpuSpanSeconds=span,
                monitorPid=host["monitorPid"], systemBytes=host["totalBytes"],
                minAvailableBytes=min(r["host"]["availableBytes"] for r in rows),
                logicalProcessors=host["logicalProcessors"],
                intervalSeconds=INTERVAL, peakCombinedPrivateBytes=combined, senderPid=sender[0],
                logBytes=log_bytes, exited=exited, exitMs=receipt["exitMs"],
                exitWithinSuggestion=receipt["exitMs"] <= 5000,
                limits=dict(**LIMITS, pairBytes=PAIR_BYTES, pairCores=PAIR_CORES, logBytes=LOG_BYTES),
                violations=violations, passed=not violations)


if __name__ == "__main__":
    read_processes(Path(sys.argv[1]), Path(sys.argv[2]))
