"""Base module class for Order 66 pipeline modules."""


class BaseModule:
    """Base class for pipeline modules.

    Subclass this to create new module types. Implement build_instruction()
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

    def build_instruction(self, step: dict, params: dict, resolver, resolved_vars: dict) -> dict:
        """Build the JSON instruction fields specific to this module."""
        raise NotImplementedError

    def execute_internal(self, step: dict, params: dict, resolver) -> dict | None:
        """Execute internally when target is 'orders'. Return result dict, or None if not supported."""
        return None

    def _build_response_appendix(self, response_schema: dict) -> str:
        """Build a response schema appendix to append to prompts."""
        lines = ["\n\nRespond with JSON containing the following fields:"]
        for field_name, description in response_schema.items():
            lines.append(f"- {field_name}: {description}")
        return "\n".join(lines)
