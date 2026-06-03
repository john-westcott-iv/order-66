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


if __name__ == "__main__":
    mcp.run(transport="stdio")
