"""Bash module — run shell commands."""

import json
import subprocess

from order66.modules.base import RESULT_FORMAT, BaseModule


class BashModule(BaseModule):
    name = "bash"
    default_target = "orders"
    required_params = ("command",)

    def agent_instructions(self, step, params, resolver, resolved_vars):
        command = resolver.resolve(params.get("command", ""))
        target = step.get("target", self.default_target)

        if target == "orchestrator":
            return f"Run this command: {command}\n{RESULT_FORMAT}"
        return f"Run this command internally: {command}\n{RESULT_FORMAT}"

    def validate(self, params: dict) -> list[str]:
        errors = []
        if "command" not in params:
            errors.append("bash module requires 'command' parameter")
        return errors

    def execute_internal(self, step, params, resolver, cwd=None):
        command = resolver.resolve(params.get("command", ""))
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=3600,
                cwd=cwd,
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
