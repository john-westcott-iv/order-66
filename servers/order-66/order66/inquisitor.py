"""Inquisitor — YAML pipeline linter and validator for Order 66.

Validates pipeline YAML files for structural correctness, module params,
variable references, goto targets, and common mistakes.

Usage:
    python3 -m order66.inquisitor <pipeline.yml>
    python3 -m order66.inquisitor <pipeline.yml> --strict
"""

import argparse
import json
import sys
from pathlib import Path

import yaml

from order66.extensions import load_extension, validate_extension
from order66.modules import MODULE_KEYS, MODULE_REGISTRY


def validate_pipeline(pipeline_path: str, strict: bool = False) -> list[dict]:
    """Validate a pipeline YAML file and return a list of findings.

    Each finding is a dict with: level (error/warning/info), message, step (optional).
    """
    findings = []

    path = Path(pipeline_path)
    if not path.exists():
        findings.append({"level": "error", "message": f"File not found: {pipeline_path}"})
        return findings

    try:
        with open(path) as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        findings.append({"level": "error", "message": f"YAML parse error: {e}"})
        return findings

    if not isinstance(data, dict):
        findings.append({"level": "error", "message": "Pipeline must be a YAML mapping"})
        return findings

    if "steps" not in data:
        findings.append({"level": "error", "message": "Pipeline must contain a 'steps' key"})
        return findings

    steps = data.get("steps", [])
    if not isinstance(steps, list):
        findings.append({"level": "error", "message": "'steps' must be a list"})
        return findings

    pipeline_meta = data.get("pipeline")
    if pipeline_meta is None:
        findings.append({
            "level": "error",
            "message": (
                "Pipeline must contain a 'pipeline' key with at least a 'name' field. "
                "Without it, the pipeline will not be discoverable by Order 66."
            ),
        })
    elif not isinstance(pipeline_meta, dict):
        findings.append({
            "level": "error",
            "message": "'pipeline' must be a mapping (e.g., pipeline: {name: my-pipeline})",
        })

    pipeline_vars = set(data.get("vars", {}).keys())
    pipeline_vars.add("chain_code")
    pipeline_vars.add("item")
    pipeline_vars.add("loop")

    registered_vars = set(pipeline_vars)
    step_names = set()
    goto_targets = []

    _validate_steps(steps, registered_vars, step_names, goto_targets, findings, strict, prefix="")

    for goto_info in goto_targets:
        if goto_info["target"] not in step_names:
            findings.append({
                "level": "error",
                "message": f"goto target '{goto_info['target']}' not found in step names",
                "step": goto_info["step"],
            })

    _check_goto_cycles(steps, findings)
    _check_stale_until(steps, findings)

    return findings


def _validate_steps(steps, registered_vars, step_names, goto_targets, findings, strict, prefix):
    """Recursively validate a list of steps."""
    for i, step in enumerate(steps):
        step_id = f"{prefix}step[{i}]"

        if not isinstance(step, dict):
            findings.append({"level": "error", "message": f"{step_id}: step must be a mapping"})
            continue

        if "block" in step:
            _validate_block(step, registered_vars, step_names, goto_targets, findings, strict, step_id)
            continue

        if "parallel" in step:
            _validate_parallel(step, registered_vars, step_names, goto_targets, findings, strict, step_id)
            continue

        if "goto" in step:
            name = step.get("name", step_id)
            step_names.add(name)
            goto_targets.append({"step": name, "target": step["goto"]})
            continue

        name = step.get("name")
        if name is None:
            findings.append({"level": "warning", "message": f"{step_id}: missing 'name' field"})
        else:
            if name in step_names:
                findings.append({
                    "level": "error",
                    "message": f"Duplicate step name: '{name}'",
                    "step": name,
                })
            step_names.add(name)

        module_name = _detect_module(step)
        if module_name is None:
            findings.append({
                "level": "error",
                "message": f"{step_id}: no recognized module key found. Expected one of: {sorted(MODULE_KEYS)}",
                "step": name,
            })
            continue

        module = MODULE_REGISTRY.get(module_name)
        if module:
            params = step[module_name]
            if not isinstance(params, dict):
                params = {}
            errors = module.validate(params)
            for error in errors:
                findings.append({"level": "error", "message": f"{name or step_id}: {error}", "step": name})

        target = step.get("target")
        valid_targets = {"orders", "orchestrator", "sub_agent", "user"}
        if target and target not in valid_targets:
            findings.append({
                "level": "error",
                "message": f"{name or step_id}: invalid target '{target}'. Must be one of: {sorted(valid_targets)}",
                "step": name,
            })

        if module_name == "negotiations" and target and target != "user":
            findings.append({
                "level": "warning",
                "message": f"{name or step_id}: negotiations module is always user-facing; target '{target}' will be ignored",
                "step": name,
            })

        register = step.get("register")
        if register:
            registered_vars.add(register)

        when = step.get("when")
        if when and strict:
            _check_var_references(when, registered_vars, findings, name or step_id)

        loop = step.get("loop")
        if loop and strict:
            _check_var_references(loop, registered_vars, findings, name or step_id)

        retries = step.get("retries")
        until = step.get("until")
        if retries and not until:
            findings.append({
                "level": "warning",
                "message": f"{name or step_id}: 'retries' without 'until' — retries will never stop early",
                "step": name,
            })
        if until and not retries:
            findings.append({
                "level": "warning",
                "message": f"{name or step_id}: 'until' without 'retries' — defaults to 3 retries",
                "step": name,
            })

        on_exhausted = step.get("on_retries_exhausted")
        if on_exhausted and on_exhausted not in ("pause_for_user", "error"):
            findings.append({
                "level": "error",
                "message": (
                    f"{name or step_id}: invalid on_retries_exhausted '{on_exhausted}'. "
                    "Must be 'pause_for_user' or 'error'"
                ),
                "step": name,
            })


