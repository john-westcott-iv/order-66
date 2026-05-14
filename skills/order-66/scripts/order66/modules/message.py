"""Message module — display info to the user, no response needed."""

from order66.modules.base import BaseModule


class MessageModule(BaseModule):
    name = "message"
    default_target = "user"
    required_params = ("text",)

    def build_instruction(self, step, params, resolver, resolved_vars):
        return {"text": resolver.resolve(params.get("text", ""))}
