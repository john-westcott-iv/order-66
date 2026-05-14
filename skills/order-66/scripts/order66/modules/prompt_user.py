"""Prompt user module — ask the user for input and wait for response."""

from order66.modules.base import BaseModule


class PromptUserModule(BaseModule):
    name = "prompt_user"
    default_target = "user"
    required_params = ("message",)

    def build_instruction(self, step, params, resolver, resolved_vars):
        message = resolver.resolve(params.get("message", ""))
        response_schema = params.get("response")
        if response_schema:
            message += self._build_response_appendix(response_schema)
        return {"message": message}
