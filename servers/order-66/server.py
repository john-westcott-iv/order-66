"""Order 66 MCP Server — persistent pipeline engine."""

import json
import tempfile
from pathlib import Path

import yaml
from mcp.server.fastmcp import FastMCP

from order66.engine import PipelineEngine
from order66.inquisitor import (
    get_schema as _get_schema,
    validate_extension_file,
    validate_pipeline as _validate,
)
from order66.modules import MODULE_KEYS

mcp = FastMCP("order-66")
_engines: dict[str, PipelineEngine] = {}

BUNDLED_PIPELINES = Path(__file__).parent / "pipelines"
SCAN_ROOTS = [Path.home() / ".claude", Path("/sandbox")]
STATE_DIR = Path("/sandbox/aap-sdlc/order-66")


def _check_pipeline_yaml(path: Path) -> tuple[bool, str | None]:
    """Check if a file is a valid, discoverable pipeline YAML.

    Returns (True, None) if valid.
    Returns (False, reason) if it has steps but fails structural check (near-miss).
    Returns (False, None) if it's not pipeline-like at all.
    """
    try:
        with open(path) as f:
            data = yaml.safe_load(f)
    except Exception:
        return False, None
    if not isinstance(data, dict):
        return False, None
    if "steps" not in data:
        return False, None
    pipeline_val = data.get("pipeline")
    if pipeline_val is None:
        return False, "missing required 'pipeline' top-level key"
    if not isinstance(pipeline_val, dict):
        return False, "'pipeline' value is not a mapping"
    return True, None


def _discover() -> tuple[
    dict[str, Path],
    dict[str, list[Path]],
    dict[str, list[Path]],
    dict[str, list[tuple[Path, str]]],
]:
    """Scan all pipeline/extension sources. Called on every start_pipeline.

    Returns (resolved_pipelines, extensions, pipeline_conflicts, near_misses).
    """
    pipelines: dict[str, list[Path]] = {}
    extensions: dict[str, list[Path]] = {}
    near_misses: dict[str, list[tuple[Path, str]]] = {}

    for yml in BUNDLED_PIPELINES.glob("*.yml"):
        pipelines[yml.stem] = [yml]

    for root in SCAN_ROOTS:
        if not root.exists():
            continue
        for yml in root.rglob("pipelines/*.yml"):
            if yml.is_relative_to(BUNDLED_PIPELINES):
                continue
            valid, reason = _check_pipeline_yaml(yml)
            if valid:
                pipelines.setdefault(yml.stem, []).append(yml)
            elif reason:
                near_misses.setdefault(yml.stem, []).append((yml, reason))
        for yml in root.rglob("pipelines/*.yaml"):
            valid, reason = _check_pipeline_yaml(yml)
            if valid:
                pipelines.setdefault(yml.stem, []).append(yml)
            elif reason:
                near_misses.setdefault(yml.stem, []).append((yml, reason))
        for yml in root.rglob("extensions/*.yml"):
            extensions.setdefault(yml.stem, []).append(yml)
        for yml in root.rglob("extensions/*.yaml"):
            extensions.setdefault(yml.stem, []).append(yml)

    resolved: dict[str, Path] = {}
    conflicts: dict[str, list[Path]] = {}
    for name, paths in pipelines.items():
        if paths[0].is_relative_to(BUNDLED_PIPELINES):
            resolved[name] = paths[0]
        elif len(paths) == 1:
            resolved[name] = paths[0]
        else:
            conflicts[name] = paths

    return resolved, extensions, conflicts, near_misses


def _resolve_pipeline(
    name: str,
    pipelines: dict[str, Path],
    conflicts: dict[str, list[Path]],
    near_misses: dict[str, list[tuple[Path, str]]] | None = None,
) -> Path:
    """Resolve pipeline name to YAML path."""
    if name in conflicts:
        locations = ", ".join(str(p.parent.parent.name) for p in conflicts[name])
        raise ValueError(
            f"Multiple pipelines found for '{name}' in: {locations}. "
            "Use Bad Batch to enable a specific one."
        )
    path = pipelines.get(name)
    if not path:
        if near_misses and name in near_misses:
            details = "; ".join(
                f"{p} ({reason})" for p, reason in near_misses[name]
            )
            raise FileNotFoundError(
                f"Pipeline '{name}' not found. "
                f"Found {len(near_misses[name])} candidate file(s) "
                f"that could not be loaded: {details}"
            )
        raise FileNotFoundError(f"Pipeline '{name}' not found")
    return path


