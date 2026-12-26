"""Independent match and restart expectations for the local continuous replay."""
import math
import re

from check_mqtt_receive import INFANTRY_LABEL, require
from simulator.protocol.rm27_base_pb2 import GameStatus, GlobalUnitStatus


STAGES = {
    # Absolute start second within a round, duration and independent Qt label.
    1: (0, 180, "准备阶段"),
    2: (180, 15, "十五秒自检"),
    3: (195, 5, "五秒倒计时"),
    4: (200, 420, "比赛阶段"),
}
BOUNDARIES = (179, 180, 194, 195, 199, 200)
SETTLED = 620
TOTALS = dict(total_CP_red=6, total_CP_blue=10, total_damage_red=50, total_damage_blue=0)


def judgement_totals(number, tick, rounds):
    if number == 1:
        return TOTALS
    if number == 2 and rounds == 3 and tick > 0:
        return dict(total_CP_red=10, total_CP_blue=6, total_damage_red=0, total_damage_blue=50)
    # Observe reset before setting the second fixture. Leave the last round alone.
    return dict.fromkeys(TOTALS, 0)


def checkpoints(transitions, rounds):
    require(type(rounds) is int and rounds in (1, 2, 3) and (rounds == 1 or transitions),
            "Unexpected round count")
    if not transitions:
        return []
    points = []
    for n in range(1, rounds + 1):
        if n > 1:
            points.extend([(n, 0), (n, 3)])
        if rounds != 2 or n == 1:
            points.extend((n, second) for second in BOUNDARIES)
        if n < rounds:
            points.extend([(n, 619), (n, SETTLED)])
    return points


def checkpoint_name(number, second):
    return ("" if number == 1 else f"round {number} ") + f"second {second}"


def game_at(second, number=1):
    require(type(number) is int and number in (1, 2, 3) and type(second) is int and 0 <= second <= SETTLED,
            f"Invalid match position: {number}/{second}")
    game = dict(current_round=number, total_rounds=3, red_score=int(number == 3), blue_score=int(number >= 2),
                is_paused=False, game_result=255, end_reason=255)
    if second == SETTLED:
        require(number < 3, "Unexpected final settlement")
        return dict(game, red_score=int(number == 2), blue_score=1, current_stage=5,
                    stage_countdown_sec=0, stage_elapsed_sec=0, game_result=2 if number == 1 else 1, end_reason=2)
    for stage, (start, duration, _) in STAGES.items():
        if second < start + duration:
            elapsed = second - start
            return dict(game, current_stage=stage, stage_countdown_sec=duration - elapsed, stage_elapsed_sec=elapsed)


def absolute_second(stage, elapsed):
    require(type(stage) is int and type(elapsed) is int, "Non-integer stage or elapsed time")
    if stage == 5:
        require(elapsed == 0, "Settlement clock must be cleared")
        return SETTLED
    require(stage in STAGES and 0 <= elapsed < STAGES[stage][1], f"Invalid stage or elapsed time: {stage}/{elapsed}")
    return STAGES[stage][0] + elapsed


def wire_position(row):
    message = GameStatus.FromString(bytes.fromhex(row["hex"]))
    second = absolute_second(message.current_stage, message.stage_elapsed_sec)
    for field, value in game_at(second, message.current_round).items():
        require(message.HasField(field) and getattr(message, field) == value,
                f"Unexpected {field} during video playback: {row}")
    return message.current_round, second


def display_matches(view, second, number=1):
    game = game_at(second, number)
    expected = (rf"局号 {number} / 3\s+·\s+比分 红 {game['red_score']} : 蓝 {game['blue_score']}\s+"
                rf"剩余 {game['stage_countdown_sec']} 秒\s+·\s+已过 {game['stage_elapsed_sec']} 秒\s+·\s+暂停 否")
    if second == SETTLED:
        label = "结算阶段"
        winner = "蓝方胜" if number == 1 else "红方胜"
        expected += rf"\s+结果 {winner}\s+·\s+结束原因 控制度"
    else:
        label = STAGES[game["current_stage"]][2]
        # The earlier client also shows a fixed explanatory line in this field.
        expected += r"(?:\s+结算结果仅在收到结算阶段时展示；时间与比分按报文显示。)?"
    return (view["connectionValue"] == "订阅就绪" and view["seatLabel"] == INFANTRY_LABEL
            and view["identityValue"] == "ID 3 · 步兵" and view["gameValue"] == label
            and re.fullmatch(expected, view["gameSummary"] or "") is not None)


