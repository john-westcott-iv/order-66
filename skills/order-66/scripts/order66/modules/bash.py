"""Bash module — run shell commands."""

import json
import subprocess

from order66.modules.base import BaseModule


class BashModule(BaseModule):
    name = "bash"
    default_target = "orders"

    required_params = ("command",)

    def validate(self, params: dict) -> list[str]:
        """Return list of validation errors, empty if valid."""
        errors = []
        if "command" not in params:
            errors.append("bash module requires 'command' parameter")
        return errors

    def build_instruction(self, step, params, resolver, resolved_vars):
        return {"command": resolver.resolve(params.get("command", ""))}

    def execute_internal(self, step, params, resolver):
        command = resolver.resolve(params.get("command", ""))
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=3600,
            )
            stdout = result.stdout.strip()
            try:
                parsed = json.loads(stdout)
            except (json.JSONDecodeError, ValueError):
                parsed = stdout

            if result.returncode == 0:
                return {"status": "success", "result": parsed}
            return {
                "status": "failure",
                "error": result.stderr.strip() or f"Exit code {result.returncode}",
                "result": parsed,
                "returncode": result.returncode,
            }
        except subprocess.TimeoutExpired:
            return {"status": "failure", "error": "Command timed out after 3600s"}
        except Exception as e:
            return {"status": "failure", "error": str(e)}
