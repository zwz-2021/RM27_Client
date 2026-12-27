"""Check the longest receiving-only sink interval, independently of input order."""
import json
import math

from check_mqtt_receive import require

THRESHOLD_NS = 100_000_000
TIMING = "video.display_timing"
BASE = {"intervals", "elapsedNs", "maxGapMs", "over100ms"}


def check_timing(row, pictures, queue, misses, last_input, *, allow_legacy=False):
    """The first delivery per output counts, while drain only contributes to queue totals."""
    require(len(json.dumps(row, ensure_ascii=False).encode()) + 1 <= 512, "Oversized timing record")
    timing = json.loads(row["detail"])
    if allow_legacy and isinstance(timing, dict) and set(timing) == BASE:
        return
    require(isinstance(timing, dict) and set(timing) == BASE | {"lastNs", "longest"} and misses is not None,
            "Missing or unexpected timing evidence")
    count, elapsed, over = timing["intervals"], timing["elapsedNs"], timing["over100ms"]
    last, pair, maximum = timing["lastNs"], timing["longest"], timing["maxGapMs"]
    require(all(type(v) is int and v >= 0 for v in (count, elapsed, over))
            and (last is None or type(last) is int and last >= elapsed)
            and type(maximum) in (int, float) and 0 <= maximum <= 2**63 / 1e6 and math.isfinite(maximum),
            "Invalid display timing")
    n = count + int(last is not None)
    longest = round(maximum * 1e6)
    require(n <= queue["delivered"] and (last is not None or not count)
            and longest <= elapsed <= count * longest and 0 <= over <= count
            and bool(over) == (longest > THRESHOLD_NS), "Inconsistent display totals")
    seen = [p for p in pictures if p["presentedNs"] is not None]
    times = [p["presentedNs"] for p in seen[:n]]
    if times:
        require(times[0] == last - elapsed and times[-1] <= last
                and last - times[-1] <= (n - len(times)) * longest, "Wrong receiving window")
    if last_input is not None:
        require((last is None or last <= last_input)
                and (n >= len(seen) or seen[n]["presentedNs"] >= last_input), "Misplaced drain boundary")
    if not count:
        require(pair is None, "An interval requires two deliveries")
        return

    fields = {"interval", "fromOutput", "toOutput", "fromNs", "toNs"}
    require(isinstance(pair, dict) and set(pair) == fields and all(type(v) is int for v in pair.values()),
            "Invalid longest interval")
    k, a, b = pair["interval"], pair["fromOutput"], pair["toOutput"]
    start, end = pair["fromNs"], pair["toNs"]
    require(1 <= k <= count and 0 < a < b <= queue["decoded"] and end - start == longest
            and 0 <= start - (last - elapsed) <= (k - 1) * max(0, longest - 1)
            and 0 <= last - end <= (count - k) * longest, "Impossible interval endpoints")
    gaps = [y - x for x, y in zip(times, times[1:])]
    known_over = sum(t > THRESHOLD_NS for t in gaps)
    lower = known_over + int(k > len(gaps) and longest > THRESHOLD_NS)
    require(max(gaps, default=0) <= longest and lower <= over <= known_over + count - len(gaps)
            and (longest not in gaps or gaps.index(longest) + 1 == k)
            and (longest or k == 1), "Not the earliest longest receiving interval")
    if k > len(times) and times:
        require(0 <= start - times[-1] <= (k - len(times)) * max(0, longest - 1),
                "Interval contradicts sampled deliveries")

    # Every prefix omission is known. The tail lists only its first misses.
    # After those, a rank can be bounded, but not reconstructed from the inputs.
    prefix_missing = len(pictures) - len(seen)
    tail = [item["index"] for item in misses["tail"]]
    for rank, index, at in ((k, a, start), (k + 1, b, end)):
        if rank <= len(seen):
            p = seen[rank - 1]
            require((index, at) == (p["index"], p["presentedNs"]), "Wrong sampled interval endpoint")
        else:
            known = prefix_missing + sum(i < index for i in tail)
            possible = min(misses["omittedTail"], max(0, index - tail[-1] - 1)) if tail else 0
            require(index > len(pictures) and index not in tail and known <= index - rank <= known + possible,
                    "Interval endpoint conflicts with the omission record")
