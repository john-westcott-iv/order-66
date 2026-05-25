"""Allow restart module — save state and exit, resume on next run."""

from order66.modules.base import BaseModule


class AllowRestartModule(BaseModule):
    name = "allow_restart"
    default_target = "orders"
    required_params = ("message",)

    def agent_instructions(self, step, params, resolver, resolved_vars):
        message = resolver.resolve(params.get("message", ""))
        return f"Display this message to the user and then exit:\n\n{message}"

    def execute_internal(self, step, params, resolver, cwd=None):
        return {"status": "restart", "message": resolver.resolve(params.get("message", ""))}
