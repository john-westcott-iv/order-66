"""Jinja2 template resolution for Order 66 pipelines."""

import json

from jinja2 import Environment, StrictUndefined, UndefinedError


class JinjaResolver:
    """Resolves Jinja2 templates against a variable context."""

    def __init__(self, variables: dict):
        self.env = Environment(undefined=StrictUndefined)
        self.variables = variables

    def resolve(self, value):
        """Recursively resolve Jinja2 templates in a value."""
        if isinstance(value, str):
            if "{{" not in value:
                return value
            try:
                template = self.env.from_string(value)
                rendered = template.render(**self.variables)
                try:
                    return json.loads(rendered)
                except (json.JSONDecodeError, ValueError):
                    return rendered
            except UndefinedError:
                return value
        if isinstance(value, dict):
            return {k: self.resolve(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.resolve(item) for item in value]
        return value

    def evaluate_condition(self, expression: str) -> bool:
        """Evaluate a Jinja2 expression as a boolean condition."""
        if "{{" in expression:
            expression = expression.strip()
            if expression.startswith("{{") and expression.endswith("}}"):
                expression = expression[2:-2].strip()
        try:
            template = self.env.from_string("{{ " + expression + " }}")
            result = template.render(**self.variables)
            if result.lower() in ("true", "1", "yes"):
                return True
            if result.lower() in ("false", "0", "no", "none", ""):
                return False
            return bool(result)
        except UndefinedError:
            return False
