"""Tests for order66.negotiation_tracker — check-in decay logic."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from order66.negotiation_tracker import (
    CADENCE_RESET_THRESHOLD,
    DEFAULT_MAX_TURNS,
    MIN_INTERVAL,
    NegotiationTracker,
)


class TestDecayProgression:
    def test_no_check_before_first_interval(self):
        t = NegotiationTracker(max_turns=10, decay=True)
        for _ in range(9):
            assert t.check_turn() is None

    def test_first_check_at_max_turns(self):
        t = NegotiationTracker(max_turns=10, decay=True)
        for _ in range(9):
            t.check_turn()
        assert t.check_turn() == "check_in"

    def test_decay_halves_interval(self):
        t = NegotiationTracker(max_turns=20, decay=True)
        # First check at 20
        for _ in range(20):
            t.check_turn()
        # Next check at 20 + 10 = turn 30
        for _ in range(9):
            assert t.check_turn() is None
        assert t.check_turn() == "check_in"

    def test_full_decay_sequence(self):
        t = NegotiationTracker(max_turns=20, decay=True)
        turn = 0
        check_turns = []
        for _ in range(200):
            turn += 1
            result = t.check_turn()
            if result is not None:
                check_turns.append((turn, result))
                if result == "cadence_reset":
                    break

        # Decay: 20 -> 10 -> 5 -> 2 (5//2=2), then at minimum
        assert check_turns[0] == (20, "check_in")   # interval was 20, decays to 10
        assert check_turns[1] == (30, "check_in")   # interval was 10, decays to 5
        assert check_turns[2] == (35, "check_in")   # interval was 5, decays to 2
        assert check_turns[3] == (37, "check_in")   # interval=2, at_min count=1
        assert check_turns[4] == (39, "check_in")   # at_min count=2
        assert check_turns[5] == (41, "check_in")   # at_min count=3
        assert check_turns[6] == (43, "cadence_reset")

    def test_decay_floors_at_minimum(self):
        t = NegotiationTracker(max_turns=4, decay=True)
        # First check at 4
        for _ in range(4):
            t.check_turn()
        assert t.current_interval == MIN_INTERVAL


class TestNoDecay:
    def test_fixed_interval(self):
        t = NegotiationTracker(max_turns=5, decay=False)
        check_turns = []
        for turn in range(1, 21):
            result = t.check_turn()
            if result is not None:
                check_turns.append(turn)
        assert check_turns == [5, 10, 15, 20]

    def test_never_cadence_reset(self):
        t = NegotiationTracker(max_turns=2, decay=False)
        for _ in range(100):
            result = t.check_turn()
            assert result != "cadence_reset"

    def test_all_checks_are_check_in(self):
        t = NegotiationTracker(max_turns=3, decay=False)
        results = []
        for _ in range(30):
            r = t.check_turn()
            if r is not None:
                results.append(r)
        assert all(r == "check_in" for r in results)


class TestDisabled:
    def test_zero_always_none(self):
        t = NegotiationTracker(max_turns=0, decay=True)
        for _ in range(100):
            assert t.check_turn() is None

    def test_disabled_property(self):
        assert NegotiationTracker(max_turns=0).disabled is True
        assert NegotiationTracker(max_turns=1).disabled is False

    def test_negative_treated_as_zero(self):
        t = NegotiationTracker(max_turns=-5)
        assert t.disabled is True


class TestCadenceReset:
    def test_reset_sets_new_interval(self):
        t = NegotiationTracker(max_turns=2, decay=True)
        t.reset_cadence(15)
        assert t.current_interval == 15
        assert t.turns_since_last_check == 0
        assert t.times_at_minimum == 0

    def test_reset_minimum_enforced(self):
        t = NegotiationTracker(max_turns=10)
        t.reset_cadence(1)
        assert t.current_interval == MIN_INTERVAL

    def test_decay_restarts_after_reset(self):
        t = NegotiationTracker(max_turns=4, decay=True)
        # Drive to cadence_reset
        for _ in range(200):
            result = t.check_turn()
            if result == "cadence_reset":
                break

        t.reset_cadence(10)
        # Should now check at 10 turns, then decay from there
        check_turns = []
        for turn in range(1, 30):
            result = t.check_turn()
            if result is not None:
                check_turns.append((turn, result))
        assert check_turns[0] == (10, "check_in")
        assert check_turns[1] == (15, "check_in")  # 10 / 2 = 5


class TestEdgeCases:
    def test_max_turns_two(self):
        t = NegotiationTracker(max_turns=2, decay=True)
        results = []
        for _ in range(8):
            r = t.check_turn()
            if r is not None:
                results.append(r)
        # At min from start: check_in at 2,4,6 (times_at_min 1,2,3), cadence_reset at 8
        check_ins = [r for r in results if r == "check_in"]
        cadence_resets = [r for r in results if r == "cadence_reset"]
        assert len(check_ins) == CADENCE_RESET_THRESHOLD
        assert len(cadence_resets) == 1

    def test_max_turns_three(self):
        t = NegotiationTracker(max_turns=3, decay=True)
        # First check at 3, then interval = max(2, 3//2) = 2
        for _ in range(3):
            t.check_turn()
        assert t.current_interval == MIN_INTERVAL

    def test_default_values(self):
        t = NegotiationTracker()
        assert t.max_turns == DEFAULT_MAX_TURNS
        assert t.decay is True
        assert t.disabled is False


class TestDescribeSchedule:
    def test_disabled_description(self):
        t = NegotiationTracker(max_turns=0)
        desc = t.describe_schedule()
        assert "No periodic check-ins" in desc

    def test_decay_description(self):
        t = NegotiationTracker(max_turns=20, decay=True)
        desc = t.describe_schedule()
        assert "20" in desc
        assert "halving" in desc

    def test_fixed_description(self):
        t = NegotiationTracker(max_turns=10, decay=False)
        desc = t.describe_schedule()
        assert "10" in desc
        assert "fixed" in desc