def _validate_block(step, registered_vars, step_names, goto_targets, findings, strict, step_id):
    """Validate a block/rescue/always structure."""
    block_steps = step.get("block", [])
    if not isinstance(block_steps, list):
        findings.append({"level": "error", "message": f"{step_id}: 'block' must be a list"})
        return

    _validate_steps(block_steps, registered_vars, step_names, goto_targets, findings, strict, f"{step_id}.block.")

    rescue_steps = step.get("rescue", [])
    if rescue_steps:
        if not isinstance(rescue_steps, list):
            findings.append({"level": "error", "message": f"{step_id}: 'rescue' must be a list"})
        else:
            prefix = f"{step_id}.rescue."
            _validate_steps(rescue_steps, registered_vars, step_names, goto_targets, findings, strict, prefix)

    always_steps = step.get("always", [])
    if always_steps:
        if not isinstance(always_steps, list):
            findings.append({"level": "error", "message": f"{step_id}: 'always' must be a list"})
        else:
            prefix = f"{step_id}.always."
            _validate_steps(always_steps, registered_vars, step_names, goto_targets, findings, strict, prefix)


def _validate_parallel(step, registered_vars, step_names, goto_targets, findings, strict, step_id):
    """Validate a parallel container."""
    branches = step.get("parallel", [])
    if not isinstance(branches, list):
        findings.append({"level": "error", "message": f"{step_id}: 'parallel' must be a list"})
        return

    _validate_steps(branches, registered_vars, step_names, goto_targets, findings, strict, f"{step_id}.parallel.")


def _detect_module(step):
    """Detect which module key is present in a step."""
    for key in MODULE_KEYS:
        if key in step:
            return key
    return None


def _check_goto_cycles(steps, findings):
    """Detect backward gotos (jumps to same or earlier step index)."""
    name_to_index = {}
    for i, step in enumerate(steps):
        name = step.get("name")
        if name:
            name_to_index[name] = i

    for i, step in enumerate(steps):
        if "goto" not in step:
            continue
        target = step["goto"]
        target_index = name_to_index.get(target)
        if target_index is None:
            continue
        if target_index <= i:
            src = step.get("name", f"step[{i}]")
            guarded = bool(step.get("when"))
            if guarded:
                findings.append({
                    "level": "info",
                    "message": f"goto cycle detected (guarded by 'when'): '{src}' → '{target}'",
                })
            else:
                findings.append({
                    "level": "warning",
                    "message": f"goto cycle detected (unguarded — may loop forever): '{src}' → '{target}'",
                })


def _check_stale_until(steps, findings):
    """Warn when an 'until' condition references a variable not registered by the step itself."""
    import re
    for step in steps:
        until_expr = step.get("until")
        if not until_expr:
            continue
        register_var = step.get("register")
        refs = re.findall(r"\{\{\s*(\w+)", until_expr)
        for ref in refs:
            if ref in ("true", "false", "none", "not"):
                continue
            if register_var and ref == register_var:
                continue
            findings.append({
                "level": "warning",
                "message": (
                    f"{step.get('name', 'unnamed')}: 'until' references '{{ {ref} }}' "
                    f"which is not registered by this step — condition may never change on retry"
                ),
                "step": step.get("name"),
            })