def _resolve_extension(name: str, extensions: dict[str, list[Path]]) -> Path | None:
    """Resolve extension for a pipeline. Errors on conflict."""
    paths = extensions.get(name, [])
    if len(paths) > 1:
        locations = ", ".join(str(p.parent.parent.name) for p in paths)
        raise ValueError(
            f"Multiple extensions found for '{name}' in: {locations}. "
            "Use Bad Batch to enable a specific one."
        )
    return paths[0] if paths else None


def _get_pipeline_id(engine: PipelineEngine) -> str:
    name = engine.state_file.name
    return name.removesuffix(".state.json")


def _rehydrate(pipeline_id: str) -> PipelineEngine | None:
    state_file = STATE_DIR / f"{pipeline_id}.state.json"
    if not state_file.exists():
        return None
    with open(state_file) as f:
        data = json.load(f)
    pipeline_path = data.get("_pipeline_path")
    if not pipeline_path or not Path(pipeline_path).exists():
        return None
    run_vars = data.get("_run_vars", {})
    extension_path = data.get("_extension_path") or None
    work_dir = data.get("_cwd") or None
    engine = PipelineEngine(
        pipeline_path,
        run_vars=run_vars,
        extension_path=extension_path,
        cwd=work_dir,
    )
    engine.state_file = state_file
    _engines[pipeline_id] = engine
    return engine


def _format(pipeline_id: str, output: dict) -> str:
    output["pipeline_id"] = pipeline_id
    return json.dumps(output, indent=2, default=str)


@mcp.tool()
def list_available_pipelines() -> str:
    """List pipeline definitions available to start.

    Scans bundled pipelines and all configured search roots for YAML
    definitions.  Returns resolved pipelines, conflicts (same name in
    multiple locations), and near-misses (files that look like pipelines
    but failed validation).
    """
    resolved, extensions, conflicts, near_misses = _discover()

    pipelines_out: dict = {}
    for name, path in sorted(resolved.items()):
        entry: dict = {"path": str(path), "has_extension": name in extensions}
        try:
            with open(path) as f:
                data = yaml.safe_load(f)
            pipeline_meta = data.get("pipeline", {})
            if isinstance(pipeline_meta, dict):
                desc = pipeline_meta.get("description")
                if desc:
                    entry["description"] = desc
                display_name = pipeline_meta.get("name")
                if display_name:
                    entry["display_name"] = display_name
        except Exception:
            pass
        pipelines_out[name] = entry

    result: dict = {"pipelines": pipelines_out}
    if conflicts:
        result["conflicts"] = {
            name: [str(p) for p in paths]
            for name, paths in sorted(conflicts.items())
        }
    if near_misses:
        result["near_misses"] = {
            name: [{"path": str(p), "reason": reason} for p, reason in entries]
            for name, entries in sorted(near_misses.items())
        }
    return json.dumps(result, indent=2)


@mcp.tool()
def start_pipeline(name: str, run_vars: str = "{}", cwd: str = "") -> str:
    """Start a new pipeline. Always creates a fresh instance.

    Args:
        name: Pipeline name (e.g. 'moff-create', 'code-review').
        run_vars: JSON string of run variables.
        cwd: Working directory for bash command execution.
    """
    pipelines, extensions, conflicts, near_misses = _discover()
    path = _resolve_pipeline(name, pipelines, conflicts, near_misses)
    ext_path = _resolve_extension(name, extensions)
    parsed_vars = json.loads(run_vars)
    work_dir = cwd or None
    engine = PipelineEngine(
        str(path),
        run_vars=parsed_vars,
        extension_path=str(ext_path) if ext_path else None,
        cwd=work_dir,
        unique_id=True,
    )
    pid = _get_pipeline_id(engine)
    _engines[pid] = engine
    output = engine.execute(None)
    if output.get("type") in ("complete", "error"):
        _engines.pop(pid, None)
    return _format(pid, output)


