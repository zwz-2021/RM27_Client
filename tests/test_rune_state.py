"""REQ-048/062: isolated rune starts on the simulator's shared match clock."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from threading import Barrier
from unittest.mock import Mock

from simulator.server.match_simulation_engine import MatchSimulationEngine
from simulator.server.state_manager import StateManager


class RuneStateTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()

    def context(self):
        view = self.state.get_state()
        generation = view["runeScenario"]["generation"]
        self.assertIsInstance(generation, str)
        self.assertTrue(generation)
        return dict(expected_round=view["gameStatus"]["current_round"],
                    expected_generation=generation)

    def begin(self):
        before = self.context()
        self.state.begin_rune_scenario(**before)
        self.assertNotEqual(before["expected_generation"], self.context()["expected_generation"])
        game = self.state.get_state()["gameStatus"]
        self.assertEqual((game["current_stage"], game["stage_elapsed_sec"]), (4, 0))
        self.assert_readings(1, (1, 1), (1, 1))

    def seek(self, elapsed):
        # Leave the countdown alone. Only the elapsed battle clock drives the fixture.
        self.state.set_base_game_status(dict(stage_elapsed_sec=elapsed, is_paused=True))

    def assert_readings(self, kind, red, blue):
        view = self.state.get_state()
        scene = view["runeScenario"]
        self.assertIs(scene["active"], True)
        self.assertEqual(scene["rune_type"], kind)
        for team, (status, count) in (("red", red), ("blue", blue)):
            self.assertEqual(scene["remaining"][team], count)
            self.assertEqual(view["refereeInfoByTeam"][team]["rune_status"], status)
            self.assertEqual(self.state.get_rune_status(team)["rune_status"], status)

    def assert_manual(self):
        scene = self.state.get_state()["runeScenario"]
        self.assertIs(scene["active"], False)
        self.assertIsNone(scene["rune_type"])
        self.assertEqual(scene["remaining"], {"red": None, "blue": None})

    def test_only_explicit_pregame_start_opens_a_scene(self):
        for stage in range(4):
            with self.subTest(stage=stage):
                self.state.set_match_stage(stage)
                self.assert_manual()
                self.begin()
                self.assertRaises(ValueError, self.state.begin_rune_scenario, **self.context())
                self.assert_readings(1, (1, 1), (1, 1))
                self.state.reset_all()
        for stage, countdown in ((4, 420), (4, 180), (5, 0)):
            self.state.set_match_stage(stage, countdown)
            self.assertRaises(ValueError, self.state.begin_rune_scenario, **self.context())
            self.assert_manual()
            self.assertEqual(self.state.get_state()["gameStatus"]["current_stage"], stage)

    def test_engine_clock_cannot_be_taken_over(self):
        for status in ("running", "paused"):
            self.state.set_match_simulation_status({"status": status})
            self.assertRaises(ValueError, self.state.begin_rune_scenario, **self.context())
            self.assert_manual()
            self.assertEqual(self.state.get_state()["gameStatus"]["current_stage"], 0)

    def test_configuring_an_idle_demo_preserves_pause(self):
        engine = MatchSimulationEngine(self.state)
        self.begin()
        self.state.pause_match()
        self.state.start_scenario_rune(1, "blue", **self.context())
        engine.control("configure", speed=2)
        for status in ("idle", "completed", "stopped"):
            self.assertTrue(self.state.get_state()["gameStatus"]["is_paused"])
            self.state.set_match_simulation_status({"status": status})
            self.assertTrue(self.state.get_state()["gameStatus"]["is_paused"])
            self.assert_readings(1, (1, 1), (2, 0))
        self.state.resume_match()
        self.assertFalse(self.state.get_state()["gameStatus"]["is_paused"])

    def test_stopped_clock_timeout_and_detached_snapshot(self):
        self.begin()
        self.state.pause_match()
        self.state.start_scenario_rune(1, "red", **self.context())
        self.seek(19)
        old = self.state.get_state()
        self.assertTrue(old["gameStatus"]["is_paused"])
        self.assertRaises(ValueError, self.state.start_scenario_rune, 1, "red", **self.context())
        self.seek(19)
        self.assert_readings(1, (2, 0), (1, 1))
        self.state.start_scenario_rune(1, "blue", **self.context())
        self.seek(20)
        self.assert_readings(1, (1, 0), (2, 0))
        self.assertRaises(ValueError, self.state.start_scenario_rune, 1, "red", **self.context())
        self.state.set_match_stage(4, 330)
        self.assert_readings(1, (1, 1), (1, 1))
        self.assertEqual(old["gameStatus"]["stage_elapsed_sec"], 19)
        self.assertEqual(old["runeScenario"]["remaining"], {"red": 0, "blue": 1})
        self.assertEqual(old["refereeInfoByTeam"]["red"]["rune_status"], 2)
        self.assertEqual(old["refereeInfoByTeam"]["blue"]["rune_status"], 1)

    def test_jump_across_boundary_and_start_without_intervening_snapshot(self):
        self.begin()
        self.seek(159)
        self.state.start_scenario_rune(1, "red", **self.context())
        self.seek(160)
        self.state.start_scenario_rune(1, "blue", **self.context())
        current = self.context()
        self.seek(255)
        # Red timed out at 179. Blue was unresolved at the phase boundary.
        self.state.start_scenario_rune(2, "red", **current)
        self.assertRaises(ValueError, self.state.start_scenario_rune, 2, "blue", **self.context())
        self.assert_readings(2, (2, 1), (None, 2))
        self.seek(274)
        self.assert_readings(2, (2, 1), (None, 2))
        self.seek(275)
        self.assert_readings(2, (1, 1), (None, 2))
        self.seek(330)
        self.assert_readings(2, (1, 2), (None, 3))

    def test_rewind_and_negative_time_cannot_be_hidden_by_later_edits(self):
        for earlier in (89, -1):
            with self.subTest(earlier=earlier):
                self.begin()
                self.seek(90)
                self.state.start_scenario_rune(1, "blue", **self.context())
                self.seek(earlier)
                self.seek(200)
                self.assert_readings(None, (None, None), (None, None))
                self.assertRaises(ValueError, self.state.start_scenario_rune, 2, "red", **self.context())
                self.state.reset_all()

    def test_invalid_start_does_not_spend_or_change_state(self):
        self.begin()
        for kind, team in ((True, "red"), (1.0, "blue"), ("1", "red"), (2, "red"),
                           (0, "blue"), (1, "RED"), (1, None), (1, [])):
            with self.subTest(kind=kind, team=team):
                self.assertRaises(ValueError, self.state.start_scenario_rune, kind, team, **self.context())
                self.assert_readings(1, (1, 1), (1, 1))

    def test_context_checks_on_begin_start_and_exit(self):
        initial = self.context()
        for bad in (dict(expected_round=True), dict(expected_round=2),
                    dict(expected_generation=""), dict(expected_generation=None)):
            self.assertRaises(ValueError, self.state.begin_rune_scenario, **(initial | bad))
        self.begin()
        active = self.context()
        for bad in (initial, dict(expected_round=2), dict(expected_round=True),
                    dict(expected_generation=None), dict(expected_generation="")):
            self.assertRaises(ValueError, self.state.start_scenario_rune, 1, "red", **(active | bad))
            self.assertRaises(ValueError, self.state.end_rune_scenario, **(active | bad))
            self.assert_readings(1, (1, 1), (1, 1))
        self.state.reset_all()
        self.assert_manual()
        self.assertNotEqual(self.context(), initial)
        self.assertRaises(ValueError, self.state.begin_rune_scenario, **initial)
        self.begin()
        self.assertRaises(ValueError, self.state.start_scenario_rune, 1, "red", **active)
        self.assertRaises(ValueError, self.state.end_rune_scenario, **active)
        self.assert_readings(1, (1, 1), (1, 1))

    def test_leaving_battle_or_changing_round_ends_scene(self):
        for leave in (lambda: self.state.set_match_stage(1),
                      lambda: self.state.set_base_game_status({"current_stage": 0}),
                      lambda: self.state.set_round_config(current_round=2)):
            self.begin()
            self.state.start_scenario_rune(1, "red", **self.context())
            old = self.context()
            leave()
            self.assert_manual()
            self.assertNotEqual(old["expected_generation"], self.context()["expected_generation"])
            self.assertRaises(ValueError, self.state.start_scenario_rune, 1, "blue", **old)
            self.state.reset_all()
        self.state.set_round_config(current_round=2)
        self.begin()
        self.assertEqual(self.context()["expected_round"], 2)
        wrong_round = self.context() | dict(expected_round=1)
        self.assertRaises(ValueError, self.state.start_scenario_rune, 1, "red", **wrong_round)
        self.assert_readings(1, (1, 1), (1, 1))

    def test_back_to_back_stage_changes_do_not_revive_the_previous_battle(self):
        self.begin()
        self.state.start_scenario_rune(1, "red", **self.context())
        old = self.context()
        self.state.set_match_stage(1)
        self.state.set_match_stage(4, 420)
        self.assert_manual()
        self.assertRaises(ValueError, self.state.start_scenario_rune, 1, "blue", **old)

    def test_manual_mutations_are_blocked_until_explicit_exit(self):
        self.begin()
        self.seek(180)
        self.state.start_scenario_rune(2, "blue", **self.context())
        publish = Mock()
        self.assertRaises(ValueError, self.state.activate_rune, 1, "red")
        self.assertRaises(ValueError, self.state.reset_activate_rune, 2, "blue")
        self.assertRaises(ValueError, self.state.set_rune_metrics, 7, "8.25", "blue")
        self.assertRaises(ValueError, self.state.finish_activate_rune, 2, "blue",
                          arms=7, rings="8.25", publish=publish)
        publish.assert_not_called()
        self.assert_readings(2, (1, 1), (2, 0))
        old = self.context()
        clock = self.state.get_state()["gameStatus"]
        self.state.end_rune_scenario(**old)
        self.assert_manual()
        self.assertEqual(self.state.get_state()["gameStatus"], clock)
        self.assertNotEqual(self.context(), old)
        self.state.activate_rune(1, "red")
        self.state.finish_activate_rune(1, "red", publish=publish)
        publish.assert_called_once_with(4, "1")
        self.assertEqual(self.state.get_rune_status("red")["rune_status"], 3)

    def test_failed_manual_notification_stays_retryable(self):
        self.state.activate_rune(2, "blue")
        publish = Mock(side_effect=[None, ValueError("offline"), None])
        self.assertRaises(ValueError, self.state.finish_activate_rune, 2, "blue",
                          arms=7, rings="8.25", publish=publish)
        self.assertRaises(ValueError, self.state.begin_rune_scenario, **self.context())
        self.assert_manual()
        self.state.finish_activate_rune(2, "blue", arms=7, rings="8.25", publish=publish)
        self.assertEqual([call.args for call in publish.call_args_list],
                         [(3, "7,8.25"), (4, "2"), (4, "2")])

    def test_simultaneous_starts_debit_only_once_per_side(self):
        self.begin()
        self.seek(330)
        context = self.context()
        ready = Barrier(8, timeout=5)

        def attempt(team):
            ready.wait()
            try:
                self.state.start_scenario_rune(2, team, **context)
            except ValueError:
                return None
            return team

        with ThreadPoolExecutor(max_workers=8) as workers:
            accepted = list(workers.map(attempt, ["blue", "red"] * 4))
        self.assertCountEqual(accepted, ["red", "blue"] + [None] * 6)
        self.assert_readings(2, (2, 2), (2, 2))

    def test_previous_manual_reading_survives_without_leaking_into_scene(self):
        self.state.activate_rune(2, "blue")
        self.state.set_rune_metrics(5, "7.25", "blue")
        old = self.state.get_state()
        self.begin()
        self.state.start_scenario_rune(1, "red", **self.context())
        view = self.state.get_state()
        self.assertEqual(view["selectedRuneTeam"], "red")
        self.assertEqual(view["refereeInfo"]["rune_status"], 2)
        self.assertEqual(view["refereeInfoByTeam"]["blue"]["average_rings"], 0)
        view["runeScenario"]["remaining"]["red"] = 9
        view["refereeInfoByTeam"]["blue"]["rune_status"] = 3
        self.assert_readings(1, (2, 0), (1, 1))
        self.state.end_rune_scenario(**self.context())
        restored = self.state.get_state()
        for key in ("refereeInfo", "refereeInfoByTeam", "selectedRuneTeam"):
            self.assertEqual(restored[key], old[key])

    def test_unknown_readings_do_not_fabricate_zero_fields(self):
        self.begin()
        self.state.set_stage_countdown(260)
        self.state.start_scenario_rune(1, "blue", **self.context())
        self.state.set_stage_countdown(240)
        self.assert_readings(2, (1, 1), (None, 1))
        unknown = self.state.get_state()["refereeInfoByTeam"]["blue"]
        for key in ("rune_status", "activated_arms", "average_rings"):
            self.assertIsNone(unknown[key])
        self.state.skip_to_battle()
        self.seek(330)
        self.assert_readings(None, (None, None), (None, None))

    def test_scene_excludes_demo_frames_and_expires_on_stop_or_engine_takeover(self):
        self.begin()
        self.state.start_scenario_rune(1, "red", **self.context())
        old = self.context()
        with self.assertRaises(ValueError):
            self.state.apply_match_simulation_frame(
                robot_indices=[], positions=None, robot_health=None,
                current_stage=4, stage_countdown_sec=330, stage_elapsed_sec=90,
                events=[dict(id=4, key="rune_activated", team="blue", param="1")],
                events_enabled=True)
        self.assert_readings(1, (2, 0), (1, 1))
        self.assertEqual(self.state.get_state()["gameStatus"]["stage_elapsed_sec"], 0)
        self.state.set_match_simulation_status({"status": "running"})
        self.assert_manual()
        self.assertNotEqual(self.context(), old)
        self.state.reset_match_simulation()
        self.begin()
        current = self.context()
        self.state.stop()
        self.assert_manual()
        self.assertNotEqual(self.context(), current)


if __name__ == "__main__":
    unittest.main()
