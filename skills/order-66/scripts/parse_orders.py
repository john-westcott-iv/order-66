#!/usr/bin/env python3
"""Order 66 — Data-driven pipeline engine for Claude Code skills.

Reads an Ansible-inspired YAML pipeline definition and issues step-by-step
JSON instructions to a Claude Code orchestrator. All control flow (retries,
conditionals, block/rescue/always, goto, loops) is deterministic Python —
the orchestrator just executes what it's told.

Usage:
    python3 parse_orders.py <pipeline.yml> --init --chain-code AAP-12345
    python3 parse_orders.py <pipeline.yml> --chain-code AAP-12345 --result '{"status":"success"}'
    python3 parse_orders.py <pipeline.yml> --chain-code AAP-12345 --result-file /tmp/r.json
    python3 parse_orders.py <pipeline.yml> --chain-code AAP-12345 --status
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

try:
    import yaml
except ImportError:
    print("Error: pyyaml is not installed. Run: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

try:
    from jinja2 import Environment, StrictUndefined, UndefinedError
except ImportError:
    print("Error: jinja2 is not installed. Run: pip install jinja2", file=sys.stderr)
    sys.exit(1)

STATE_DIR = Path.home() / ".config" / "order-66"


def canonicalize_chain_code(raw: str) -> str:
    """Extract a clean identifier from a URL or key string."""
    match = re.search(r"([A-Z]+-\d+)", raw.upper())
    if match:
        return match.group(1)
    return re.sub(r"[^a-zA-Z0-9_-]", "_", raw)


# ---------------------------------------------------------------------------
# Modules — each module type handles its own instruction building and
# internal execution. Add new modules by subclassing BaseModule and
# registering in MODULE_REGISTRY.
# ---------------------------------------------------------------------------


class BaseModule:
    """Base class for pipeline modules."""

    name: str = "base"
    default_target: str = "orchestrator"

    def build_instruction(self, step: dict, params: dict, resolver, resolved_vars: dict) -> dict:
        """Build the JSON instruction to emit to the orchestrator."""
        raise NotImplementedError

    def execute_internal(self, step: dict, params: dict, resolver) -> dict | None:
        """Execute internally when target is 'orders'. Return result dict, or None if not supported."""
        return None

    def _build_response_appendix(self, response_schema: dict) -> str:
        lines = ["\n\nRespond with JSON containing the following fields:"]
        for field_name, description in response_schema.items():
            lines.append(f"- {field_name}: {description}")
        return "\n".join(lines)


class SkillModule(BaseModule):
    name = "skill"
    default_target = "orchestrator"

    def build_instruction(self, step, params, resolver, resolved_vars):
        instruction = {"skill": resolver.resolve(params.get("name", ""))}
        if resolved_vars:
            instruction["vars"] = resolved_vars
        return instruction

    def execute_internal(self, step, params, resolver):
        return None


class BashModule(BaseModule):
    name = "bash"
    default_target = "orders"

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


class EvaluateModule(BaseModule):
    name = "evaluate"
    default_target = "orchestrator"

    def build_instruction(self, step, params, resolver, resolved_vars):
        prompt = resolver.resolve(params.get("prompt", ""))
        response_schema = params.get("response")
        if response_schema:
            prompt += self._build_response_appendix(response_schema)
        return {"prompt": prompt}

    def execute_internal(self, step, params, resolver):
        return None


class PromptUserModule(BaseModule):
    name = "prompt_user"
    default_target = "user"

    def build_instruction(self, step, params, resolver, resolved_vars):
        message = resolver.resolve(params.get("message", ""))
        response_schema = params.get("response")
        if response_schema:
            message += self._build_response_appendix(response_schema)
        return {"message": message}

    def execute_internal(self, step, params, resolver):
        return None


class MessageModule(BaseModule):
    name = "message"
    default_target = "user"

    def build_instruction(self, step, params, resolver, resolved_vars):
        return {"text": resolver.resolve(params.get("text", ""))}

    def execute_internal(self, step, params, resolver):
        return None


class AllowRestartModule(BaseModule):
    name = "allow_restart"
    default_target = "orders"

    def build_instruction(self, step, params, resolver, resolved_vars):
        return {"message": resolver.resolve(params.get("message", ""))}

    def execute_internal(self, step, params, resolver):
        return {"status": "restart", "message": resolver.resolve(params.get("message", ""))}


MODULE_REGISTRY: dict[str, BaseModule] = {}


def _register_modules():
    for cls in [SkillModule, BashModule, EvaluateModule, PromptUserModule, MessageModule, AllowRestartModule]:
        instance = cls()
        MODULE_REGISTRY[instance.name] = instance


_register_modules()

MODULE_KEYS = set(MODULE_REGISTRY.keys())


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


@dataclass
class Position:
    """Tracks location in the step tree."""

    step_index: int = 0
    section: str = "steps"
    loop_index: int | None = None
    loop_items: list | None = None


@dataclass
class PipelineState:
    """Serializable state persisted to disk."""

    chain_code: str
    pipeline_hash: str
    position: dict = field(default_factory=lambda: asdict(Position()))
    variables: dict = field(default_factory=dict)
    block_stack: list = field(default_factory=list)
    retry_counters: dict = field(default_factory=dict)
    history: list = field(default_factory=list)
    status: str = "running"
    created_at: str = ""
    updated_at: str = ""

    def get_position(self) -> Position:
        return Position(**self.position)

    def set_position(self, pos: Position) -> None:
        self.position = asdict(pos)


# ---------------------------------------------------------------------------
# Jinja2
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class PipelineEngine:
    """Loads a pipeline definition, manages state, and emits instructions."""

    def __init__(self, pipeline_path: str, chain_code: str):
        self.pipeline_path = pipeline_path
        self.chain_code = canonicalize_chain_code(chain_code)
        self.pipeline = self._load_pipeline(pipeline_path)
        self.state_file = STATE_DIR / f"{self.chain_code}.state.json"

    def _load_pipeline(self, path: str) -> dict:
        pipeline_path = Path(path)
        if not pipeline_path.exists():
            raise FileNotFoundError(f"Pipeline file not found: {path}")
        with open(pipeline_path) as f:
            data = yaml.safe_load(f)
        if not isinstance(data, dict) or "steps" not in data:
            raise ValueError("Pipeline YAML must contain a 'steps' key")
        return data

    def _pipeline_hash(self) -> str:
        with open(self.pipeline_path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:16]

    def _load_state(self) -> PipelineState:
        if not self.state_file.exists():
            raise FileNotFoundError(
                f"No state file for chain-code '{self.chain_code}'. "
                f"Use --init to start a new pipeline run."
            )
        with open(self.state_file) as f:
            data = json.load(f)
        return PipelineState(**data)

    def _save_state(self, state: PipelineState) -> None:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        state.updated_at = datetime.now(UTC).isoformat()
        with open(self.state_file, "w") as f:
            json.dump(asdict(state), f, indent=2, default=str)

    def _get_steps(self) -> list:
        return self.pipeline.get("steps", [])

    def _get_pipeline_vars(self) -> dict:
        return self.pipeline.get("vars", {})

    def _detect_module(self, step: dict) -> str | None:
        for key in MODULE_KEYS:
            if key in step:
                return key
        return None

    def _build_instruction(self, step: dict, module_name: str, resolver: JinjaResolver) -> dict:
        module = MODULE_REGISTRY[module_name]
        params = step[module_name]
        if not isinstance(params, dict):
            params = {}
        target = step.get("target", module.default_target)
        resolved_vars = resolver.resolve(step.get("vars", {}))

        instruction = {
            "action": module_name,
            "target": target,
            "step_name": step.get("name", "unnamed"),
        }
        instruction.update(module.build_instruction(step, params, resolver, resolved_vars))
        return instruction

    def _execute_module_internal(self, step: dict, module_name: str, resolver: JinjaResolver) -> dict | None:
        module = MODULE_REGISTRY[module_name]
        params = step[module_name]
        if not isinstance(params, dict):
            params = {}
        return module.execute_internal(step, params, resolver)

    def initialize(self) -> dict:
        """Create a new pipeline run and return the first instruction."""
        if self.state_file.exists():
            existing = self._load_state()
            if existing.status == "running":
                return {
                    "action": "error",
                    "message": (
                        f"Pipeline run already in progress for chain-code '{self.chain_code}'. "
                        f"Use --status to check, or delete {self.state_file} to reset."
                    ),
                    "step_name": None,
                }

        now = datetime.now(UTC).isoformat()
        pipeline_vars = self._get_pipeline_vars()
        state = PipelineState(
            chain_code=self.chain_code,
            pipeline_hash=self._pipeline_hash(),
            variables={"chain_code": self.chain_code, **pipeline_vars},
            status="running",
            created_at=now,
            updated_at=now,
        )
        self._save_state(state)
        return self._next_instruction(state)

    def _get_current_step(self, state: PipelineState) -> dict | None:
        """Get the step that was last emitted, accounting for block_stack."""
        if state.block_stack:
            frame = state.block_stack[-1]
            top_step = self._get_steps()[frame["step_index"]]
            section_steps = top_step.get(frame["section"], [])
            if frame["task_index"] < len(section_steps):
                return section_steps[frame["task_index"]]
            return None
        pos = state.get_position()
        steps = self._get_steps()
        if pos.step_index < len(steps):
            return steps[pos.step_index]
        return None

    def _advance_block(self, state: PipelineState, failed: bool = False) -> None:
        """Advance within a block, handling section transitions on failure."""
        if not state.block_stack:
            return
        frame = state.block_stack[-1]
        top_step = self._get_steps()[frame["step_index"]]

        if failed and frame["section"] == "block":
            rescue_steps = top_step.get("rescue", [])
            if rescue_steps:
                frame["section"] = "rescue"
                frame["task_index"] = 0
                return
            always_steps = top_step.get("always", [])
            if always_steps:
                frame["section"] = "always"
                frame["task_index"] = 0
                return
            state.block_stack.pop()
            pos = state.get_position()
            pos.step_index = frame["step_index"] + 1
            state.set_position(pos)
            return

        section_steps = top_step.get(frame["section"], [])
        frame["task_index"] += 1

        if frame["task_index"] >= len(section_steps):
            if frame["section"] in ("block", "rescue"):
                always_steps = top_step.get("always", [])
                if always_steps:
                    frame["section"] = "always"
                    frame["task_index"] = 0
                    return
            state.block_stack.pop()
            pos = state.get_position()
            pos.step_index = frame["step_index"] + 1
            state.set_position(pos)

    def advance(self, result: dict | None = None) -> dict:
        """Process the previous result and return the next instruction."""
        state = self._load_state()

        if state.status != "running":
            if state.status == "paused" and result is None:
                state.status = "running"
            elif state.status == "awaiting_restart" and result is None:
                state.status = "running"
            elif state.status in ("complete", "error"):
                return {
                    "action": "error",
                    "message": f"Pipeline already {state.status}. Use --init to start a new run.",
                    "step_name": None,
                }
            else:
                state.status = "running"

        if result is not None:
            current_step = self._get_current_step(state)
            if current_step:
                step_name = current_step.get("name", "unnamed")
                state.history.append({
                    "step": step_name,
                    "result": result,
                    "timestamp": datetime.now(UTC).isoformat(),
                })

                register_var = current_step.get("register")
                if register_var:
                    state.variables[register_var] = result.get("result", result)

                module_name = self._detect_module(current_step)
                if module_name and self._check_retry(state, current_step, module_name, result):
                    self._save_state(state)
                    return self._next_instruction(state)

                failed = result.get("status") == "failure"
                if state.block_stack:
                    self._advance_block(state, failed=failed)
                else:
                    pos = state.get_position()
                    pos.step_index += 1
                    state.set_position(pos)
            else:
                if state.block_stack:
                    self._advance_block(state)
                else:
                    pos = state.get_position()
                    pos.step_index += 1
                    state.set_position(pos)

        self._save_state(state)
        return self._next_instruction(state)

    def _check_retry(self, state: PipelineState, step: dict, module_name: str, result: dict) -> bool:
        """Check if a step should be retried. Returns True if retrying."""
        retries = step.get("retries")
        until_expr = step.get("until")
        if retries is None and until_expr is None:
            return False

        resolver = JinjaResolver(state.variables)
        if until_expr:
            if resolver.evaluate_condition(until_expr):
                step_name = step.get("name", "unnamed")
                if step_name in state.retry_counters:
                    del state.retry_counters[step_name]
                return False

        step_name = step.get("name", "unnamed")
        if step_name not in state.retry_counters:
            max_retries = resolver.resolve(retries) if isinstance(retries, str) else retries
            state.retry_counters[step_name] = int(max_retries) if max_retries else 3

        state.retry_counters[step_name] -= 1
        if state.retry_counters[step_name] <= 0:
            exhausted_action = step.get("on_retries_exhausted", "error")
            if exhausted_action == "pause_for_user":
                state.status = "paused"
                del state.retry_counters[step_name]
            else:
                state.status = "error"
            return False

        return True

    def _handle_internal_step(self, step: dict, module_name: str, resolver: JinjaResolver,
                              state: PipelineState) -> dict | None:
        """Try to execute a step internally. Returns the internal result, or None if it must be emitted."""
        target = step.get("target", MODULE_REGISTRY[module_name].default_target)
        if target != "orders":
            return None

        internal_result = self._execute_module_internal(step, module_name, resolver)
        if internal_result is None:
            return None

        if module_name == "allow_restart":
            return internal_result

        register_var = step.get("register")
        if register_var:
            state.variables[register_var] = internal_result.get("result", internal_result)
        state.history.append({
            "step": step.get("name", "internal"),
            "result": internal_result,
            "timestamp": datetime.now(UTC).isoformat(),
            "internal": True,
        })
        return internal_result

    def _next_block_instruction(self, state: PipelineState) -> dict:
        """Get the next instruction from within a block section."""
        if not state.block_stack:
            return self._next_instruction(state)

        frame = state.block_stack[-1]
        top_step = self._get_steps()[frame["step_index"]]
        section_steps = top_step.get(frame["section"], [])

        while frame["task_index"] < len(section_steps):
            step = section_steps[frame["task_index"]]
            resolver = JinjaResolver(state.variables)
            module_name = self._detect_module(step)

            if module_name is None:
                frame["task_index"] += 1
                continue

            when_expr = step.get("when")
            if when_expr and not resolver.evaluate_condition(when_expr):
                frame["task_index"] += 1
                continue

            internal_result = self._handle_internal_step(step, module_name, resolver, state)
            if internal_result is not None:
                if internal_result.get("status") == "failure":
                    self._advance_block(state, failed=True)
                    self._save_state(state)
                    if state.block_stack:
                        return self._next_block_instruction(state)
                    return self._next_instruction(state)
                frame["task_index"] += 1
                continue

            instruction = self._build_instruction(step, module_name, resolver)
            self._save_state(state)
            return instruction

        self._advance_block(state)
        self._save_state(state)
        if state.block_stack:
            return self._next_block_instruction(state)
        return self._next_instruction(state)

    def _next_instruction(self, state: PipelineState) -> dict:
        """Determine and return the next instruction to emit."""
        if state.block_stack:
            return self._next_block_instruction(state)

        steps = self._get_steps()
        pos = state.get_position()

        while pos.step_index < len(steps):
            step = steps[pos.step_index]
            resolver = JinjaResolver(state.variables)

            if "goto" in step:
                when_expr = step.get("when")
                if when_expr and not resolver.evaluate_condition(when_expr):
                    pos.step_index += 1
                    state.set_position(pos)
                    continue

                target_name = resolver.resolve(step["goto"])
                target_index = self._find_step_by_name(steps, target_name)
                if target_index is None:
                    state.status = "error"
                    self._save_state(state)
                    return {
                        "action": "error",
                        "message": f"goto target not found: '{target_name}'",
                        "step_name": step.get("name"),
                    }
                pos.step_index = target_index
                state.set_position(pos)
                continue

            if "parallel" in step:
                branches = step["parallel"]
                resolved_branches = []
                for branch in branches:
                    branch_module = self._detect_module(branch)
                    if branch_module:
                        branch_instruction = self._build_instruction(branch, branch_module, resolver)
                        resolved_branches.append(branch_instruction)

                state.set_position(pos)
                self._save_state(state)
                return {
                    "action": "parallel",
                    "branches": resolved_branches,
                    "step_name": step.get("name", "parallel"),
                }

            if "block" in step:
                state.block_stack.append({
                    "step_index": pos.step_index,
                    "section": "block",
                    "task_index": 0,
                })
                self._save_state(state)
                return self._next_block_instruction(state)

            module_name = self._detect_module(step)
            if module_name is None:
                pos.step_index += 1
                state.set_position(pos)
                continue

            when_expr = step.get("when")
            if when_expr and not resolver.evaluate_condition(when_expr):
                pos.step_index += 1
                state.set_position(pos)
                continue

            loop_expr = step.get("loop")
            if loop_expr and pos.loop_index is None:
                loop_items = resolver.resolve(loop_expr)
                if not isinstance(loop_items, list):
                    loop_items = [loop_items]
                pos.loop_items = loop_items
                pos.loop_index = 0
                state.set_position(pos)

            if pos.loop_index is not None:
                if pos.loop_index >= len(pos.loop_items):
                    pos.loop_index = None
                    pos.loop_items = None
                    pos.step_index += 1
                    state.set_position(pos)
                    continue
                state.variables["item"] = pos.loop_items[pos.loop_index]
                state.variables["loop"] = {
                    "index": pos.loop_index + 1,
                    "index0": pos.loop_index,
                    "first": pos.loop_index == 0,
                    "last": pos.loop_index + 1 == len(pos.loop_items),
                    "length": len(pos.loop_items),
                }
                resolver = JinjaResolver(state.variables)

            internal_result = self._handle_internal_step(step, module_name, resolver, state)
            if internal_result is not None:
                if module_name == "allow_restart":
                    state.status = "awaiting_restart"
                    pos.step_index += 1
                    state.set_position(pos)
                    self._save_state(state)
                    return {
                        "action": "allow_restart",
                        "message": internal_result.get("message", ""),
                        "step_name": step.get("name", "allow_restart"),
                    }

                if pos.loop_index is not None:
                    pos.loop_index += 1
                    state.set_position(pos)
                    continue

                pos.step_index += 1
                state.set_position(pos)
                continue

            instruction = self._build_instruction(step, module_name, resolver)
            state.set_position(pos)
            self._save_state(state)
            return instruction

        state.status = "complete"
        self._save_state(state)
        return {
            "action": "complete",
            "status": "success",
            "summary": {
                "chain_code": state.chain_code,
                "steps_executed": len(state.history),
            },
        }

    def _find_step_by_name(self, steps: list, name: str) -> int | None:
        for i, step in enumerate(steps):
            if step.get("name") == name:
                return i
        return None

    def get_status(self) -> dict:
        """Return current pipeline state without advancing."""
        state = self._load_state()
        pos = state.get_position()
        steps = self._get_steps()
        current_step_name = None
        if pos.step_index < len(steps):
            current_step_name = steps[pos.step_index].get("name", f"step_{pos.step_index}")

        return {
            "chain_code": state.chain_code,
            "status": state.status,
            "current_step": current_step_name,
            "step_index": pos.step_index,
            "total_steps": len(steps),
            "steps_executed": len(state.history),
            "variables_count": len(state.variables),
            "created_at": state.created_at,
            "updated_at": state.updated_at,
        }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Order 66 — Data-driven pipeline engine for Claude Code skills",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("pipeline", help="Path to the pipeline YAML file")
    parser.add_argument("--init", action="store_true", help="Initialize a new pipeline run")
    parser.add_argument("--chain-code", required=True, help="Unique identifier for this pipeline run")
    parser.add_argument("--result", help="JSON result from the previous instruction")
    parser.add_argument("--result-file", help="Path to a file containing the JSON result")
    parser.add_argument("--status", action="store_true", help="Show current status without advancing")
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    try:
        engine = PipelineEngine(args.pipeline, args.chain_code)
    except (FileNotFoundError, ValueError) as e:
        output = {"action": "error", "message": str(e), "step_name": None}
        print(json.dumps(output, indent=2))
        sys.exit(1)

    if args.status:
        try:
            status = engine.get_status()
            print(json.dumps(status, indent=2))
        except FileNotFoundError as e:
            print(json.dumps({"action": "error", "message": str(e)}, indent=2))
            sys.exit(1)
        return

    if args.init:
        output = engine.initialize()
        print(json.dumps(output, indent=2))
        if output.get("action") == "error":
            sys.exit(1)
        return

    result = None
    if args.result:
        try:
            result = json.loads(args.result)
        except json.JSONDecodeError as e:
            print(json.dumps({
                "action": "error",
                "message": f"Invalid JSON in --result: {e}",
                "step_name": None,
            }, indent=2))
            sys.exit(1)
    elif args.result_file:
        result_path = Path(args.result_file)
        if not result_path.exists():
            print(json.dumps({
                "action": "error",
                "message": f"Result file not found: {args.result_file}",
                "step_name": None,
            }, indent=2))
            sys.exit(1)
        with open(result_path) as f:
            result = json.load(f)

    try:
        output = engine.advance(result)
        print(json.dumps(output, indent=2))
        if output.get("action") in ("error",):
            sys.exit(1)
    except FileNotFoundError as e:
        print(json.dumps({"action": "error", "message": str(e), "step_name": None}, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()
