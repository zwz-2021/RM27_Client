"""Whole-reception latency evidence for a finite, lossless local simulator replay."""
from check_hevc_decode import check, json_file
from video_frame_latency import receptions
from video_replay_latency import mapped_replay, measure_prefix
from video_replay_samples import LIMIT, read_replay

THRESHOLD_NS = 100_000_000


def require_capacity(count):
    check(type(count) is int and 0 < count <= LIMIT, f"Replay requires 1..{LIMIT} inputs, got {count}")


def unverified(count):
    """Provisional totals until the whole log and the actual replay have been matched."""
    return dict(inputs=count, delivered=0, undelivered=0, unknown=count, measuredFraction=0,
                limitNs=THRESHOLD_NS, p95Ns=None, deliveredP95Ns=None, passed=False)


def latency_statistics(result):
    """Nearest rank, without interpolation. Only actual deliveries can meet a time bound."""
    require_capacity(len(result))
    return population_statistics(result)


def population_statistics(result):
    """Callers validate the recording limit for their own mode before comparing the entire population."""
    count = len(result)
    check(count > 0, "Empty latency population")
    durations = []
    omitted = 0
    for item in result:
        duration = item["durationNs"]
        if item["status"] == "delivered":
            check(type(duration) is int and duration >= 0, "Invalid delivery duration")
            durations.append(duration)
        else:
            check(item["status"] in ("undelivered", "unknown") and duration is None,
                  "Missing evidence must not be assigned a duration")
            omitted += item["status"] == "undelivered"
    durations.sort()
    measured = len(durations)
    unknown = count - measured - omitted
    rank = (95 * count + 99) // 100
    on_time = sum(ns <= THRESHOLD_NS for ns in durations)
    result = unverified(count)
    result.update(delivered=measured, undelivered=omitted, unknown=unknown, measuredFraction=measured / count,
                  rank=rank, within100ms=on_time, over100ms=measured - on_time,
                  minNs=durations[0] if measured else None, maxNs=durations[-1] if measured else None)
    if unknown == 0 and measured:
        # Report both populations. An explicitly undelivered picture never
        # contributes a finite time or improves the rank across all inputs.
        result["deliveredP95Ns"] = durations[(95 * measured + 99) // 100 - 1]
        if measured >= rank:
            result["p95Ns"] = durations[rank - 1]
        result["passed"] = on_time >= rank
    return result


def delivery_window(pictures, last_input, timing):
    """Rebuild the earlier cadence report without folding the final drain into its intervals."""
    delivered = [frame for frame in pictures if frame["presentedNs"] is not None]
    count = timing["intervals"]
    check(type(count) is int and 0 < count < len(delivered), "Inconsistent display interval count")
    window = delivered[:count + 1]
    check(window[-1]["presentedNs"] <= last_input
          and (len(delivered) == len(window) or delivered[count + 1]["presentedNs"] >= last_input),
          "Deliveries are on the wrong side of the last input")
    gaps = [b["presentedNs"] - a["presentedNs"] for a, b in zip(window, window[1:])]
    longest = max(gaps)
    check(min(gaps) >= 0 and sum(gaps) == timing["elapsedNs"]
          and sum(ns > THRESHOLD_NS for ns in gaps) == timing["over100ms"]
          and longest == round(timing["maxGapMs"] * 1_000_000), "Sink times disagree with the display summary")
    i = gaps.index(longest)
    return dict(deliveries=len(window), drainDeliveries=len(delivered) - len(window),
                longestGapNs=longest, fromOutput=window[i]["index"], toOutput=window[i + 1]["index"])


def verify_full_replay(capture, frames, rows, sent, directory, report):
    require_capacity(len(frames))
    check(len(sent) == len(frames), "Sender trace does not cover every input")
    group, = receptions(rows, 1)
    inputs, pictures, trace = read_replay(group, sent)
    check(not trace["omittedInputs"] and not trace["omittedPictures"], "Replay trace was truncated")
    report["undeliveredPictures"] = trace["undelivered"]
    mapping, digest = mapped_replay(capture, frames, directory)
    result = measure_prefix(mapping, sent, inputs, pictures, full=True)
    json_file(directory / "full-latency.json", result)
    stats = latency_statistics(result)
    stats.update(capturedBytes=capture.size, encodedSha256=digest)
    report["fullLatency"] = stats
    check(stats["unknown"] == 0, "Unverified local time. See full-latency.json")
    check(all(stats[key] == report["decodeQueue"][key] for key in ("delivered", "undelivered")),
          "Delivery totals differ from the independently mapped pictures")
    report["verifiedDisplayWindow"] = delivery_window(pictures, inputs[-1]["assembledNs"],
                                                       report["displayWhileReceiving"])
