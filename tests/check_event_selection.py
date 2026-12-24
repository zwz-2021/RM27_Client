"""AT-025/046/060/061/062/064. Read full notification choices before submission in Edge."""
from check_mqtt_receive import require
from check_outpost_stopped import ASSEMBLY_RESULTS, HEAVY_BUFFER, simulator_page
from simulator_publications import publication_console, run_publication_check, wait_for


async def exercise(folder):
    checks = []
    async with publication_console(folder, checks, "Event") as (_, url, _, state, _, packets):
        async with simulator_page(url, folder, 1, True) as submit:
            initial = (await state())["lastEventCommand"]
            await submit("event-selection", {})
            require(not packets and (await state())["lastEventCommand"] == initial,
                    "Selecting a notification sent an event or changed the last submitted command")
            for event_id, param, wire, description in (ASSEMBLY_RESULTS[7], HEAVY_BUFFER, ASSEMBLY_RESULTS[0]):
                if event_id == 14:
                    await submit("heavy-buffer", {"round": 1})
                else:
                    await submit("assembly-result", dict(param=param, round=1,
                                                         label=description.removeprefix("装配结果 · ")))
                await wait_for(lambda: len(packets) > len(checks))
                expected = dict(event_id=event_id, param=param or "")
                require(len(packets) == len(checks) + 1 and (await state())["lastEventCommand"] == expected,
                        f"Wrong submission count or HTTP state for {expected}")
                checks.append(dict(command=expected, wire=wire))
    require(len(packets) == len(checks) and all(p["hex"] == c["wire"] and p["qos"] == 0 and not p["retain"]
                                                for p, c in zip(packets, checks, strict=True)),
            f"Unexpected Event stream: {packets}")
    return dict(passed=True, selectedWithoutPublishing=True, published=len(packets))


if __name__ == "__main__":
    run_publication_check("AT-025/046/060/061/062/064", "event-selection", exercise)
