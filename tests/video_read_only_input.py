"""One real, window-scoped infantry action while replay and live status continue."""
import asyncio
import json
import math
import time

from check_mqtt_receive import INFANTRY_FEEDBACK, INFANTRY_LABEL, require


ACTIONS = {"button": "competitionActionButton", "f6": "actionShortcut"}
OFFSET = 7  # Between the 5 s and 10 s process observations.
EVIDENCE = "read-only-input.jsonl"
IDENTITY = dict(connectionValue="订阅就绪", seatLabel=INFANTRY_LABEL, identityValue="ID 3 · 步兵")


def check_view(item, expected):
    require(all(item["view"].get(key) == value and item["labels"].get(key) == value
                for key, value in IDENTITY.items()), "Wrong connection, seat or active infantry identity")
    require(item["view"]["videoPreviewStatus"] == "正在播放", "Input outside visible playback")
    # QML hides the feedback label while empty. Require the literal text after the action.
    require(item["view"].get("actionFeedbackLabel", "") == expected, "Unexpected or stale action feedback")


async def exercise(window, trace, mode):
    """Do not retry the button or the shortcut, even if the reply is lost."""
    path = window.evidence / EVIDENCE

    def save(phase, **values):
        row = dict(phase=phase, mode=mode, at=time.monotonic(), sent=len(trace.frames), **values)
        with path.open("x" if phase == "before" else "a", encoding="utf-8") as log:
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    async def observe(phase):
        start = time.monotonic()
        labels = await window.action("gameSnapshot")
        view = await window.action("snapshot")
        if phase == "after":
            # A UIA invoke can return just before Qt publishes the new label.
            while not view.get("actionFeedbackLabel") and time.monotonic() - start < 2:
                await asyncio.sleep(.05)
                view = await window.action("snapshot")
        keys = (*IDENTITY, "videoPreviewStatus", "actionFeedbackLabel")
        return save(phase, requestedAt=start, labels=labels, view={k: view[k] for k in keys if k in view})

    require(mode in ACTIONS and trace.first_at is not None and len(trace.frames) > 0, "Invalid replay input request")
    check_view(await observe("before"), "")
    save("request", action=ACTIONS[mode])
    reply = await window.action(ACTIONS[mode])
    save("reply", invoked=reply.get("invoked"))
    require(reply.get("invoked") is True, "Missing UI invocation receipt")
    check_view(await observe("after"), INFANTRY_FEEDBACK)


def matching_owner(row, status):
    return all(type(row[k]) is int and row[k] == status[k] != 0 for k in ("productPid", "hwnd"))


def check_shortcut(record, status):
    require(matching_owner(record, status) and "error" not in record
            and record["keyDown"] is True and record["keyUp"] is True, "Incomplete or misdirected F6")
    require(type(record["frequency"]) is int and record["frequency"] > 0, "Invalid shortcut clock")
    previous = 0
    for key in ("initial", "beforeKey", "afterKey"):
        state = record[key]
        require(type(state["ticks"]) is int and previous < state["ticks"], "Reversed shortcut observations")
        previous = state["ticks"]
        foreground = state["foreground"] is True and state["hasForeground"] is True
        isolated = (state["isolated"] is True and state["inputDesktop"] is False
                    and state["hasForeground"] is False and state["foreground"] is False)
        require((foreground or isolated) and state["target"] is True and state["focus"] is True
                and state["active"] is True, "Unverified F6 window or focus")
        require(state["feedback"] in (("", INFANTRY_FEEDBACK) if key == "afterKey" else ("",)),
                "Unexpected feedback during F6")
    require(record["beforeKey"]["buttonFocus"] is True, "F6 button not focused")
    initial, before, after = (record[k]["ticks"] for k in ("initial", "beforeKey", "afterKey"))
    return dict(initialToFocusedMs=round((before - initial) * 1000 / record["frequency"], 3),
                sendAndReadMs=round((after - before) * 1000 / record["frequency"], 3),
                feedbackAtFirstRead=record["afterKey"]["feedback"] == INFANTRY_FEEDBACK,
                isolated=record["beforeKey"]["isolated"])


def read_records(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def verify_input(directory, mode, status, packets, sent):
    rows = read_records(directory / EVIDENCE)
    require([r["phase"] for r in rows] == ["before", "request", "reply", "after"]
            and all(r["mode"] == mode for r in rows), "Incomplete, mixed or repeated input")
    before, request, reply, after = rows
    start, end = status["firstFrameAt"], status["lastFrameAt"]
    times = [before["requestedAt"], before["at"], request["at"], reply["at"], after["requestedAt"], after["at"]]
    require(all(type(t) in (int, float) and math.isfinite(t) for t in times)
            and start + OFFSET <= times[0] <= times[-1] < end and times == sorted(times),
            "Misplaced or reversed input timing")
    counts = [row["sent"] for row in rows]
    require(all(type(n) is int for n in counts) and counts == sorted(counts) and 0 < counts[0] < counts[-1] < sent,
            "No live sender progress during the input check")
    require(request["action"] == ACTIONS[mode] and reply["invoked"] is True, "Wrong action or missing reply")
    check_view(before, "")
    check_view(after, INFANTRY_FEEDBACK)
    a, b = (r["labels"]["labelQuery"] for r in (before, after))
    require(matching_owner(a, status) and matching_owner(b, status)
            and 0 < a["totalQueries"] < b["totalQueries"], "Wrong window or reused observation")
    shortcut = directory / "shortcut.jsonl"
    controls = read_records(directory / "control-queries.jsonl")
    require([c["control"] for c in controls] == (["competitionActionButton"] if mode == "button" else [])
            + ["diagnosticsTab"] and all(matching_owner(c, status) and c["outcome"] == "invoked"
                                          and c["attempts"][-1]["state"] == "ready" for c in controls),
            "Wrong button, duplicate click or wrong window")
    shortcut_result = None
    if mode == "f6":
        keys = read_records(shortcut)
        require(len(keys) == 1, "Missing or repeated F6 evidence")
        shortcut_result = check_shortcut(keys[0], status)
    else:
        require(not shortcut.exists(), "Unexpected keyboard action in the button session")
    active = [p for p in packets if p["clientId"] == "3"]
    require(not status["clientBusinessPublishes"] and not any(p["kind"] == "client-publish" for p in active),
            "Unexpected business publication on the infantry connection")
    clock = [p["at"] for p in active if p["kind"] == "broker-publish" and p["topic"] == "GameStatus"]
    require(any(times[0] - 1 < t <= times[0] for t in clock) and any(times[-1] < t < times[-1] + 1 for t in clock),
            "No live GameStatus before and after the input")
    return dict(mode=mode, productPid=status["productPid"], hwnd=status["hwnd"], sentBefore=counts[0],
                sentAfter=counts[-1], requestedAt=request["at"], observedAt=after["at"],
                observedAfterMs=round((after["at"] - request["at"]) * 1e3, 3),
                feedback=INFANTRY_FEEDBACK, clientBusinessPublishes=0, shortcut=shortcut_result)
