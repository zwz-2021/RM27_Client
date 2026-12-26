"""Partition the gaps between successful UDP sends in the local recording check."""
import csv
from bisect import bisect_right
from typing import NamedTuple

from check_mqtt_receive import require


class ReadWait(NamedTuple):
    sent: int
    start_ns: int
    end_ns: int
    timeout_ns: int
    ready: bool


def save_read_waits(directory, frames, waits):
    """Measure the sender's timed waits independently of the overlapping pipe reads."""
    require(waits and frames, "Missing pending picture waits or sends")
    last = timeouts = over = late_ready = peak = 0
    for w in waits:
        require(all(type(x) is int for x in (w.sent, w.start_ns, w.end_ns, w.timeout_ns))
                and type(w.ready) is bool and 0 <= w.sent <= len(frames)
                and 0 < w.start_ns <= w.end_ns and w.start_ns >= last and w.timeout_ns > 0,
                f"Invalid or overlapping wait: {w}")
        require((not w.sent or frames[w.sent - 1][4] <= w.start_ns)
                and (w.sent == len(frames) or w.end_ns <= frames[w.sent][3]),
                f"Wait overlaps a send or has the wrong ordinal: {w}")
        last = w.end_ns
        duration = w.end_ns - w.start_ns
        timeouts += not w.ready
        over += duration > 100_000_000
        late_ready += w.ready and duration > w.timeout_ns
        peak = max(peak, duration - w.timeout_ns)
    with (directory / "sender-waits.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(ReadWait._fields)
        writer.writerows(waits)
    return dict(waits=len(waits), timeouts=timeouts, readyAfterDeadline=late_ready,
                over100ms=over, maxExcessNs=peak)


class SenderCall(NamedTuple):
    sent: int  # Number of completed frames before this call, independent of the 16-bit ID.
    operation: str
    start_ns: int
    end_ns: int
    size: int  # Bytes returned by read1, or supplied to the extractor.
    outputs: int  # Complete frames returned together by push/flush.


def send_gaps(frames, calls, source_frames, *, max_pending=0):
    """Only a pipe read can span the release of already extracted pictures."""
    require(type(max_pending) is int and 0 <= max_pending <= 2, "Invalid sender capacity")
    require(len(frames) >= 2 and source_frames > 0, "Need two sent frames and a positive source frame count")
    gaps = []
    for index, (frame, _, _, first, last) in enumerate(frames):
        require(first <= last, f"Reversed frame timing at {index}")
        if index:
            duration = first - frames[index - 1][4]
            require(duration >= 0, f"Overlapping sends at {index}")
            gaps.append(dict(index=index, frame=frame, gapNs=duration, reads=0, readNs=0, extractNs=0,
                             flushes=0, starts=0, startNs=0, otherNs=duration,
                             nominalLoop=index % source_frames == 0))

    endings = [row[4] for row in frames]
    produced = 0
    previous_end = 0
    opened = False
    pending = None
    for call in calls:
        sent, op, start, end, size, outputs = call
        require(previous_end <= start <= end and size >= 0 and outputs >= 0, f"Invalid call: {call}")
        require(sent == bisect_right(endings, start), f"Wrong count at call start: {call}")
        held = 0 if op == "start" else max_pending
        require(sent <= produced <= sent + held, f"Calls do not match the sent frame sequence: {call}")
        # On a timeout the sender can release previously extracted frames
        # while this read is pending. All other operations remain serialized.
        boundary = produced if op == "read" else sent
        require(boundary >= len(frames) or end <= frames[boundary][3], f"Call overlaps following UDP send: {call}")
        previous_end = end
        if op == "start":
            require(not opened and not size and not outputs, f"Unexpected encoder start: {call}")
            opened = True
        elif op == "read":
            require(opened and pending is None and not outputs, f"Unexpected stdout read: {call}")
            pending = size
        else:
            require(size == pending and op == ("push" if size else "flush"), f"Unpaired extraction: {call}")
            produced += outputs
            pending = None
            if op == "flush":
                opened = False

        # Charge just the intersection. Neither the UDP send itself nor a
        # portion outside the measured interval belongs to a gap.
        for index in range(max(1, sent), min(len(frames), boundary + 1)):
            gap = gaps[index - 1]
            elapsed = min(end, frames[index][3]) - max(start, frames[index - 1][4])
            if elapsed <= 0:
                continue
            if op == "start":
                gap["starts"] += 1
                gap["startNs"] += elapsed
            elif op == "read":
                gap["reads"] += 1
                gap["readNs"] += elapsed
            else:
                gap["flushes"] += int(op == "flush")
                gap["extractNs"] += elapsed
            gap["otherNs"] -= elapsed

    # The main thread may stop the sender partway through the last output batch.
    require(produced >= len(frames), "Missing extractor output for a sent frame")
    require(all(row["otherNs"] >= 0 for row in gaps), "Overlapping sender time")
    return gaps


def save_sender_wait(directory, frames, calls):
    """Time from push/flush completing to the first packet, including scheduling and prior sends."""
    ready = (c.end_ns for c in calls for _ in range(c.outputs))
    waits = []
    with (directory / "sender-ready.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("index", "frame", "readyNs", "firstNs", "waitNs"))
        for i, (frame, _, _, first, _) in enumerate(frames):
            end = next(ready, None)
            require(end is not None and end <= first, f"Frame {i} was not ready at first send")
            waits.append(first - end)
            writer.writerow((i, frame, end, first, waits[-1]))
    waits.sort()
    return dict(frames=len(waits), meanNs=round(sum(waits) / len(waits)),
                p95Ns=waits[(95 * len(waits) - 1) // 100], maxNs=waits[-1])


def save_sender_timing(directory, frames, calls, source_frames, *, max_pending=0):
    with (directory / "sender-calls.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(SenderCall._fields)
        writer.writerows(calls)
    gaps = send_gaps(frames, calls, source_frames, max_pending=max_pending)
    waits = save_sender_wait(directory, frames, calls)
    with (directory / "sender-gaps.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=gaps[0].keys())
        writer.writeheader()
        writer.writerows(gaps)
    longest = max(gaps, key=lambda row: row["gapNs"])
    return dict(readyToSend=waits, sendMaxGapMs=round(longest["gapNs"] / 1_000_000, 3), frameAfterMaxGap=longest["frame"],
                sendOver100ms=sum(row["gapNs"] > 100_000_000 for row in gaps), longestSendGap=longest)
