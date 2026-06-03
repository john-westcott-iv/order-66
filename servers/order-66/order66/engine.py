"""Pipeline engine — loads YAML, manages state, emits instructions."""

import hashlib
import json
import secrets
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import yaml

from order66.extensions import discover_extension, load_extension, merge_extension
from order66.modules import MODULE_KEYS, MODULE_REGISTRY
from order66.resolver import JinjaResolver
from order66.state import PipelineState
from order66.utils import STATE_DIR, compute_state_hash

MAX_ITERATIONS = 200


class PipelineEngine:
    """Loads a pipeline definition, manages state, and emits instructions."""

    def __init__(
        self,
        pipeline_path: str,
        run_vars: dict | None = None,
        extension_path: str | None = None,
        cwd: str | None = None,
        unique_id: bool = False,
    ):
        self.pipeline_path = pipeline_path
        self.run_vars = run_vars or {}
        self.pipeline = self._load_pipeline(pipeline_path)
        self.extension_warnings = []
        self._extension_path_str = extension_path or ""
        self.cwd = cwd

        ext_path = extension_path or discover_extension(pipeline_path)
        if ext_path:
            ext_data = load_extension(ext_path)
            self.pipeline, self.extension_warnings = merge_extension(
                self.pipeline, ext_data, ext_path,
            )
            state_hash = compute_state_hash(
                pipeline_path, self.run_vars, merged_pipeline=self.pipeline,
            )
        else:
            state_hash = compute_state_hash(pipeline_path, self.run_vars)

        if unique_id:
            state_hash = state_hash + "_" + secrets.token_hex(4)

        self.state_file = STATE_DIR / f"{state_hash}.state.json"
        self._pending_task_ops: list[dict] = []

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
                f"No state file found at {self.state_file}. "
                "Run without --status to start a new pipeline."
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

    # ------------------------------------------------------------------
    # Instruction building
    # ------------------------------------------------------------------

    def _build_instruction(self, step: dict, module_name: str, resolver: JinjaResolver) -> str:
        """Build a plain English instruction string for the orchestrator agent."""
        module = MODULE_REGISTRY[module_name]
        params = step[module_name]
        if not isinstance(params, dict):
            params = {}
        resolved_vars = resolver.resolve(step.get("vars", {}))
        step_name = step.get("name", "unnamed")
        agent_instr = module.agent_instructions(step, params, resolver, resolved_vars)
        return f"[Step: {step_name}] {agent_instr}"

    def _build_parallel_instruction(self, branches: list, resolver: JinjaResolver) -> str:
        """Build instruction for parallel execution."""
        lines = ["Execute the following instructions concurrently, then return all results as a JSON list:"]
        for i, branch in enumerate(branches, 1):
            branch_module = self._detect_module(branch)
            if branch_module:
                instr = self._build_instruction(branch, branch_module, resolver)
                lines.append(f"\n{i}) {instr}")
        lines.append(
            '\n\nReturn results as: {"status": "success", "results": [<result1>, <result2>, ...]}'
        )
        return "\n".join(lines)

    def _emit(self, instruction: str) -> dict:
        """Wrap an instruction string in the standard output format."""
        return {"type": "instruction", "instruction": instruction}

    def _emit_complete(self, state: PipelineState) -> dict:
        return self._emit_with_task_ops(
            f"Pipeline complete. {len(state.history)} steps executed.",
            state, output_type="complete",
        )

    def _emit_error(self, message: str) -> dict:
        return {"type": "error", "instruction": f"Pipeline error: {message}"}

    def _emit_decision(self, message: str) -> dict:
        """Emit a prompt that expects {"decision": "resume"} or {"decision": "restart"}."""
        return {"type": "decision", "instruction": message}

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def _initialize(self) -> PipelineState:
        """Create a fresh pipeline state."""
        now = datetime.now(UTC).isoformat()
        pipeline_vars = self._get_pipeline_vars()
        state = PipelineState(
            pipeline_hash=self._pipeline_hash(),
            variables={**pipeline_vars, **self.run_vars},
            status="running",
            created_at=now,
            updated_at=now,
            _pipeline_name=Path(self.pipeline_path).stem,
            _pipeline_path=str(Path(self.pipeline_path).resolve()),
            _run_vars=self.run_vars,
            _extension_path=self._extension_path_str,
            _cwd=self.cwd or "",
        )
        self._save_state(state)
        return state

    def _execute_module_internal(self, step: dict, module_name: str, resolver: JinjaResolver) -> dict | None:
        module = MODULE_REGISTRY[module_name]
        params = step[module_name]
        if not isinstance(params, dict):
            params = {}
        return module.execute_internal(step, params, resolver, cwd=self.cwd)

    def execute(self, result: dict | None = None) -> dict:
        """Smart entry point — auto-detects init vs resume vs fresh start."""
        if not self.state_file.exists():
            state = self._initialize()
            return self._emit_setup(state)

        existing = self._load_state()

        if result and result.get("decision") == "restart":
            self.state_file.unlink()
            state = self._initialize()
            return self._emit_setup(state)
        if result and result.get("decision") == "resume":
            existing.status = "running"
            existing.task_ids = {}
            existing.needs_task_setup = True
            self._save_state(existing)
            return self._emit_setup(existing)

        if result and "decision" not in result:
            if existing.needs_task_setup and "task_ids" in result:
                existing.task_ids = result["task_ids"]
                existing.needs_task_setup = False
                self._save_state(existing)
                self._pending_task_ops = []
                return self._next_instruction(existing)
            return self.advance(result)

        if existing.needs_task_setup and result is None:
            return self._emit_setup(existing)

        if existing.status == "complete":
            self.state_file.unlink()
            state = self._initialize()
            output = self._emit_setup(state)
            output["_notice"] = "Previous run with these inputs completed. Starting fresh."
            return output

        if existing.status == "error":
            pos = existing.get_position()
            steps = self._get_steps()
            failed_step = "unknown"
            if pos.step_index < len(steps):
                failed_step = steps[pos.step_index].get("name", f"step {pos.step_index}")
            return self._emit_decision(
                f"Previous run errored at step: '{failed_step}'. "
                "Resume from failed step or start over? Respond with "
                '{"decision": "resume"} or {"decision": "restart"}.'
            )

        if existing.status in ("running", "paused", "awaiting_restart"):
            if result is None:
                pos = existing.get_position()
                steps = self._get_steps()
                current_step = "unknown"
                if pos.step_index < len(steps):
                    current_step = steps[pos.step_index].get("name", f"step {pos.step_index}")
                return self._emit_decision(
                    f"Previous run in progress (status: {existing.status}, "
                    f"current step: '{current_step}'). Resume or start over? "
                    'Respond with {"decision": "resume"} or {"decision": "restart"}.'
                )

        state = self._initialize()
        return self._emit_setup(state)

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
        self._pending_task_ops = []
        state = self._load_state()

        if state.status != "running":
            if state.status == "paused" and result is None:
                state.status = "running"
            elif state.status == "awaiting_restart" and result is None:
                state.status = "running"
            elif state.status in ("complete", "error"):
                return self._emit_error(
                    f"Pipeline already {state.status}. Start a new run."
                )
            else:
                state.status = "running"

        if result is not None:
            new_ids = result.get("task_ids", {})
            if new_ids:
                state.task_ids.update(new_ids)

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

                self._add_complete_op(state, step_name)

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

    # ------------------------------------------------------------------
    # Task operations
    # ------------------------------------------------------------------

    def _build_setup_ops(self, state: PipelineState) -> list[dict]:
        """Create TaskCreate ops for all remaining named steps."""
        steps = self._get_steps()
        pos = state.get_position()
        ops = []
        for i in range(pos.step_index, len(steps)):
            step = steps[i]
            name = step.get("name")
            if not name or "goto" in step:
                continue
            ops.append({"op": "create", "subject": name})
        return ops

    def _emit_setup(self, state: PipelineState) -> dict:
        """Emit setup phase: TaskCreate ops for all remaining steps."""
        ops = self._build_setup_ops(state)
        instruction = (
            "Create these tasks and return the task IDs in your result as: "
            '{"status": "success", "task_ids": {"<subject>": "<id>", ...}}'
        )
        return {"type": "setup", "task_ops": ops, "instruction": instruction}

    def _emit_with_task_ops(self, instruction: str, state: PipelineState,
                            output_type: str = "instruction") -> dict:
        """Wrap instruction with accumulated task ops."""
        output = {"type": output_type, "instruction": instruction}
        if self._pending_task_ops:
            output["task_ops"] = self._pending_task_ops
            self._pending_task_ops = []
        return output

    def _progress_indicator(self, state: PipelineState) -> str:
        """Build [X/Y] progress indicator."""
        pos = state.get_position()
        total = len(self._get_steps())
        return f"[{pos.step_index + 1}/{total}]"

    def _add_complete_op(self, state: PipelineState, step_name: str) -> None:
        """Add a TaskUpdate(completed) op and drop the task_id."""
        task_id = state.task_ids.get(step_name)
        if task_id:
            self._pending_task_ops.append({
                "op": "update", "taskId": task_id, "status": "completed",
            })
            del state.task_ids[step_name]

    def _add_in_progress_op(self, state: PipelineState, step_name: str) -> None:
        """Add a TaskUpdate(in_progress) or TaskCreate if no ID exists."""
        task_id = state.task_ids.get(step_name)
        indicator = self._progress_indicator(state)
        active_form = f"{indicator} {step_name}"
        if task_id:
            self._pending_task_ops.append({
                "op": "update", "taskId": task_id,
                "status": "in_progress", "activeForm": active_form,
            })
        else:
            self._pending_task_ops.append({
                "op": "create", "subject": step_name,
                "set_in_progress": True, "activeForm": active_form,
            })

    # ------------------------------------------------------------------
    # Instruction resolution
    # ------------------------------------------------------------------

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
                step_name = step.get("name")
                if step_name:
                    self._add_complete_op(state, step_name)
                    state.history.append({
                        "step": step_name,
                        "result": {"status": "skipped"},
                        "timestamp": datetime.now(UTC).isoformat(),
                        "internal": True,
                    })
                frame["task_index"] += 1
                continue

            internal_result = self._handle_internal_step(step, module_name, resolver, state)
            if internal_result is not None:
                step_name = step.get("name", "internal")
                self._add_complete_op(state, step_name)
                if internal_result.get("status") == "failure":
                    self._advance_block(state, failed=True)
                    self._save_state(state)
                    if state.block_stack:
                        return self._next_block_instruction(state)
                    return self._next_instruction(state)
                frame["task_index"] += 1
                continue

            step_name = step.get("name", "unnamed")
            self._add_in_progress_op(state, step_name)
            instruction = self._build_instruction(step, module_name, resolver)
            self._save_state(state)
            if module_name == "negotiations":
                return self._emit_with_task_ops(instruction, state, output_type="negotiations")
            return self._emit_with_task_ops(instruction, state)

        self._advance_block(state)
        self._save_state(state)
        if state.block_stack:
            return self._next_block_instruction(state)
        return self._next_instruction(state)

    def _next_instruction(self, state: PipelineState) -> dict:
        """Determine and return the next instruction to emit."""
        max_iter = self.pipeline.get("pipeline", {}).get("max_iterations", MAX_ITERATIONS)
        state.iterations += 1
        if state.iterations > max_iter:
            state.status = "error"
            self._save_state(state)
            return self._emit_error(
                f"Safety limit reached: {max_iter} iterations. "
                "Pipeline may have an infinite loop. "
                "Set pipeline.max_iterations to increase the limit."
            )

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
                    return self._emit_error(f"goto target not found: '{target_name}'")
                pos.step_index = target_index
                state.set_position(pos)
                continue

            if "parallel" in step:
                branches = step["parallel"]
                step_name = step.get("name")
                if step_name:
                    self._add_in_progress_op(state, step_name)
                instruction = self._build_parallel_instruction(branches, resolver)
                state.set_position(pos)
                self._save_state(state)
                return self._emit_with_task_ops(instruction, state)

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
                step_name = step.get("name")
                if step_name:
                    self._add_complete_op(state, step_name)
                    state.history.append({
                        "step": step_name,
                        "result": {"status": "skipped"},
                        "timestamp": datetime.now(UTC).isoformat(),
                        "internal": True,
                    })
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
                step_name = step.get("name", "internal")
                self._add_complete_op(state, step_name)

                if module_name == "allow_restart":
                    state.status = "awaiting_restart"
                    pos.step_index += 1
                    state.set_position(pos)
                    self._save_state(state)
                    message = internal_result.get("message", "")
                    return self._emit_with_task_ops(
                        f"[Step: {step.get('name', 'allow_restart')}] "
                        f"Display this message to the user and then exit:\n\n{message}",
                        state,
                    )

                if pos.loop_index is not None:
                    pos.loop_index += 1
                    state.set_position(pos)
                    continue

                pos.step_index += 1
                state.set_position(pos)
                continue

            step_name = step.get("name", "unnamed")
            self._add_in_progress_op(state, step_name)
            instruction = self._build_instruction(step, module_name, resolver)
            state.set_position(pos)
            self._save_state(state)
            if module_name == "negotiations":
                return self._emit_with_task_ops(instruction, state, output_type="negotiations")
            return self._emit_with_task_ops(instruction, state)

        state.status = "complete"
        self._save_state(state)
        return self._emit_complete(state)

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
            "status": state.status,
            "current_step": current_step_name,
            "step_index": pos.step_index,
            "total_steps": len(steps),
            "steps_executed": len(state.history),
            "variables_count": len(state.variables),
            "created_at": state.created_at,
            "updated_at": state.updated_at,
        }