@mcp.tool()
def execute_step(pipeline_id: str, previous_result: str = "{}") -> str:
    """Advance a pipeline by providing the previous step's result.

    Args:
        pipeline_id: Pipeline identifier from start_pipeline.
        previous_result: JSON string with the step result.
    """
    engine = _engines.get(pipeline_id) or _rehydrate(pipeline_id)
    if not engine:
        return json.dumps(
            {
                "type": "error",
                "pipeline_id": pipeline_id,
                "instruction": f"Unknown pipeline: {pipeline_id}",
            }
        )
    parsed = json.loads(previous_result)
    output = engine.execute(parsed)
    if output.get("type") in ("complete", "error"):
        _engines.pop(pipeline_id, None)
    return _format(pipeline_id, output)


@mcp.tool()
def list_pipelines(status: str = "") -> str:
    """List pipelines with their current state.

    Args:
        status: Filter by status (e.g. 'awaiting_restart'). Empty returns all.
    """
    if not STATE_DIR.exists():
        return json.dumps([])
    results = []
    for state_file in STATE_DIR.glob("*.state.json"):
        with open(state_file) as f:
            data = json.load(f)
        if status and data.get("status") != status:
            continue
        results.append(
            {
                "pipeline_id": state_file.name.removesuffix(".state.json"),
                "name": data.get("_pipeline_name", ""),
                "status": data.get("status", ""),
                "run_vars": data.get("_run_vars", {}),
                "current_step": data.get("current_step_name", ""),
                "updated": state_file.stat().st_mtime,
            }
        )
    results.sort(key=lambda x: x["updated"], reverse=True)
    return json.dumps(results, indent=2, default=str)


@mcp.tool()
def get_status(pipeline_id: str) -> str:
    """Get current pipeline status without advancing.

    Args:
        pipeline_id: Pipeline identifier from start_pipeline.
    """
    engine = _engines.get(pipeline_id) or _rehydrate(pipeline_id)
    if not engine:
        return json.dumps(
            {
                "type": "error",
                "pipeline_id": pipeline_id,
                "instruction": f"Unknown pipeline: {pipeline_id}",
            }
        )
    return json.dumps(engine.get_status(), indent=2, default=str)


@mcp.tool()
def get_schema() -> str:
    """Return the Order 66 pipeline schema."""
    return json.dumps(_get_schema(), indent=2)


@mcp.tool()
def validate_pipeline(
    pipeline_path: str = "",
    pipeline_content: str = "",
    strict: bool = False,
    extension_path: str = "",
) -> str:
    """Validate a pipeline YAML against the Order 66 schema.

    Args:
        pipeline_path: Path to a pipeline YAML file (use this OR pipeline_content).
        pipeline_content: Raw YAML content to validate (use this OR pipeline_path).
        strict: Enable strict mode (check variable references).
        extension_path: Optional extension file to cross-validate.
    """
    temp_path = None
    if pipeline_content:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yml", delete=False
        ) as f:
            f.write(pipeline_content)
            temp_path = f.name
            pipeline_path = temp_path
    if not pipeline_path:
        return json.dumps(
            [{"level": "error", "message": "Provide pipeline_path or pipeline_content"}]
        )
    try:
        findings = _validate(pipeline_path, strict=strict)
        if extension_path:
            findings.extend(
                validate_extension_file(extension_path, pipeline_path=pipeline_path)
            )
        return json.dumps(findings, indent=2)
    finally:
        if temp_path:
            Path(temp_path).unlink(missing_ok=True)


CONTAINER_KEYS = {"block", "parallel"}
_DETAIL_FIELDS = {
    "bash": lambda p: p.get("command", ""),
    "skill": lambda p: p.get("skill_name", p.get("name", "")),
    "evaluate": lambda p: _truncate(p.get("prompt", ""), 120),
    "prompt_user": lambda p: p.get("message", ""),
    "message": lambda p: _truncate(p.get("text", ""), 120),
    "negotiations": lambda p: p.get("goal", ""),
    "mcp_tool": lambda p: f"{p.get('server', '')}:{p.get('tool', '')}",
    "allow_restart": lambda p: p.get("message", ""),
}
_MODIFIER_KEYS = ("when", "register", "loop", "goto", "retries", "until",
                   "target", "on_retries_exhausted")