def round_timing(times, complete_start):
    first, last = next(iter(times)), next(reversed(times))
    require(last > first, "Clock did not advance during the recording")
    if complete_start:
        require(first == 0, "Missing preparation baseline")
    # The first second of a short video observation can already be part-way through.
    base = first if complete_start else first + 1
    peak, peak_tick = 0, None
    for second in range(base + 1, last + 1):
        origins = [base]
        if complete_start:
            # Include each transition in the stage that ends there.
            origins.append(STAGES[game_at(second - 1)["current_stage"]][0])
        for origin in origins:
            error = abs((times[second] - times[origin]) - (second - origin))
            if error > peak:
                peak, peak_tick = error, second
    return peak, peak_tick


def check_clock(clock, *, transitions=False, rounds=1):
    """Only collapse repeated seconds. No missing, reordered or invented transitions."""
    expected = checkpoints(transitions, rounds)
    require(all(type(p["at"]) in (int, float) and math.isfinite(p["at"]) for p in clock), "Invalid packet time")
    gaps = [b["at"] - a["at"] for a, b in zip(clock, clock[1:])]
    require(gaps and min(gaps) >= 0 and max(gaps) < 1, "Reversed or stale GameStatus samples")
    times = {n: {} for n in range(1, rounds + 1)}
    current, previous = 1, None
    for row in clock:
        number, tick = wire_position(row)
        require(transitions or tick < 180, "Not a preparation tick")
        if number != current:
            require(previous == SETTLED and tick == 0 and number == current + 1 <= rounds,
                    "Unexpected round switch or missing settlement")
            current, previous = number, None
        if previous is not None:
            require(tick in (previous, previous + 1), f"Clock jumped from {previous} to {tick}")
        times[number].setdefault(tick, row["at"])
        previous = tick
    require(current == rounds, "Missing next round")
    extra = {}
    if transitions:
        require(0 in times[1] and all(tick in times[n] for n, tick in expected) and 201 in times[1],
                "Missing preparation, battle or restart evidence")
        if rounds == 3:
            require(201 in times[3], "Did not reach battle in round 3")
        durations = {n: {stage: round(t[start + length] - t[start], 6)
                         for stage, (start, length, _) in STAGES.items() if start + length in t}
                     for n, t in times.items()}
        extra.update(stageSeconds=durations[1], stageSecondsByRound=durations)
        extra["transitions"] = [dict(round=n, second=tick, at=times[n][tick], stage=game_at(tick, n)["current_stage"])
                                for n, tick in expected]
    errors = {n: round_timing(values, transitions) for n, values in times.items()}
    worst = max(errors, key=lambda n: errors[n][0])
    peak, peak_tick = errors[worst]
    return dict(firstSecond=next(iter(times[1])), lastRound=current, lastSecond=previous,
                clockWithinLimit=peak <= .4, maxClockErrorRound=worst, maxClockErrorSecond=peak_tick,
                maxClockErrorMs=round(peak * 1000, 3), maxIntervalMs=round(max(gaps) * 1000, 3), **extra)


def check_judgement(rows, settled_at, number=1):
    """Control points decide this fixture. Observe the actual red-3 downlink before timeout."""
    samples = [r for r in rows if r["kind"] == "broker-publish" and r["topic"] == "GlobalUnitStatus"
               and settled_at - 2 <= r["at"] < settled_at]
    require(number in (1, 2) and samples, "Missing control points before settlement")
    red, blue = (6, 10) if number == 1 else (10, 6)
    for row in samples:
        msg = GlobalUnitStatus.FromString(bytes.fromhex(row["hex"]))
        require(msg.HasField("total_CP_ally") and msg.HasField("total_CP_enemy")
                and (msg.total_CP_ally, msg.total_CP_enemy) == (red, blue)
                and min(msg.base_health, msg.enemy_base_health) > 0, "Unexpected settlement control or base HP")
    return dict(red=red, blue=blue, samples=len(samples))
