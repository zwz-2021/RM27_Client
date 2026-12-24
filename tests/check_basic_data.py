"""Step-1 offline contract and Python/C++ interoperability checks; no broker."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simulator.protocol import rm27_base_pb2 as pb
from fire_rate_wire import check_fire_rate_wire

# Independently transcribed from fixed local PDF chapter 2, not read from .proto.
# A shared wrong schema must not make interoperability look correct.
CONTRACT = {
    "GameStatus": [
        ("current_round", 1, "uint32"), ("total_rounds", 2, "uint32"),
        ("red_score", 3, "uint32"), ("blue_score", 4, "uint32"),
        ("current_stage", 5, "uint32"), ("stage_countdown_sec", 6, "int32"),
        ("stage_elapsed_sec", 7, "int32"), ("is_paused", 8, "bool"),
        ("game_result", 9, "uint32"), ("end_reason", 10, "uint32"),
    ],
    "GlobalUnitStatus": [
        ("base_health", 1, "uint32"), ("base_status", 2, "uint32"),
        ("base_shield", 3, "uint32"), ("outpost_R_health", 4, "uint32"),
        ("outpost_R_status", 5, "uint32"), ("enemy_base_health", 6, "uint32"),
        ("enemy_base_status", 7, "uint32"), ("enemy_base_shield", 8, "uint32"),
        ("outpost_B_health", 9, "uint32"), ("outpost_B_status", 10, "uint32"),
        ("robot_health", 11, "repeated uint32"), ("robot_bullets", 12, "repeated int32"),
        ("total_damage_ally", 13, "uint32"), ("total_damage_enemy", 14, "uint32"),
        ("total_CP_ally", 15, "uint32"), ("total_CP_enemy", 16, "uint32"),
    ],
    "GlobalLogisticsStatus": [
        ("remaining_economy", 1, "uint32"), ("total_economy_obtained", 2, "uint64"),
        ("tech_level", 3, "uint32"), ("encryption_level", 4, "uint32"),
    ],
    "RobotStaticStatus": [
        ("connection_state", 1, "uint32"), ("field_state", 2, "uint32"),
        ("alive_state", 3, "uint32"), ("robot_id", 4, "uint32"),
        ("robot_type", 5, "uint32"), ("performance_system_shooter", 6, "uint32"),
        ("performance_system_chassis", 7, "uint32"), ("level", 8, "uint32"),
        ("max_health", 9, "uint32"), ("max_heat", 10, "uint32"),
        ("heat_cooldown_rate", 11, "float"), ("max_power", 12, "uint32"),
        ("max_buffer_energy", 13, "uint32"), ("max_chassis_energy", 14, "uint32"),
    ],
    "RobotDynamicStatus": [
        ("current_health", 1, "uint32"), ("current_heat", 2, "float"),
        ("last_projectile_fire_rate", 3, "float"), ("reserved", 4, "uint32"),
        ("current_buffer_energy", 5, "uint32"), ("current_experience", 6, "uint32"),
        ("experience_for_upgrade", 7, "uint32"), ("total_projectiles_fired", 8, "uint32"),
        ("remaining_ammo", 9, "uint32"), ("is_out_of_combat", 10, "bool"),
        ("out_of_combat_countdown", 11, "uint32"), ("can_remote_heal", 12, "bool"),
        ("can_remote_ammo", 13, "bool"),
    ],
    "RobotInjuryStat": [
        ("total_damage", 1, "uint32"), ("collision_damage", 2, "uint32"),
        ("small_projectile_damage", 3, "uint32"), ("large_projectile_damage", 4, "uint32"),
        ("dart_splash_damage", 5, "uint32"), ("module_offline_damage", 6, "uint32"),
        ("offline_damage", 7, "uint32"), ("penalty_damage", 8, "uint32"),
        ("server_kill_damage", 9, "uint32"), ("killer_id", 10, "uint32"),
    ],
    "RobotRespawnStatus": [
        ("is_pending_respawn", 1, "bool"), ("total_respawn_progress", 2, "uint32"),
        ("current_respawn_progress", 3, "uint32"), ("can_free_respawn", 4, "bool"),
        ("gold_cost_for_respawn", 5, "uint32"), ("can_pay_for_respawn", 6, "bool"),
    ],
    "GlobalSpecialMechanism": [
        ("mechanism_id", 1, "repeated uint32"), ("mechanism_time_sec", 2, "repeated int32"),
    ],
}


def require(condition, description):
    if not condition:
        raise AssertionError(description)


def inspect(executable, topic, path, *, with_role=False):
    result = subprocess.run([str(executable), "--decode-role" if with_role else "--decode", topic, str(path)],
                            check=True, capture_output=True, text=True, encoding="utf-8")
    return json.loads(result.stdout)


def check_max_health(executable, path):
    # §2.2.10: raw field 9, independent of the value and presence of adjacent fields.
    for wire, expected in (
        ("20 03 48 c8 01", {"robot_id": 3, "max_health": 200}),
        ("20 67 48 00", {"robot_id": 103, "max_health": 0}),
        ("20 67 50 01", {"robot_id": 103, "max_heat": 1}),
        ("20 03 48 ff ff ff ff 0f", {"robot_id": 3, "max_health": 4294967295}),
    ):
        payload = bytes.fromhex(wire)
        fields = {f.name: v for f, v in pb.RobotStaticStatus.FromString(payload).ListFields()}
        require(fields == expected and pb.RobotStaticStatus(**expected).SerializeToString() == payload,
                f"Python max_health mismatch: {wire}")
        path.write_bytes(payload)
        require(inspect(executable, "RobotStaticStatus", path) == expected, f"C++ max_health mismatch: {wire}")
    for wire in ("20034a0101", "206748014a00", "2003488080808010",
                 "20674880808080104801", "20034880808080808080808002", "20674880"):
        path.write_bytes(bytes.fromhex(wire))
        result = subprocess.run([str(executable), "--decode", "RobotStaticStatus", str(path)], capture_output=True)
        require(result.returncode == 1, f"Malformed max_health accepted: {wire}")
    print("PASS: T-019 max_health, four literal samples and six malformed reports.")


def check_heat(executable, path):
    # Protocol §§2.2.10–11. Independent bytes for both static fields and the dynamic reading.
    fixtures = (
        ("RobotStaticStatus", "20 03 48 c8 01 50 28 5d 00 00 40 41",
         {"robot_id": 3, "max_health": 200, "max_heat": 40, "heat_cooldown_rate": 12}),
        ("RobotStaticStatus", "20 67 50 00", {"robot_id": 103, "max_heat": 0}),
        ("RobotStaticStatus", "20 03 48 00 5d 00 00 40 41",
         {"robot_id": 3, "max_health": 0, "heat_cooldown_rate": 12}),
        ("RobotStaticStatus", "20 67 50 ff ff ff ff 0f", {"robot_id": 103, "max_heat": 4294967295}),
        ("RobotStaticStatus", "20 03 50 28 5d 00 00 46 41 60 01",
         {"robot_id": 3, "max_heat": 40, "heat_cooldown_rate": 12.375, "max_power": 1}),
        ("RobotStaticStatus", "20 67 5d 00 00 00 00", {"robot_id": 103, "heat_cooldown_rate": 0.0}),
        ("RobotStaticStatus", "20 03 50 28 60 01", {"robot_id": 3, "max_heat": 40, "max_power": 1}),
        ("RobotStaticStatus", "20 67 5d cd cc cc 3d", {"robot_id": 103, "heat_cooldown_rate": 0.10000000149011612}),
        ("RobotStaticStatus", "20 03 5d 01 00 00 00", {"robot_id": 3, "heat_cooldown_rate": 2.0 ** -149}),
        ("RobotStaticStatus", "20 67 5d ff ff 7f 7f", {"robot_id": 103, "heat_cooldown_rate": 3.4028234663852886e38}),
        ("RobotStaticStatus", "20 03 5d 00 00 00 bf", {"robot_id": 3, "heat_cooldown_rate": -0.5}),
        ("RobotDynamicStatus", "08 89 01 15 00 40 83 42", {"current_health": 137, "current_heat": 65.625}),
        ("RobotDynamicStatus", "15 00 00 00 00", {"current_heat": 0.0}),
        ("RobotDynamicStatus", "08 00", {"current_health": 0}),
    )
    for topic, wire, expected in fixtures:
        payload = bytes.fromhex(wire)
        message = getattr(pb, topic)
        fields = {f.name: v for f, v in message.FromString(payload).ListFields()}
        require(fields == expected and message(**expected).SerializeToString() == payload,
                f"Python heat fields or wire mismatch: {wire}")
        path.write_bytes(payload)
        require(inspect(executable, topic, path) == expected, f"C++ heat fields mismatch: {wire}")
    malformed = ("2003520101", "206750015200", "2003508080808010",
                 "20675080808080105001", "20035080808080808080808002", "20675080",
                 "20035801", "20675a0400004641", "20035d000046", "20675d0000807f", "20035d000080ff",
                 "20675d0000c07f", "20035d0000c07f5d00004641", "20675d000046415800", "200358005d00004641")
    for wire in malformed:
        path.write_bytes(bytes.fromhex(wire))
        result = subprocess.run([str(executable), "--decode", "RobotStaticStatus", str(path)], capture_output=True)
        require(result.returncode == 1, f"Malformed static heat sample accepted: {wire}")
    print(f"PASS: T-019 heat, {len(fixtures)} literal samples and {len(malformed)} malformed reports.")


def check_power_and_energy_limits(executable, path):
    # §2.2.10: hand-encoded tags 12–14 and independently chosen adjacent values.
    power = (
        ("20 03 5d 00 00 46 41 60 2d 68 35 70 89 01",
         {"robot_id": 3, "heat_cooldown_rate": 12.375, "max_power": 45,
          "max_buffer_energy": 53, "max_chassis_energy": 137}),
        ("20 67 60 00", {"robot_id": 103, "max_power": 0}),
        ("20 03 68 35 70 89 01", {"robot_id": 3, "max_buffer_energy": 53, "max_chassis_energy": 137}),
        ("20 67 60 ff ff ff ff 0f", {"robot_id": 103, "max_power": 4294967295}),
    )
    buffer_energy = (
        ("20 03 60 2d 68 3c 70 89 01",
         {"robot_id": 3, "max_power": 45, "max_buffer_energy": 60, "max_chassis_energy": 137}),
        ("20 67 68 00", {"robot_id": 103, "max_buffer_energy": 0}),
        ("20 03 60 2d 70 89 01", {"robot_id": 3, "max_power": 45, "max_chassis_energy": 137}),
        ("20 67 68 ff ff ff ff 0f", {"robot_id": 103, "max_buffer_energy": 4294967295}),
    )
    chassis_energy = (
        ("20 03 60 50 68 34 70 ac 02",
         {"robot_id": 3, "max_power": 80, "max_buffer_energy": 52, "max_chassis_energy": 300}),
        ("20 67 70 00", {"robot_id": 103, "max_chassis_energy": 0}),
        ("20 03 60 50 68 34", {"robot_id": 3, "max_power": 80, "max_buffer_energy": 52}),
        ("20 67 70 ff ff ff ff 0f", {"robot_id": 103, "max_chassis_energy": 4294967295}),
    )
    samples = power + buffer_energy + chassis_energy
    for wire, expected in samples:
        payload = bytes.fromhex(wire)
        fields = {f.name: v for f, v in pb.RobotStaticStatus.FromString(payload).ListFields()}
        require(fields == expected and pb.RobotStaticStatus(**expected).SerializeToString() == payload,
                f"Python static limit mismatch: {wire}")
        path.write_bytes(payload)
        require(inspect(executable, "RobotStaticStatus", path) == expected, f"C++ static limit mismatch: {wire}")
    malformed = ("2003620101", "206760016500000000", "200362006001", "2003608080808010",
                 "20676080808080106001", "20036080808080808080808002", "20676080",
                 "20036a0101", "206768016d00000000", "20036a006801", "2003688080808010",
                 "20676880808080106801", "20036880808080808080808002", "20676880",
                 "2003720101", "206770017500000000", "200372007001", "2003708080808010",
                 "20677080808080107001", "20037080808080808080808002", "20677080")
    for wire in malformed:
        path.write_bytes(bytes.fromhex(wire))
        result = subprocess.run([str(executable), "--decode", "RobotStaticStatus", str(path)], capture_output=True)
        require(result.returncode == 1, f"Malformed static limit accepted: {wire}")
    print(f"PASS: T-019 power and energy limits, {len(samples)} literal samples "
          f"and {len(malformed)} malformed reports.")


def check_dynamic_scalar(executable, path, label, samples, malformed):
    topic = "RobotDynamicStatus"
    for wire, expected in samples:
        payload = bytes.fromhex(wire)
        fields = {f.name: v for f, v in pb.RobotDynamicStatus.FromString(payload).ListFields()}
        require(fields == expected and pb.RobotDynamicStatus(**expected).SerializeToString() == payload,
                f"Python {label} mismatch: {wire}")
        path.write_bytes(payload)
        require(inspect(executable, topic, path) == expected, f"C++ {label} mismatch: {wire}")
    for wire in malformed:
        path.write_bytes(bytes.fromhex(wire))
        result = subprocess.run([str(executable), "--decode", topic, str(path)], capture_output=True)
        require(result.returncode == 1, f"Malformed {label} accepted: {wire}")
    print(f"PASS: T-020 {label}, {len(samples)} literal samples and {len(malformed)} malformed reports.")


def check_dynamic_samples(executable, path):
    neighbors = {"current_buffer_energy": 27, "can_remote_heal": False}
    check_dynamic_scalar(executable, path, "current health", (
        ("08 89 01 28 1b 60 00", {**neighbors, "current_health": 137}),
        ("08 00 28 1b 60 00", {**neighbors, "current_health": 0}),
        ("28 1b 60 00", neighbors),
        ("08 ff ff ff ff 0f 28 1b 60 00", {**neighbors, "current_health": 4294967295}),
    ), ("0a0101", "08010d00000000", "0a000801", "088080808010",
        "0880808080100801", "0880808080808080808002", "0880"))
    neighbors = {"reserved": 0, "current_experience": 17}
    check_dynamic_scalar(executable, path, "current energy", (
        ("20 00 28 ac 02 30 11", {**neighbors, "current_buffer_energy": 300}),
        ("20 00 28 00 30 11", {**neighbors, "current_buffer_energy": 0}),
        ("20 00 30 11", neighbors),
        ("20 00 28 ff ff ff ff 0f 30 11", {**neighbors, "current_buffer_energy": 4294967295}),
    ), ("2a0101", "28012d00000000", "2a002801", "288080808010",
        "2880808080102801", "2880808080808080808002", "2880"))
    neighbors = {"current_buffer_energy": 27, "experience_for_upgrade": 37}
    check_dynamic_scalar(executable, path, "current experience", (
        ("28 1b 30 a6 04 38 25", {**neighbors, "current_experience": 550}),
        ("28 1b 30 00 38 25", {**neighbors, "current_experience": 0}),
        ("28 1b 38 25", neighbors),
        ("28 1b 30 ff ff ff ff 0f 38 25", {**neighbors, "current_experience": 4294967295}),
    ), ("320101", "30013500000000", "32003001", "308080808010",
        "3080808080103001", "3080808080808080808002", "3080"))
    neighbors = {"current_buffer_energy": 27, "current_experience": 550}
    check_dynamic_scalar(executable, path, "experience for upgrade", (
        ("28 1b 30 a6 04 38 ac 02", {**neighbors, "experience_for_upgrade": 300}),
        ("28 1b 30 a6 04 38 00", {**neighbors, "experience_for_upgrade": 0}),
        ("28 1b 30 a6 04", neighbors),
        ("28 1b 30 a6 04 38 ff ff ff ff 0f", {**neighbors, "experience_for_upgrade": 4294967295}),
    ), ("3a0101", "38013d00000000", "3a003801", "388080808010",
        "3880808080103801", "3880808080808080808002", "3880"))
    neighbors = {"remaining_ammo": 137, "can_remote_ammo": False}
    check_dynamic_scalar(executable, path, "cumulative count", (
        ("40 25 48 89 01 68 00", {**neighbors, "total_projectiles_fired": 37}),
        ("40 00 48 89 01 68 00", {**neighbors, "total_projectiles_fired": 0}),
        ("48 89 01 68 00", neighbors),
        ("40 ff ff ff ff 0f 48 89 01 68 00", {**neighbors, "total_projectiles_fired": 4294967295}),
    ), ("420101", "40014500000000", "42004001", "408080808010",
        "4080808080104001", "4080808080808080808002", "4080"))
    neighbors = {"total_projectiles_fired": 37, "can_remote_ammo": False}
    check_dynamic_scalar(executable, path, "remaining allowance", (
        ("40 25 48 89 01 68 00", {**neighbors, "remaining_ammo": 137}),
        ("40 25 48 00 68 00", {**neighbors, "remaining_ammo": 0}),
        ("40 25 68 00", neighbors),
        ("40 25 48 ff ff ff ff 0f 68 00", {**neighbors, "remaining_ammo": 4294967295}),
    ), ("4a0101", "48014d00000000", "4a004801", "488080808010",
        "4880808080104801", "4880808080808080808002", "4880"))
    neighbors = {"out_of_combat_countdown": 6, "can_remote_heal": True, "can_remote_ammo": False}
    check_dynamic_scalar(executable, path, "out-of-combat flag", (
        ("50 01 58 06 60 01 68 00", {"is_out_of_combat": True, **neighbors}),
        ("50 00 58 06 60 01 68 00", {"is_out_of_combat": False, **neighbors}),
        ("58 06 60 01 68 00", neighbors),
        ("50 00", {"is_out_of_combat": False}),
        ("50 01", {"is_out_of_combat": True}),
    ), ("520101", "50015500000000", "52005001", "5002", "50025000", "50005002",
        "5080808080808080808002", "5080"))
    neighbors = {"is_out_of_combat": False, "can_remote_heal": True}
    check_dynamic_scalar(executable, path, "out-of-combat countdown", (
        ("50 00 58 06 60 01", {**neighbors, "out_of_combat_countdown": 6}),
        ("50 00 58 00 60 01", {**neighbors, "out_of_combat_countdown": 0}),
        ("50 00 60 01", neighbors),
        ("50 00 58 ff ff ff ff 0f 60 01", {**neighbors, "out_of_combat_countdown": 4294967295}),
        ("50 01 58 03", {"is_out_of_combat": True, "out_of_combat_countdown": 3}),
        ("58 00", {"out_of_combat_countdown": 0}),
    ), ("5a0101", "58015d00000000", "5a005801", "588080808010",
        "5880808080105801", "5880808080808080808002", "5880"))
    neighbors = {"current_health": 137, "is_out_of_combat": False, "out_of_combat_countdown": 6,
                 "can_remote_ammo": False}
    check_dynamic_scalar(executable, path, "remote heal permission", (
        ("08 89 01 50 00 58 06 60 01 68 00", {**neighbors, "can_remote_heal": True}),
        ("08 89 01 50 00 58 06 60 00 68 00", {**neighbors, "can_remote_heal": False}),
        ("08 89 01 50 00 58 06 68 00", neighbors),
        ("60 00", {"can_remote_heal": False}),
        ("60 01", {"can_remote_heal": True}),
    ), ("620101", "60016500000000", "62006001", "6002", "60026000", "60006002",
        "6080808080808080808002", "6080"))
    neighbors = {"remaining_ammo": 137, "is_out_of_combat": False, "out_of_combat_countdown": 6,
                 "can_remote_heal": False}
    check_dynamic_scalar(executable, path, "remote ammo permission", (
        ("48 89 01 50 00 58 06 60 00 68 01", {**neighbors, "can_remote_ammo": True}),
        ("48 89 01 50 00 58 06 60 00 68 00", {**neighbors, "can_remote_ammo": False}),
        ("48 89 01 50 00 58 06 60 00", neighbors),
        ("68 00", {"can_remote_ammo": False}),
        ("68 01", {"can_remote_ammo": True}),
    ), ("6a0101", "68016d00000000", "6a006801", "6802", "68026800", "68006802",
        "6880808080808080808002", "6880"))


def check_rune_status_sync(exe, fixtures):
    # §2.2.27, PDF 72–73. Keep the raw state and finite ring value even
    # when the receiver lacks the context to use the average.
    topic = "RuneStatusSync"
    path = fixtures / f"python-{topic}.bin"
    descriptor = pb.RuneStatusSync.DESCRIPTOR
    require(descriptor.full_name == "rm27.wire.RuneStatusSync" and
            [(f.name, f.number, f.type, f.is_repeated, f.has_presence) for f in descriptor.fields] == [
                ("rune_status", 1, 13, False, True), ("activated_arms", 2, 13, False, True),
                ("average_rings", 3, 2, False, True)], f"{topic}: optional uint32, uint32, float")

    fixture = (fixtures / f"{topic}.bin").read_bytes()
    require(fixture == bytes.fromhex("08 02 10 04 1d 0000e840"), f"{topic}: C++ fixture bytes")
    maximum = float.fromhex("0x1.fffffep127")
    samples = [
        (fixture, {"rune_status": 2, "activated_arms": 4, "average_rings": 7.25}),
        (bytes.fromhex("08 01 10 00 1d 00000000"), {"rune_status": 1, "activated_arms": 0, "average_rings": 0.0}),
        (bytes.fromhex("08 03 10 05 1d 000020c0"), {"rune_status": 3, "activated_arms": 5, "average_rings": -2.5}),
        (bytes.fromhex("08 7f 1d 00000080"), {"rune_status": 127, "average_rings": -0.0}),
        (bytes.fromhex("08 ffffffff0f 10 ffffffff0f 1d ffff7f7f"),
         {"rune_status": 4294967295, "activated_arms": 4294967295, "average_rings": maximum}),
        (bytes.fromhex("1d ffff7fff"), {"average_rings": -maximum}),
        (bytes.fromhex("1d 01000000"), {"average_rings": 2**-149}),
    ]
    zeroes = (("rune_status", "0800"), ("activated_arms", "1000"), ("average_rings", "1d00000000"))
    for mask in range(8):
        selected = [pair for i, pair in enumerate(zeroes) if mask & (1 << i)]
        samples.append((bytes.fromhex("".join(raw for _, raw in selected)), {name: 0 for name, _ in selected}))
    for payload, expected in samples:
        require(pb.RuneStatusSync(**expected).SerializeToString() == payload, f"{topic}: Python bytes for {expected}")

    # Valid duplicates replace earlier values. Unknown fields may contain
    # what would be malformed known fields at the top level.
    extra = [
        (bytes.fromhex("1d 0000e840 10 04 08 01 10 00 1d 00000000 08 03"),
         {"rune_status": 3, "activated_arms": 0, "average_rings": 0.0}),
        (bytes.fromhex("22 0b 1d 0000c07f 08 8080808010 10 02"), {"activated_arms": 2}),
        (bytes.fromhex("20 ffffffffffffffffff01 25 0000807f 08 01"), {"rune_status": 1}),
        (bytes.fromhex("23 1d 000080ff 24 1d 0000e840"), {"average_rings": 7.25}),
    ]
    for payload, expected in samples + extra:
        fields = {field.name: value for field, value in pb.RuneStatusSync.FromString(payload).ListFields()}
        require(fields == expected, f"{topic}: Python fields/presence for {payload.hex()}")
        path.write_bytes(payload)
        require(inspect(exe, topic, path) == expected, f"{topic}: C++ fields/presence for {payload.hex()}")

    # Feed the original packet to the strict decoder. A generated parser
    # can silently narrow uint32 or hide a bad value behind a duplicate.
    malformed = [
        "08 02 00", "8880808010 02", "10 04 22 03 00", "23 08 02", "08 02 24",
        "08 02 1d 0000e8", "18 00 1d 0000e840", "1d 0000e840 1a 04 00000000",
        "19 0000000000000000", "1b 1c",
    ]
    for tag, fixed, packed in (("08", "0d", "0a"), ("10", "15", "12")):
        malformed.extend((
            f"{tag} 80", f"{tag} 01 {tag} 8080808010", f"{tag} 8080808010 {tag} 02",
            f"{tag} 80808080808080808002 {tag} 01", f"{fixed} 00000000 {tag} 01", f"{tag} 02 {packed} 0101",
        ))
    for raw in ("0000807f", "000080ff", "0000c07f", "0100807f"):
        malformed.extend((f"08 02 1d {raw}", f"1d {raw} 1d 0000e840 10 04"))
    for wire in malformed:
        path.write_bytes(bytes.fromhex(wire))
        result = subprocess.run([str(exe), "--decode", topic, str(path)], capture_output=True)
        require(result.returncode == 1 and not result.stdout.strip() and result.stderr.strip(),
                f"{topic}: malformed input returned partial data or no diagnostic: {wire}")
    print(f"PASS: T-048/T-063 {topic}, {len(samples) + len(extra)} valid packets including all 8 presence masks, "
          f"{len(malformed)} rejected packets and C++ -> Python fixture.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    args = parser.parse_args()
    executable = args.client_check.resolve(strict=True)
    types = {"uint32": 13, "uint64": 4, "int32": 5, "float": 2, "bool": 8}
    repeated_samples = {
        "robot_health": list(range(321, 329)),
        "robot_bullets": [-1, 0, 33, 44, 66, 77],
        "mechanism_id": [4294967295, 4, 5, 4],
        "mechanism_time_sec": [-2147483648, 0, 33, 2147483647],
    }
    with tempfile.TemporaryDirectory(prefix="rm27-basic-data-") as temp:
        directory = Path(temp)
        check_max_health(executable, directory / "static-health.bin")
        check_heat(executable, directory / "heat.bin")
        check_power_and_energy_limits(executable, directory / "power-and-energy.bin")
        check_dynamic_samples(executable, directory / "dynamic.bin")
        for topic, contract in CONTRACT.items():
            message = getattr(pb, topic)()
            fields = message.DESCRIPTOR.fields_by_name
            require(set(fields) == {item[0] for item in contract}, f"{topic}: field names")
            expected = {}
            for name, number, datatype in contract:
                field = fields[name]
                repeated = datatype.startswith("repeated ")
                require(field.number == number and field.type == types[datatype.split()[-1]],
                        f"{topic}.{name}: field number/type")
                require(field.is_repeated == repeated and field.has_presence != repeated,
                        f"{topic}.{name}: optional/repeated presence")
                if repeated:
                    value = repeated_samples[name]
                    getattr(message, name).extend(value)
                else:
                    value = {"uint32": 4294967295, "uint64": 18446744073709551615,
                             "int32": -2147483648, "float": 12.5, "bool": False}[datatype]
                    setattr(message, name, value)
                expected[name] = str(value) if datatype == "uint64" else value
            path = directory / f"python-{topic}.bin"
            path.write_bytes(message.SerializeToString())
            require(inspect(executable, topic, path) == expected, f"{topic}: Python -> C++ all fields")
            message.Clear()
            path.write_bytes(message.SerializeToString())
            empty_expected = {name: [] for name, _, datatype in contract if datatype.startswith("repeated ")}
            require(inspect(executable, topic, path) == empty_expected, f"{topic}: missing remains missing")
            # Explicit 0/false must survive for every optional field.
            for name, _, datatype in contract:
                if datatype.startswith("repeated "):
                    continue
                setattr(message, name, False if datatype == "bool" else 0)
                empty_expected[name] = "0" if datatype == "uint64" else (False if datatype == "bool" else 0)
            path.write_bytes(message.SerializeToString())
            require(inspect(executable, topic, path) == empty_expected, f"{topic}: explicit zero presence")

        subprocess.run([str(executable), "--emit-fixtures", str(directory)], check=True)
        check_rune_status_sync(executable, directory)
        # §2.2.7: unlike a partial periodic sample, an event needs an ID to be usable.
        fields = pb.Event.DESCRIPTOR.fields
        require([(f.name, f.number, f.type, f.is_repeated, f.has_presence) for f in fields] == [
            ("event_id", 1, 5, False, True), ("param", 2, 9, False, True)], "Event: optional int32 and string")
        path = directory / "python-Event.bin"
        for event_id, parameters in ((2, ("11", "111")), (3, ("10,9.6", "7,8.25", "5,+96E-1")), (4, "12"), (5, "1234"),
                                     (6, "1234"), (7, "12"), (8, "12")):
            for param in parameters:
                event = pb.Event(event_id=event_id, param=param)
                path.write_bytes(event.SerializeToString())
                require(inspect(executable, "Event", path) == {"event_id": event_id, "param": param},
                        "Event: Python -> C++ preserves both fields")

        # §2.2.7 explicitly defines event 13 as a no-argument notification.
        for wire, expected in (("080d", {"event_id": 13}), ("080d1200", {"event_id": 13, "param": ""})):
            path.write_bytes(bytes.fromhex(wire))
            require(inspect(executable, "Event", path) == expected, "Base armor preserves optional presence")
        for wire in ("080d120131", "080d120120", "080d120100", "080d1000", "080d12001000", "080d10001200", "080d1201"):
            path.write_bytes(bytes.fromhex(wire))
            rejected = subprocess.run([str(executable), "--decode", "Event", str(path)], capture_output=True)
            require(rejected.returncode != 0, "Reject malformed base armor notification")

        # §2.2.7 defines no argument semantics for event 14; this slice accepts omitted/empty.
        for wire, expected in (("080e", {"event_id": 14}), ("080e1200", {"event_id": 14, "param": ""})):
            path.write_bytes(bytes.fromhex(wire))
            require(inspect(executable, "Event", path) == expected, "Buffer entry preserves optional presence")
        for wire in ("080e120131", "080e120120", "080e120100", "080e1000", "080e12001000", "080e10001200", "080e1201",
                     "0a00080e", "080e0a00", "0d00000000080e1200", "080e1200090000000000000000",
                     "088e80808010", "088e80808010080e", "080e088e80808010", "08ffffffffffffffffff02080e"):
            path.write_bytes(bytes.fromhex(wire))
            rejected = subprocess.run([str(executable), "--decode", "Event", str(path)], capture_output=True)
            require(rejected.returncode == 1, f"Malformed buffer-entry notification was accepted: {wire}")

        # §2.2.7: Event 15 has a string parameter, including an explicit ASCII '0' for success.
        for code in range(9):
            path.write_bytes(bytes.fromhex("08 0f 12 01") + bytes([0x30 + code]))
            require(inspect(executable, "Event", path) == {"event_id": 15, "param": str(code)},
                    f"Assembly result {code} preserves the wire string")
        # A valid ID or parameter cannot hide a second occurrence of the wrong type.
        path.write_bytes(bytes.fromhex("080f1201301801"))
        require(inspect(executable, "Event", path) == {"event_id": 15, "param": "0"},
                "Genuine extension rejected in assembly result")
        for wire in ("080f", "080f1200", "080f120139", "080f12022d31", "080f12023030", "080f1000", "080f1201",
                     "0a00080f120130", "080f1201300a00", "080f1000120130", "080f1201301000",
                     "088f80808010120138", "088f80808010080f120138", "080f120138088f80808010"):
            path.write_bytes(bytes.fromhex(wire))
            rejected = subprocess.run([str(executable), "--decode", "Event", str(path)], capture_output=True)
            require(rejected.returncode == 1, f"Malformed assembly result was accepted: {wire}")
        # Event 16 has fixed wire examples independent of either generated codec.
        for wire, expected in (("0810", {"event_id": 16}), ("08101200", {"event_id": 16, "param": ""})):
            payload = bytes.fromhex(wire)
            event = pb.Event.FromString(payload)
            require(event.event_id == 16 and event.HasField("param") == ("param" in expected),
                    "Installation notification: Python preserves optional presence")
            require(event.SerializeToString() == payload, "Installation notification: Python preserves bytes")
            path.write_bytes(payload)
            require(inspect(executable, "Event", path) == expected, "Installation notification: C++ preserves fields")
        for wire in ("0810120131", "0810120120", "0810120100", "08101000", "081012001000", "081010001200", "08101201"):
            path.write_bytes(bytes.fromhex(wire))
            rejected = subprocess.run([str(executable), "--decode", "Event", str(path)], capture_output=True)
            require(rejected.returncode == 1, f"Malformed installation notification was accepted: {wire}")
        cpp_expected = {
            "Event": {"event_id": 6, "param": "1"},
            "GameStatus": {"current_stage": 4, "stage_countdown_sec": -1, "is_paused": False,
                           "game_result": 255, "end_reason": 255},
            "GlobalUnitStatus": {"robot_health": list(range(321, 329)),
                                 "robot_bullets": [-1, 0, 333, 334, 336, 337],
                                 "outpost_R_health": 123, "outpost_B_health": 456,
                                 "total_CP_ally": 12, "total_CP_enemy": 34},
            "GlobalLogisticsStatus": {"remaining_economy": 0, "total_economy_obtained": 18446744073709551615},
            "RobotStaticStatus": {"robot_id": 103, "robot_type": 3, "max_health": 600, "max_heat": 240, "heat_cooldown_rate": 12.5},
            "RobotDynamicStatus": {"current_health": 321, "current_heat": 12.5,
                                   "last_projectile_fire_rate": 13.375,
                                   "remaining_ammo": 4294967295, "reserved": 0},
            "RobotInjuryStat": {"total_damage": 4294967295, "penalty_damage": 23, "killer_id": 0},
            "GlobalSpecialMechanism": {"mechanism_id": [1, 3, 6], "mechanism_time_sec": [30, -17, 0]},
            "RobotRespawnStatus": {"is_pending_respawn": True, "total_respawn_progress": 10,
                                   "current_respawn_progress": 3, "can_free_respawn": False,
                                   "gold_cost_for_respawn": 42, "can_pay_for_respawn": True},
        }
        for topic, expected in cpp_expected.items():
            message = getattr(pb, topic)()
            message.ParseFromString((directory / f"{topic}.bin").read_bytes())
            actual = {field.name: list(value) if field.is_repeated else value
                      for field, value in message.ListFields()}
            require(actual == expected, f"{topic}: C++ -> Python fixtures")
        check_fire_rate_wire(executable, directory)

        # P-003 semantic fixtures use the user-designated RM26 convention,
        # adapted using the 2027 appendix. This is not RobotStatus.type's enum.
        roles = {1: "重装", 2: "保留", 3: "步兵", 4: "步兵", 5: "步兵",
                 6: "空中", 7: "哨兵", 8: "飞镖", 9: "雷达"}
        path = directory / "static-role.bin"
        for type_number, name in roles.items():
            message = pb.RobotStaticStatus(robot_type=type_number)
            path.write_bytes(message.SerializeToString())
            decoded = inspect(executable, "RobotStaticStatus", path, with_role=True)
            require(decoded == {"robot_type": type_number, "role": name}, "type fallback cannot invent identity")
            for offset in (0, 100):
                message.robot_id = offset + type_number
                message.robot_type = 900
                path.write_bytes(message.SerializeToString())
                decoded = inspect(executable, "RobotStaticStatus", path, with_role=True)
                require(decoded["robot_id"] == offset + type_number and decoded["role"] == name
                        and decoded["robot_type"] == 900, "known red/blue ID wins without rewriting raw type")
        for value in (0, 10, 11, 900, 4294967295):
            message = pb.RobotStaticStatus(robot_type=value)
            path.write_bytes(message.SerializeToString())
            require(inspect(executable, "RobotStaticStatus", path, with_role=True)
                    == {"robot_type": value, "role": "未知"}, "unknown static type remains raw and unknown")
        path.write_bytes(pb.RobotStaticStatus().SerializeToString())
        require(inspect(executable, "RobotStaticStatus", path, with_role=True) == {"role": "未知"},
                "missing ID/type remains missing")
        path.write_bytes(pb.RobotStaticStatus(robot_id=999, robot_type=6).SerializeToString())
        require(inspect(executable, "RobotStaticStatus", path, with_role=True)["role"] == "空中",
                "unknown ID uses type fallback")

        # Verify the actual simulator encoder against the client interpreter,
        # without replacing this check with two matching handwritten fixtures.
        from simulator.server.state_manager import StateManager
        from simulator.server.mqtt_publisher import MQTTPublisher
        with contextlib.redirect_stdout(io.StringIO()):
            simulator = StateManager()
            publisher = MQTTPublisher(simulator)
            captured = {}
            publisher._publish = lambda topic, payload, qos=1: captured.update({topic: payload})
            for robot_id in (1, 3, 4, 5, 6, 7, 101, 103, 104, 105, 106, 107):
                simulator.select_robot(robot_id)
                publisher.current_robot_id = robot_id
                publisher.publish_robot_static_status()
                path.write_bytes(captured["RobotStaticStatus"])
                decoded = inspect(executable, "RobotStaticStatus", path, with_role=True)
                require(decoded["robot_id"] == robot_id and decoded["robot_type"] == robot_id % 100
                        and decoded["role"] == roles[robot_id % 100],
                        f"simulator -> C++ static role for robot {robot_id}")
    print("PASS: five base PDF contracts, RobotInjuryStat, RobotRespawnStatus and GlobalSpecialMechanism; "
          "Python -> C++ all fields/missing/zero, C++ -> Python fixtures; no MQTT.")
    print("PASS: Event descriptor and Python-to-C++ samples for both destroyed outposts, three large-rune "
          "results, two activations, eight outpost control changes and four base control changes. "
          "Checked nine fixed assembly codes, omitted and empty buffer-entry parameters, "
          "mixed wire types and out-of-range event IDs.")
    print("PASS: P-003 static roles, red/blue precedence, missing/zero/unknown values; no MQTT.")
    print("PASS: actual simulator payload -> C++ roles for all 12 step-1 robots; no MQTT.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