def _truncate(text: str, max_len: int) -> str:
    text = str(text).replace("\n", " ").strip()
    if len(text) <= max_len:
        return text
    return text[:max_len - 3] + "..."


def _detect_module(step: dict) -> str | None:
    for key in MODULE_KEYS:
        if key in step:
            return key
    return None


def _step_detail(step: dict, module_key: str | None) -> str | None:
    if not module_key:
        return None
    extractor = _DETAIL_FIELDS.get(module_key)
    if not extractor:
        return None
    params = step.get(module_key, {})
    if isinstance(params, str):
        return _truncate(params, 120)
    if not isinstance(params, dict):
        return None
    return extractor(params)


def _count_steps(steps: list) -> int:
    count = 0
    for step in steps:
        if "block" in step:
            count += _count_steps(step.get("block", []))
            count += _count_steps(step.get("rescue", []))
            count += _count_steps(step.get("always", []))
        elif "parallel" in step:
            count += _count_steps(step.get("parallel", []))
        else:
            count += 1
    return count


def _summarize_steps(steps: list) -> list[dict]:
    result = []
    for step in steps:
        if "block" in step:
            entry: dict = {
                "name": step.get("name"),
                "type": "block",
                "block": _summarize_steps(step.get("block", [])),
            }
            if step.get("rescue"):
                entry["rescue"] = _summarize_steps(step["rescue"])
            if step.get("always"):
                entry["always"] = _summarize_steps(step["always"])
            result.append(entry)
        elif "parallel" in step:
            result.append({
                "name": step.get("name"),
                "type": "parallel",
                "branches": _summarize_steps(step.get("parallel", [])),
            })
        else:
            module = _detect_module(step)
            entry = {
                "name": step.get("name"),
                "module": module,
            }
            detail = _step_detail(step, module)
            if detail:
                entry["detail"] = detail
            modifiers = {
                k: step[k] for k in _MODIFIER_KEYS if k in step
            }
            if modifiers:
                entry["modifiers"] = modifiers
            result.append(entry)
    return result


def _build_summary(
    data: dict, name: str, path: Path, has_extension: bool,
) -> dict:
    pipeline_meta = data.get("pipeline", {})
    steps = data.get("steps", [])
    result: dict = {
        "pipeline": {
            "name": pipeline_meta.get("name", name),
            "description": pipeline_meta.get("description", ""),
            "path": str(path),
        },
        "vars": data.get("vars", {}),
        "steps": _summarize_steps(steps),
        "total_step_count": _count_steps(steps),
        "has_extension": has_extension,
    }
    max_iter = pipeline_meta.get("max_iterations")
    if max_iter is not None:
        result["pipeline"]["max_iterations"] = max_iter
    return result


def _sanitize_mermaid(text: str) -> str:
    return (
        str(text)
        .replace('"', "'")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("[", "&#91;")
        .replace("]", "&#93;")
        .replace("{", "&#123;")
        .replace("}", "&#125;")
        .replace("\n", " ")
        .strip()
    )


