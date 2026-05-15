"""Prompt user module — ask the user for input and wait for response."""

from order66.modules.base import RESULT_FORMAT, BaseModule


class PromptUserModule(BaseModule):
    name = "prompt_user"
    default_target = "user"
    required_params = ("message",)

    def agent_instructions(self, step, params, resolver, resolved_vars):
        message = resolver.resolve(params.get("message", ""))
        response_schema = params.get("response")

        instr = f"Ask the user the following and wait for their response:\n\n{message}"
        if response_schema:
            instr += self._build_response_appendix(response_schema)
        instr += f"\n\n{RESULT_FORMAT}"
        return instr
