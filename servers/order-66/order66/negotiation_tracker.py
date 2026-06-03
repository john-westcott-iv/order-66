"""NegotiationTracker — deterministic check-in logic for negotiations module.

Pure arithmetic: no engine, no module, no state dependencies.
"""

MIN_INTERVAL = 2
CADENCE_RESET_THRESHOLD = 3
DEFAULT_MAX_TURNS = 20


class NegotiationTracker:
    """Tracks conversation turns and determines when to check in with the user.

    The tracker supports two modes:
    - decay=True: interval halves after each check-in (floor of 2), then
      offers a cadence reset after hitting minimum CADENCE_RESET_THRESHOLD times
    - decay=False: fixed interval, check in every max_turns turns
    """

    def __init__(self, max_turns: int = DEFAULT_MAX_TURNS, decay: bool = True):
        self.max_turns = max(0, max_turns)
        self.decay = decay
        self.current_interval = self.max_turns
        self.turns_since_last_check = 0
        self.times_at_minimum = 0

    @property
    def disabled(self) -> bool:
        return self.max_turns == 0

    def check_turn(self) -> str | None:
        """Call once per conversation turn. Returns the action to take.

        Returns:
            None — no action, continue conversation
            "check_in" — ask the user "are we done?"
            "cadence_reset" — ask "how many turns before I check in again?"
        """
        if self.disabled:
            return None

        self.turns_since_last_check += 1

        if self.turns_since_last_check < self.current_interval:
            return None

        self.turns_since_last_check = 0

        if self.decay and self.times_at_minimum >= CADENCE_RESET_THRESHOLD:
            self.times_at_minimum = 0
            return "cadence_reset"

        at_minimum = self.current_interval <= MIN_INTERVAL

        if self.decay:
            self.current_interval = max(MIN_INTERVAL, self.current_interval // 2)

        if at_minimum:
            self.times_at_minimum += 1

        return "check_in"

    def reset_cadence(self, new_interval: int) -> None:
        """Reset the check-in cadence after user provides a new interval."""
        self.current_interval = max(MIN_INTERVAL, new_interval)
        self.turns_since_last_check = 0
        self.times_at_minimum = 0

    def describe_schedule(self) -> str:
        """Produce a human-readable description of the check-in schedule."""
        if self.disabled:
            return "No periodic check-ins. Only exit when the user says so or the goal is met and confirmed."

        lines = []
        if self.decay:
            interval = self.max_turns
            turn = interval
            previews = []
            for _ in range(6):
                previews.append(str(turn))
                interval = max(MIN_INTERVAL, interval // 2)
                turn += interval
            lines.append(
                f"First check-in after {self.max_turns} turns, "
                f"then halving: turns {', '.join(previews)}..."
            )
            lines.append(
                f"After hitting the minimum interval ({MIN_INTERVAL}) "
                f"{CADENCE_RESET_THRESHOLD} times, ask the user how many "
                f"turns before the next check-in and reset from their answer."
            )
        else:
            lines.append(f"Check in every {self.max_turns} turns (fixed interval).")

        return " ".join(lines)