def _build_mermaid(data: dict) -> str:
    steps = data.get("steps", [])
    lines = ["flowchart TD"]
    counter = [0]
    name_to_id: dict[str, str] = {}
    deferred_gotos: list[tuple[str, str]] = []

    def next_id(prefix: str = "s") -> str:
        node_id = f"{prefix}{counter[0]}"
        counter[0] += 1
        return node_id

    def render_steps(steps: list, prev_id: str | None = None) -> str | None:
        for step in steps:
            if "block" in step:
                prev_id = render_block(step, prev_id)
            elif "parallel" in step:
                prev_id = render_parallel(step, prev_id)
            else:
                prev_id = render_regular(step, prev_id)
        return prev_id

    def render_regular(step: dict, prev_id: str | None) -> str:
        node_id = next_id()
        step_name = _sanitize_mermaid(step.get("name", "unnamed"))
        module = _detect_module(step)
        label = f"{step_name}&lt;br/&gt;&lt;i&gt;{module or 'unknown'}&lt;/i&gt;"

        if step.get("name"):
            name_to_id[step["name"]] = node_id

        when_expr = step.get("when")
        if when_expr:
            decision_id = next_id("d")
            cond_text = _sanitize_mermaid(_truncate(str(when_expr), 60))
            lines.append(f'    {decision_id}{{"{cond_text}"}}')
            if prev_id:
                lines.append(f"    {prev_id} --> {decision_id}")
            lines.append(f'    {node_id}["{label}"]')
            lines.append(f"    {decision_id} -->|yes| {node_id}")
        else:
            lines.append(f'    {node_id}["{label}"]')
            if prev_id:
                lines.append(f"    {prev_id} --> {node_id}")

        if step.get("goto"):
            deferred_gotos.append((node_id, step["goto"]))

        if step.get("loop"):
            loop_expr = _sanitize_mermaid(_truncate(str(step["loop"]), 40))
            lines.append(f'    {node_id} -->|"loop: {loop_expr}"| {node_id}')

        return node_id

    def render_parallel(step: dict, prev_id: str | None) -> str:
        fork_id = next_id("fork")
        join_id = next_id("join")
        step_name = _sanitize_mermaid(step.get("name", "parallel"))
        lines.append(f'    {fork_id}[["{step_name}: fork"]]')
        if prev_id:
            lines.append(f"    {prev_id} --> {fork_id}")

        branches = step.get("parallel", [])
        for branch in branches:
            branch_id = next_id()
            b_name = _sanitize_mermaid(branch.get("name", "branch"))
            b_module = _detect_module(branch)
            b_label = f"{b_name}&lt;br/&gt;&lt;i&gt;{b_module or 'unknown'}&lt;/i&gt;"
            lines.append(f'    {branch_id}["{b_label}"]')
            lines.append(f"    {fork_id} --> {branch_id}")
            lines.append(f"    {branch_id} --> {join_id}")

        lines.append(f'    {join_id}[["join"]]')
        return join_id

    def render_block(step: dict, prev_id: str | None) -> str:
        block_sg_id = next_id("blk")
        block_steps = step.get("block", [])
        rescue_steps = step.get("rescue", [])
        always_steps = step.get("always", [])

        lines.append(f"    subgraph {block_sg_id} [Block]")
        last_block = render_steps(block_steps)
        lines.append("    end")
        if prev_id:
            lines.append(f"    {prev_id} --> {block_sg_id}")

        last_node = last_block

        if rescue_steps:
            rescue_sg_id = next_id("rsc")
            lines.append(f"    subgraph {rescue_sg_id} [Rescue]")
            render_steps(rescue_steps)
            lines.append("    end")
            lines.append(
                f'    {block_sg_id} -.->|"on failure"| {rescue_sg_id}'
            )

        if always_steps:
            always_sg_id = next_id("alw")
            lines.append(f"    subgraph {always_sg_id} [Always]")
            last_always = render_steps(always_steps)
            lines.append("    end")
            lines.append(f"    {block_sg_id} --> {always_sg_id}")
            last_node = last_always

        return last_node or block_sg_id

    render_steps(steps)

    for from_id, target_name in deferred_gotos:
        target_id = name_to_id.get(target_name)
        if target_id:
            lines.append(f"    {from_id} -.-> {target_id}")

    return "\n".join(lines)


@mcp.tool()
def show_pipeline(name: str, view: str = "summary") -> str:
    """Show a pipeline definition without starting it.

    Args:
        name: Pipeline name (e.g. 'moff-create', 'code-review').
        view: View mode: 'summary' (structured overview), 'visual' (mermaid flowchart), 'export' (raw YAML).
    """
    if view not in ("summary", "visual", "export"):
        return json.dumps(
            {"error": f"Invalid view '{view}'. Must be one of: summary, visual, export"}
        )

    pipelines, extensions, conflicts, near_misses = _discover()
    path = _resolve_pipeline(name, pipelines, conflicts, near_misses)
    has_extension = name in extensions

    if view == "export":
        with open(path) as f:
            content = f.read()
        return json.dumps({"format": "yaml", "content": content})

    with open(path) as f:
        data = yaml.safe_load(f)

    if view == "visual":
        diagram = _build_mermaid(data)
        return json.dumps({"format": "mermaid", "diagram": diagram})

    return json.dumps(_build_summary(data, name, path, has_extension), indent=2)


if __name__ == "__main__":
    mcp.run(transport="stdio")
