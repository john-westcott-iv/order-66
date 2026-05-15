"""Prompt user module — ask the user for input and wait for response."""

from order66.modules.base import RESULT_FORMAT, BaseModule


class PromptUserModule(BaseModule):
    name = "prompt_user"
    default_target = "user"
    required_params = ("message",)

    def agent_instructions(self, step, params, resolver, resolved_vars):
        message = resolver.resolve(params.get("message", ""))
        response_schema = params.get("response")

        instr = (
            "STOP — this is a user prompt. You MUST present the following to the user "
            "and wait for their actual response. Do NOT answer on the user's behalf. "
            "Do NOT guess what the user would say. Do NOT proceed until you have the "
            "user's real answer.\n\n"
            f"{message}"
        )
        if response_schema:
            instr += self._build_response_appendix(response_schema)
        instr += (
            "\n\nThe result MUST contain the user's actual answer, not your interpretation. "
            + RESULT_FORMAT
        )
        return instr
