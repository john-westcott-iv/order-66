"""Base module class for Order 66 pipeline modules."""

import json

RESULT_FORMAT = (
    "Return the result as JSON: "
    '{"status": "success", "result": <output>} or '
    '{"status": "failure", "error": "<what went wrong>"}.'
)


class BaseModule:
    """Base class for pipeline modules.

    Subclass this to create new module types. Implement agent_instructions()
    and optionally execute_internal() for target:orders support.
    """

    name: str = "base"
    default_target: str = "orchestrator"
    required_params: tuple[str, ...] = ()

    def validate(self, params: dict) -> list[str]:
        """Return list of validation errors, empty if valid."""
        errors = []
        for param in self.required_params:
            if param not in params:
                errors.append(f"{self.name} module requires '{param}' parameter")
        return errors

    def agent_instructions(self, step: dict, params: dict, resolver, resolved_vars: dict) -> str:
        """Generate plain English instructions for the orchestrator agent."""
        raise NotImplementedError

    def execute_internal(self, step: dict, params: dict, resolver, cwd: str | None = None) -> dict | None:
        """Execute internally when target is 'orders'. Return result dict, or None if not supported."""
        return None

    def _build_response_appendix(self, response_schema: dict) -> str:
        """Build a response schema appendix to append to prompts."""
        lines = ["\n\nRespond with JSON containing the following fields:"]
        for field_name, description in response_schema.items():
            lines.append(f"- {field_name}: {description}")
        return "\n".join(lines)

    def _format_vars(self, resolved_vars: dict) -> str:
        """Format resolved vars for inclusion in instructions."""
        if not resolved_vars:
            return ""
        return f" Pass these variables: {json.dumps(resolved_vars, indent=None)}"
