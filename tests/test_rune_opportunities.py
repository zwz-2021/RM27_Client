"""REQ-048: independent simulator checks for accepted starts, before timeout handling."""

import unittest

from simulator.server.rune_opportunities import RuneOpportunities


class RuneOpportunitiesTest(unittest.TestCase):
    def assert_state(self, ledger, rune_type, red, blue):
        self.assertEqual(ledger.rune_type, rune_type)
        self.assertEqual(ledger.remaining("red"), red)
        self.assertEqual(ledger.remaining("blue"), blue)

    def assert_unknown(self, ledger, round_id):
        self.assert_state(ledger, None, None, None)
        for team in ("red", "blue"):
            for rune_type in (1, 2):
                self.assertIs(ledger.consume(team, rune_type, round_id), False)
        self.assert_state(ledger, None, None, None)

    def test_each_battle_second_without_starts(self):
        # RM27 §5.6.3, §§6.6–6.7: inclusive starts, exclusive ends.
        intervals = (
            (0, 90, 1, 1),
            (90, 180, 1, 2),
            (180, 255, 2, 1),
            (255, 330, 2, 2),
            (330, 420, 2, 3),
        )
        ledger = RuneOpportunities.from_start(1)
        self.assert_state(ledger, 1, 1, 1)
        for start, stop, rune_type, count in intervals:
            for elapsed in range(start, stop):
                with self.subTest(elapsed=elapsed):
                    ledger.advance(1, elapsed)
                    self.assert_state(ledger, rune_type, count, count)

    def test_same_second_never_replenishes_spent_grant(self):
        ledger = RuneOpportunities.from_start(7)
        for elapsed, rune_type in ((0, 1), (90, 1), (180, 2), (255, 2), (330, 2)):
            with self.subTest(elapsed=elapsed):
                ledger.advance(7, elapsed)
                self.assert_state(ledger, rune_type, 1, 1)
                self.assertIs(ledger.consume("blue", rune_type, 7), True)
                ledger.advance(7, elapsed)
                self.assert_state(ledger, rune_type, 1, 0)
                self.assertIs(ledger.consume("blue", rune_type, 7), False)
                self.assertIs(ledger.consume("red", rune_type, 7), True)
                ledger.advance(7, elapsed)
                self.assert_state(ledger, rune_type, 0, 0)
                self.assertIs(ledger.consume("red", rune_type, 7), False)

    def test_skips_accumulation_and_exhaustion_by_team_and_size(self):
        ledger = RuneOpportunities.from_start(4)
        ledger.advance(4, 100)
        self.assert_state(ledger, 1, 2, 2)
        self.assertIs(ledger.consume("red", 1, 4), True)
        ledger.advance(4, 179)
        self.assertIs(ledger.consume("red", 1, 4), True)
        self.assertIs(ledger.consume("red", 1, 4), False)
        self.assert_state(ledger, 1, 0, 2)
        ledger.advance(4, 331)
        self.assert_state(ledger, 2, 3, 3)
        for elapsed, left in ((331, 2), (370, 1), (419, 0)):
            ledger.advance(4, elapsed)
            self.assertIs(ledger.consume("blue", 2, 4), True)
            self.assert_state(ledger, 2, 3, left)
        self.assertIs(ledger.consume("blue", 2, 4), False)
        self.assert_state(ledger, 2, 3, 0)

    def test_wrong_round_or_phase_does_not_spend_or_invalidate(self):
        ledger = RuneOpportunities.from_start(9)
        for elapsed, current, other in ((89, 1, 2), (180, 2, 1)):
            ledger.advance(9, elapsed)
            self.assertIs(ledger.consume("red", current, 8), False)
            self.assertIs(ledger.consume("blue", other, 9), False)
            self.assert_state(ledger, current, 1, 1)
            self.assertIs(ledger.consume("red", current, 9), True)
            self.assert_state(ledger, current, 0, 1)

    def test_elapsed_alone_cannot_establish_history(self):
        ledger = RuneOpportunities()
        self.assert_unknown(ledger, 1)
        for elapsed in (0, 90, 180, 255, 330, 419):
            ledger.advance(1, elapsed)
            self.assert_unknown(ledger, 1)

    def test_rewind_round_change_or_end_requires_new_trusted_start(self):
        for round_id, elapsed in ((1, 254), (2, 0), (2, 256), (1, 420), (1, 2**31 - 1)):
            with self.subTest(round_id=round_id, elapsed=elapsed):
                ledger = RuneOpportunities.from_start(1)
                ledger.advance(1, 255)
                self.assertIs(ledger.consume("blue", 2, 1), True)
                self.assert_state(ledger, 2, 2, 1)
                ledger.advance(round_id, elapsed)
                self.assert_unknown(ledger, round_id)
                for observed_round in (round_id, 1):
                    ledger.advance(observed_round, 330)
                    self.assert_unknown(ledger, observed_round)
                self.assert_state(RuneOpportunities.from_start(2), 1, 1, 1)

    def test_invalid_arguments_leave_balances_and_clock_unchanged(self):
        ledger = RuneOpportunities.from_start(1)
        ledger.advance(1, 90)
        self.assertIs(ledger.consume("red", 1, 1), True)

        def check_invalid(operation, *args):
            with self.subTest(operation=operation.__name__, args=args):
                with self.assertRaises(ValueError):
                    operation(*args)
                self.assert_state(ledger, 1, 1, 2)

        for team in ("", "RED", "green", 1, None, []):
            check_invalid(ledger.remaining, team)
            check_invalid(ledger.consume, team, 1, 1)
        for rune_type in (0, 3, True, 1.0, "1", None):
            check_invalid(ledger.consume, "blue", rune_type, 1)
        for round_id in (-1, 0, 2**32, True, 1.0, "1", None):
            check_invalid(RuneOpportunities.from_start, round_id)
            check_invalid(ledger.advance, round_id, 330)
            check_invalid(ledger.consume, "blue", 1, round_id)
        for elapsed in (-1, 2**31, False, 90.0, "90", None):
            check_invalid(ledger.advance, 1, elapsed)
        ledger.advance(1, 91)
        self.assert_state(ledger, 1, 1, 2)
        self.assertIs(ledger.consume("blue", 1, 1), True)
        self.assert_state(ledger, 1, 1, 1)

    def test_maximum_round_id(self):
        round_id = 2**32 - 1
        ledger = RuneOpportunities.from_start(round_id)
        ledger.advance(round_id, 419)
        self.assertIs(ledger.consume("blue", 2, round_id), True)
        self.assert_state(ledger, 2, 3, 2)


if __name__ == "__main__":
    unittest.main()