def _check_var_references(template, registered_vars, findings, step_name):
    """Check if Jinja2 variable references in a template are likely defined."""
    import re
    refs = re.findall(r"\{\{\s*(\w+)", template)
    for ref in refs:
        if ref not in registered_vars and ref not in ("true", "false", "none", "not"):
            findings.append({
                "level": "info",
                "message": f"{step_name}: references variable '{{ {ref} }}' which may not be registered yet",
                "step": step_name,
            })


def validate_extension_file(extension_path: str, pipeline_path: str | None = None) -> list[dict]:
    """Validate an extension YAML file. Optionally cross-check against a base pipeline."""
    findings = []

    try:
        ext_data = load_extension(extension_path)
    except ValueError as e:
        findings.append({"level": "error", "message": str(e)})
        return findings

    ext_step_names: set[str] = set()
    for key in ("pre_skill_steps", "post_skill_steps"):
        for step in ext_data.get(key, []):
            if isinstance(step, dict):
                name = step.get("name")
                if name:
                    if name in ext_step_names:
                        findings.append({
                            "level": "error",
                            "message": f"Duplicate step name in extension: '{name}'",
                            "step": name,
                        })
                    ext_step_names.add(name)

    for entry in ext_data.get("extensions", []):
        for key in ("pre_steps", "post_steps"):
            for step in entry.get(key, []):
                if isinstance(step, dict):
                    name = step.get("name")
                    if name:
                        if name in ext_step_names:
                            findings.append({
                                "level": "error",
                                "message": f"Duplicate step name in extension: '{name}'",
                                "step": name,
                            })
                        ext_step_names.add(name)

    if pipeline_path:
        path = Path(pipeline_path)
        if path.exists():
            with open(path) as f:
                pipeline_data = yaml.safe_load(f)
            if isinstance(pipeline_data, dict) and "steps" in pipeline_data:
                cross_findings = validate_extension(ext_data, pipeline_data["steps"])
                findings.extend(cross_findings)

    return findings


def get_schema() -> dict:
    """Return the Order 66 pipeline schema as structured data."""
    modules = {}
    for name, module in MODULE_REGISTRY.items():
        modules[name] = {
            "required": list(module.required_params),
            "default_target": module.default_target,
        }
    return {
        "modules": modules,
        "containers": ["block", "parallel"],
        "modifiers": ["when", "loop", "register", "retries", "until", "goto", "target", "vars"],
        "targets": sorted({"orders", "orchestrator", "sub_agent", "user"}),
    }


def main():
    parser = argparse.ArgumentParser(description="Inquisitor — Order 66 pipeline YAML linter")
    parser.add_argument("pipeline", nargs="?", help="Path to the pipeline YAML file")
    parser.add_argument("--strict", action="store_true", help="Enable strict mode (check variable references)")
    parser.add_argument("--json", action="store_true", dest="json_output", help="Output findings as JSON")
    parser.add_argument("--schema", action="store_true", help="Dump module schema as JSON and exit")
    parser.add_argument("--extensions", help="Path to an extension YAML file to validate")
    args = parser.parse_args()

    if args.schema:
        print(json.dumps(get_schema(), indent=2))
        return

    if not args.pipeline and not args.extensions:
        parser.error("pipeline is required (unless using --schema or --extensions)")

    findings = []

    if args.pipeline:
        findings.extend(validate_pipeline(args.pipeline, strict=args.strict))

    if args.extensions:
        findings.extend(validate_extension_file(args.extensions, pipeline_path=args.pipeline))

    if args.json_output:
        print(json.dumps(findings, indent=2))
    else:
        errors = [f for f in findings if f["level"] == "error"]
        warnings = [f for f in findings if f["level"] == "warning"]
        infos = [f for f in findings if f["level"] == "info"]

        for f in errors:
            print(f"ERROR: {f['message']}")
        for f in warnings:
            print(f"WARNING: {f['message']}")
        for f in infos:
            print(f"INFO: {f['message']}")

        if not findings:
            print("Pipeline is valid.")
        else:
            print(f"\n{len(errors)} error(s), {len(warnings)} warning(s), {len(infos)} info(s)")

    sys.exit(1 if any(f["level"] == "error" for f in findings) else 0)


if __name__ == "__main__":
    main()
