"""Message module — display info to the user, no response needed."""

from order66.modules.base import RESULT_FORMAT, BaseModule


class MessageModule(BaseModule):
    name = "message"
    default_target = "user"
    required_params = ("text",)

    def agent_instructions(self, step, params, resolver, resolved_vars):
        text = resolver.resolve(params.get("text", ""))
        return f"Display this message to the user (no response needed):\n\n{text}\n\n{RESULT_FORMAT}"
