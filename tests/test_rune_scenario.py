"""REQ-048: isolated battle clock and independent attempts under RM27 §5.6.3."""

import unittest

from simulator.server.rune_scenario import RuneScenario


class RuneScenarioTest(unittest.TestCase):
    def assert_teams(self, scene, red, blue):
        for team, expected in (("red", red), ("blue", blue)):
            self.assertEqual((scene.status(team), scene.remaining(team)), expected, team)

    def test_every_start_with_deadline_inside_its_phase(self):
        for kind, starts in ((1, range(160)), (2, range(180, 400))):
            for begin in starts:
                with self.subTest(begin=begin):
                    scene = RuneScenario.from_start(7)
                    scene.advance(7, begin)
                    self.assertIs(scene.start("red", kind, 7), True)
                    self.assertIs(scene.start("blue", kind, 7), True)
                    scene.advance(7, begin + 19)
                    self.assertEqual(scene.status("red"), 2)
                    self.assertIs(scene.complete("blue", kind, 7), True)
                    scene.advance(7, begin + 20)
                    self.assertEqual(scene.status("red"), 1)
                    self.assertEqual(scene.status("blue"), 3)
                    self.assertIs(scene.complete("red", kind, 7), False)

    def test_repeated_commands_and_stopped_clock_keep_original_deadline(self):
        for kind, begin in ((1, 90), (2, 255)):
            with self.subTest(kind=kind):
                scene = RuneScenario.from_start(2)
                scene.advance(2, begin)
                self.assertIs(scene.start("blue", kind, 2), True)
                for offset in (0, 1, 1, 10, 19, 19):
                    scene.advance(2, begin + offset)
                    self.assertIs(scene.start("blue", kind, 2), False)
                    self.assert_teams(scene, (1, 2), (2, 1))
                scene.advance(2, begin + 20)
                self.assert_teams(scene, (1, 2), (1, 1))
                self.assertIs(scene.start("blue", kind, 2), True)
                scene.advance(2, begin + 20)
                self.assert_teams(scene, (1, 2), (2, 0))
                scene.advance(2, begin + 47)
                self.assertIs(scene.start("blue", kind, 2), False)
                self.assert_teams(scene, (1, 2), (1, 0))

    def test_grant_during_attempt_does_not_restart_either_clock(self):
        for kind, grant in ((1, 90), (2, 255)):
            with self.subTest(grant=grant):
                scene = RuneScenario.from_start(4)
                scene.advance(4, grant - 18)
                self.assertIs(scene.start("red", kind, 4), True)
                self.assert_teams(scene, (2, 0), (1, 1))
                scene.advance(4, grant)
                self.assertIs(scene.start("blue", kind, 4), True)
                self.assert_teams(scene, (2, 1), (2, 1))
                scene.advance(4, grant + 2)
                self.assert_teams(scene, (1, 1), (2, 1))
                scene.advance(4, grant + 20)
                self.assert_teams(scene, (1, 1), (1, 1))

    def test_rejections_leave_other_opportunities_and_success_intact(self):
        scene = RuneScenario.from_start(8)
        scene.advance(8, 330)
        self.assertIs(scene.complete("red", 2, 8), False)
        self.assertIs(scene.start("red", 2, 7), False)
        self.assertIs(scene.start("red", 1, 8), False)
        self.assert_teams(scene, (1, 3), (1, 3))
        self.assertIs(scene.start("red", 2, 8), True)
        scene.advance(8, 340)
        self.assertIs(scene.complete("red", 1, 8), False)
        self.assertIs(scene.complete("red", 2, 7), False)
        self.assertIs(scene.complete("blue", 2, 8), False)
        self.assert_teams(scene, (2, 2), (1, 3))
        self.assertIs(scene.complete("red", 2, 8), True)
        scene.advance(8, 351)
        self.assertIs(scene.complete("red", 2, 8), False)
        self.assertIs(scene.start("red", 2, 8), False)
        self.assert_teams(scene, (3, 2), (1, 3))

    def test_timeout_before_phase_change_even_if_clock_skips_deadline(self):
        for target in (180, 255):
            with self.subTest(target=target):
                scene = RuneScenario.from_start(1)
                scene.advance(1, 159)
                self.assertIs(scene.start("red", 1, 1), True)
                scene.advance(1, target)
                self.assertEqual(scene.rune_type, 2)
                self.assertEqual(scene.status("red"), 1)
                self.assertIs(scene.start("red", 2, 1), True)

    def test_unresolved_boundary_blocks_only_affected_team(self):
        # Local guard pending official evidence for timeout or success across 180 s.
        for begin, success in ((160, False), (179, False), (170, True)):
            with self.subTest(begin=begin, success=success):
                scene = RuneScenario.from_start(1)
                scene.advance(1, begin)
                self.assertIs(scene.start("red", 1, 1), True)
                if success:
                    scene.advance(1, 179)
                    self.assertIs(scene.complete("red", 1, 1), True)
                scene.advance(1, 180)
                self.assertEqual(scene.rune_type, 2)
                self.assert_teams(scene, (None, 1), (1, 1))
                self.assertIs(scene.complete("red", 1, 1), False)
                self.assertIs(scene.start("red", 2, 1), False)
                self.assertIs(scene.start("blue", 2, 1), True)
                scene.advance(1, 200)
                self.assert_teams(scene, (None, 1), (1, 0))

    def test_unknown_rewound_changed_or_ended_battle(self):
        for clock in (None, (1, 398), (2, 0), (1, 420)):
            with self.subTest(clock=clock):
                scene = RuneScenario()
                if clock:
                    scene = RuneScenario.from_start(1)
                    scene.advance(1, 399)
                    self.assertIs(scene.start("red", 2, 1), True)
                    self.assertIs(scene.start("blue", 2, 1), True)
                    scene.advance(1, 400)
                    self.assertIs(scene.complete("blue", 2, 1), True)
                    scene.advance(*clock)
                self.assert_teams(scene, (None, None), (None, None))
                scene.advance(1, 401)
                self.assertIsNone(scene.rune_type)
                self.assertIs(scene.complete("red", 2, 1), False)
                self.assertIs(scene.start("blue", 2, 1), False)
                self.assert_teams(scene, (None, None), (None, None))
                self.assert_teams(RuneScenario.from_start(2), (1, 1), (1, 1))

    def test_invalid_inputs_do_not_mutate_or_extend_an_attempt(self):
        scene = RuneScenario.from_start(1)
        self.assertIs(scene.start("red", 1, 1), True)
        scene.advance(1, 10)
        for bad in (True, 1.0, "1", 0, -1, 2**32, None):
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, RuneScenario.from_start, bad)
                self.assertRaises(ValueError, scene.advance, bad, 19)
                for action in (scene.start, scene.complete):
                    for team in ("red", "blue"):
                        self.assertRaises(ValueError, action, team, bad, 1)
                        self.assertRaises(ValueError, action, team, 1, bad)
                self.assert_teams(scene, (2, 0), (1, 1))
        for team in ("RED", "green", [], None):
            self.assertRaises(ValueError, scene.status, team)
            self.assertRaises(ValueError, scene.remaining, team)
            self.assertRaises(ValueError, scene.start, team, 1, 1)
            self.assertRaises(ValueError, scene.complete, team, 1, 1)
        for elapsed in (False, 20.0, -1, 2**31, None):
            self.assertRaises(ValueError, scene.advance, 1, elapsed)
        scene.advance(1, 11)
        self.assert_teams(scene, (2, 0), (1, 1))
        scene.advance(1, 20)
        self.assert_teams(scene, (1, 0), (1, 1))


if __name__ == "__main__":
    unittest.main()
