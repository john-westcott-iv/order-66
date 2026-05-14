"""Allow restart module — save state and exit, resume on next run."""

from order66.modules.base import BaseModule


class AllowRestartModule(BaseModule):
    name = "allow_restart"
    default_target = "orders"
    required_params = ("message",)

    def build_instruction(self, step, params, resolver, resolved_vars):
        return {"message": resolver.resolve(params.get("message", ""))}

    def execute_internal(self, step, params, resolver):
        return {"status": "restart", "message": resolver.resolve(params.get("message", ""))}
