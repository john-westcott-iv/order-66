"""Negotiations module — multi-turn conversation with the user."""

from order66.modules.base import RESULT_FORMAT, BaseModule
from order66.negotiation_tracker import DEFAULT_MAX_TURNS, NegotiationTracker


class NegotiationsModule(BaseModule):
    name = "negotiations"
    default_target = "user"
    required_params = ("system", "goal")

    def validate(self, params: dict) -> list[str]:
        errors = super().validate(params)

        max_turns = params.get("max_turns")
        if max_turns is not None:
            if isinstance(max_turns, bool):
                if max_turns is not False:
                    errors.append("negotiations 'max_turns' must be an integer or false to disable")
            elif not isinstance(max_turns, int):
                errors.append("negotiations 'max_turns' must be an integer or false to disable")
            elif max_turns < 0:
                errors.append("negotiations 'max_turns' cannot be negative")

        decay = params.get("decay")
        if decay is not None and not isinstance(decay, bool):
            errors.append("negotiations 'decay' must be a boolean")

        response = params.get("response")
        if response is not None and not isinstance(response, dict):
            errors.append("negotiations 'response' must be a mapping of field names to descriptions")

        return errors

    def agent_instructions(self, step, params, resolver, resolved_vars):
        system = resolver.resolve(params.get("system", ""))
        goal = resolver.resolve(params.get("goal", ""))
        response_schema = params.get("response")

        raw_max_turns = params.get("max_turns", DEFAULT_MAX_TURNS)
        if raw_max_turns is False:
            max_turns = 0
        else:
            max_turns = int(raw_max_turns) if raw_max_turns is not None else DEFAULT_MAX_TURNS
        decay = params.get("decay", True)

        tracker = NegotiationTracker(max_turns=max_turns, decay=decay)
        schedule = tracker.describe_schedule()

        instr = (
            "NEGOTIATIONS — this is a multi-turn conversation step. "
            "You will have an ongoing dialogue with the user until the "
            "conversation reaches its natural conclusion.\n\n"
            f"SYSTEM CONTEXT: {system}\n\n"
            f"GOAL: {goal}\n\n"
            "EXIT CONDITIONS (user always decides):\n"
            "1. The user says they want to move on (unprompted, at any time)\n"
            "2. You infer the goal has been met — ask the user "
            "\"I think we have covered everything — are we good to move on?\" "
            "and wait for their confirmation. Do NOT exit until they confirm.\n"
            "3. A periodic check-in fires (see schedule below) — ask the user "
            "\"Are we done here, or should we keep going?\" "
            "and wait for their confirmation. If they say keep going, continue.\n\n"
            "You may ONLY end this conversation when the user confirms. "
            "You cannot decide to end it on your own.\n\n"
            f"CHECK-IN SCHEDULE: {schedule}\n"
            "Track the turn count yourself. A turn is one user message followed "
            "by one assistant response."
        )

        if response_schema:
            instr += (
                "\n\nWhen the conversation concludes, extract these fields "
                "from what was discussed:"
            )
            instr += self._build_response_appendix(response_schema)

        instr += (
            "\n\nWhen the user confirms the conversation is done, "
            "return the final result. " + RESULT_FORMAT
        )

        return instr
