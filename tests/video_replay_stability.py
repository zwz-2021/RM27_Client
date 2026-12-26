"""Predeclared growth checks for the 30-minute, two-process local video workload."""
from itertools import combinations
from statistics import median

from live_resources import INTERVAL, MIB, require


DURATION = 1800
WARMUP = 120
GROUP_SECONDS = 120
GROUP_SAMPLES = GROUP_SECONDS // INTERVAL
# Minimum projected full-period growth, independent maximum step between endpoints.
LIMITS = {"privateBytes": (MIB, 8 * MIB), "workingSetBytes": (MIB, 8 * MIB),
          "handles": (4, 32), "threads": (2, 4)}


def trend(values):
    """Use equal scheduled spacing after verifying the original sampling times separately."""
    slopes = [(values[b] - values[a]) * 60 / ((b - a) * GROUP_SECONDS)
              for a, b in combinations(range(len(values)), 2)]
    rate = median(slopes)
    return dict(risingPairs=sum(x > 0 for x in slopes), pairs=len(slopes),
                perMinute=rate, projectedChange=rate * (len(values) - 1) * GROUP_SECONDS / 60)


def inspect_metric(values, field):
    require(len(values) == (DURATION - WARMUP) // INTERVAL
            and all(type(v) is int and v > 0 for v in values), "Invalid post-warmup measurements")
    levels = [median(values[i:i + GROUP_SAMPLES]) for i in range(0, len(values), GROUP_SAMPLES)]
    full, late = trend(levels), trend(levels[-7:])
    low, high = LIMITS[field]
    step = median(levels[-2:]) - median(levels[:2])
    failures = []
    # Require enough ordered increases and a meaningful amplitude. An early
    # ramp followed by a flat second half is not a continuing increase.
    if (full["risingPairs"] >= 69 and late["risingPairs"] >= 11 and full["projectedChange"] >= low):
        failures.append("sustained")
    if late["risingPairs"] >= 16 and late["projectedChange"] >= low / 2:
        failures.append("late")
    if step > high:
        failures.append("step")
    return dict(medians=levels, full=full, late=late, step=step, failures=failures)


def assess(active):
    """Run on validated playing rows only. Keep startup under the original resource ceilings."""
    require([row["offset"] for row in active] == list(range(INTERVAL, DURATION + 1, INTERVAL)),
            "Expected uninterrupted five-second process samples for 30 minutes")
    stable = active[WARMUP // INTERVAL:]
    metrics = {}
    for field in LIMITS:
        # Keep short, real increases in either of the independent client readings.
        client = [max(r["client"][field], r["driver"][field]) for r in stable]
        decoder = [r["decoder"][field] for r in stable]
        metrics["client." + field] = inspect_metric(client, field)
        metrics["decoder." + field] = inspect_metric(decoder, field)
        if field == "privateBytes":
            metrics["pair.privateBytes"] = inspect_metric([a + b for a, b in zip(client, decoder)], field)
    violations = [key + "." + reason for key, data in metrics.items() for reason in data["failures"]]
    return dict(warmupSeconds=WARMUP, samples=len(stable), groupSeconds=GROUP_SECONDS, groupSamples=GROUP_SAMPLES,
                fullMinRising=69, fullMinLateRising=11, lateMinRising=16,
                limits={name: dict(full=low, late=low / 2, step=high) for name, (low, high) in LIMITS.items()},
                metrics=metrics, violations=violations, passed=not violations)
