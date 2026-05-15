"""Message module — display info to the user, no response needed."""

from order66.modules.base import RESULT_FORMAT, BaseModule


class MessageModule(BaseModule):
    name = "message"
    default_target = "user"
    required_params = ("text",)

    def agent_instructions(self, step, params, resolver, resolved_vars):
        text = resolver.resolve(params.get("text", ""))
        return (
            "Display this exact message to the user verbatim (no response needed, "
            f"do not paraphrase):\n\n{text}\n\n{RESULT_FORMAT}"
        )
