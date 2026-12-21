"""AT-011/014/050/062/063. Match triggered §2.2.32 packets to the actual browser steps."""
from check_mqtt_receive import require
from seat_sample_live import game
from static_limits import STATIC, static_fields


TOPIC = "SentryCtrlResult"


def check_results(rows, steps, result, robots):
    senders = {r["clientId"] for r in rows if r["kind"] == "client-publish"}
    require(len(senders) == 1 and next(iter(senders)).startswith("rm27_simulator_"),
            f"unexpected publishers: {senders}")
    source = next(iter(senders))
    seats = [str(robot) for robot in robots]

    # A seat or round change needs fresh context, even when switching back.
    # Repeated clicks without a change can share the same periodic reports.
    expected = []
    previous, since, end = None, 0, 0
    for step in steps:
        require(end <= step["before"] <= step["end"] <= len(rows), f"invalid step bounds: {step['name']}")
        end = step["end"]
        selected = step["robot"], step["round"]
        if previous is not None and selected != previous:
            since = step["before"]
        previous = selected
        if step["wire"] is not None:
            expected.append((step, since))
    require(expected, "no result submissions exercised")

    # Results carry neither seat nor round. Recover both separately on each
    # connection, without using the simulator state to interpret deliveries.
    seen = dict.fromkeys([source, *seats], 0)
    context = {}
    delivery_qos = set()
    for i, row in enumerate(rows):
        client, kind = row["clientId"], row["kind"]
        if kind == "connect":
            context[client] = {}
            continue
        if kind not in ("client-publish", "broker-publish"):
            continue
        topic = row["topic"]
        if topic not in (TOPIC, STATIC, "GameStatus"):
            continue
        require(client in context and (client == source if kind == "client-publish" else client in seats),
                f"unexpected {topic} route at packet {i}: {client}")
        current = context[client]
        if topic == STATIC:
            current[topic] = i, static_fields(row["hex"]).get("robot_id")
        elif topic == "GameStatus":
            current[topic] = i, game(row)
        else:
            # Consume the next expected click only within its own interval.
            # This also catches unsolicited packets during setup or shutdown.
            index = seen[client]
            require(index < len(expected), f"{client}: unexpected extra result at packet {i}")
            step, since = expected[index]
            label = f"{client}: {step['name']} at packet {i}"
            require(step["before"] <= i < step["end"] and row["hex"] == step["wire"],
                    f"{label}: missing, replayed or incorrect result {row['hex']}")
            for key, value in ((STATIC, step["robot"]), ("GameStatus", step["round"])):
                require(key in current and current[key][0] >= since and current[key][1] == value,
                        f"{label}: missing or wrong {key}: {current}")
            require(not row["retain"] and row["qos"] in (0, 1), f"{label}: invalid QoS or retained result")
            if client == source:
                require(row["qos"] == 0, f"{label}: simulator did not submit at QoS 0")
            else:
                require(seen[source] > index, f"{label}: delivery before submission")
                delivery_qos.add(row["qos"])
            seen[client] += 1
    require(all(n == len(expected) for n in seen.values()), f"expected {len(expected)} results per stream: {seen}")
    result.update(published=seen[source], delivered=[seen[seat] for seat in seats],
                  sourceQoS=0, deliveryQoS=sorted(delivery_qos), retained=False)
