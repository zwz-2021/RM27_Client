"""Validate one simulated reception against independent UDP payload and fragment counts."""
import json

from check_hevc_decode import check


EVENT = "video.assembly_peaks"
LIMITS = dict(frameBytes=2097152, frameFragments=4096, pendingFrames=8, bufferedBytes=4194304, bufferedFragments=8192)


def unique_keys(pairs):
    obj = dict(pairs)
    check(len(pairs) == len(obj), "Duplicate assembly peak field")
    return obj


def check_assembly_peaks(rows, expected):
    """The five maxima may occur at different times. Never sum them as a memory reading."""
    events = [row for row in rows if row["event"].startswith("video.")]
    lifecycle = ["video.bound", "video.assembly_summary", EVENT, "video.stopped"]
    check([row["event"] for row in events[:4]] == lifecycle
          and not any(row["event"] in lifecycle for row in events[4:]),
          "Missing, duplicate or misplaced assembly peak record")
    detail = events[2]["detail"]
    check(type(detail) is str and len(detail) <= 256, "Invalid assembly peak payload")
    peaks = json.loads(detail, object_pairs_hook=unique_keys)
    check(type(peaks) is dict and peaks.keys() == LIMITS.keys(), "Unexpected assembly peak fields")
    for name, limit in LIMITS.items():
        check(type(peaks[name]) is int and 0 <= peaks[name] <= limit, f"Invalid {name} peak")
    frames, size, parts = peaks["pendingFrames"], peaks["frameBytes"], peaks["frameFragments"]
    total, count = peaks["bufferedBytes"], peaks["bufferedFragments"]
    check(not any(peaks.values()) or (
        1 <= parts <= size <= 1392 * parts and 1 <= frames <= count <= total <= 1392 * count
        and parts <= count <= parts * frames and size <= total <= size * frames
    ), "Inconsistent assembly maxima")
    check(peaks == expected, f"Assembly peaks {peaks} differ from independent counts {expected}")
    return peaks


def check_serial_peaks(rows, size, parts):
    """Only for nonempty serial, lossless simulator runs using full 1392-byte payloads except the tail."""
    check(type(size) is int and size > 0 and type(parts) is int and parts == (size + 1391) // 1392,
          "Expected the simulator's consecutive full fragments and final tail")
    return check_assembly_peaks(rows, dict(frameBytes=size, frameFragments=parts, pendingFrames=1,
                                           bufferedBytes=size, bufferedFragments=parts))
