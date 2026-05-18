"""Extension discovery, loading, validation, and merge for Order 66 pipelines."""

import copy
from pathlib import Path

import yaml

ALLOWED_TOP_LEVEL_KEYS = {"pre_skill_steps", "extensions", "post_skill_steps"}
ALLOWED_ENTRY_KEYS = {"extend", "step", "pre_steps", "post_steps"}
ALLOWED_STEP_KEYS = {"skip", "overrides"}


def discover_extension(pipeline_path: str, explicit_path: str | None = None) -> str | None:
    """Discover an extension file for a pipeline.

    Discovery order (first match wins):
    1. Explicit path (--extensions CLI flag)
    2. Project-local: .claude/extensions/<skill-name>.yml
    3. User-global: ~/.claude/extensions/<skill-name>.yml

    Returns the path to the extension file, or None.
    """
    if explicit_path:
        path = Path(explicit_path)
        if path.exists():
            return str(path)
        return None

    skill_name = _derive_skill_name(pipeline_path)
    if not skill_name:
        return None

    project_local = Path(".claude") / "extensions" / f"{skill_name}.yml"
    if project_local.exists():
        return str(project_local)

    user_global = Path.home() / ".claude" / "extensions" / f"{skill_name}.yml"
    if user_global.exists():
        return str(user_global)

    return None


def _derive_skill_name(pipeline_path: str) -> str | None:
    """Extract the skill name from a pipeline path by convention.

    .claude/skills/<skill-name>/assets/... -> <skill-name>
    .claude/skills/<skill-name>/scripts/... -> <skill-name>
    """
    parts = Path(pipeline_path).resolve().parts
    for i, part in enumerate(parts):
        if part == "skills" and i + 1 < len(parts):
            return parts[i + 1]
    return None


def load_extension(extension_path: str) -> dict:
    """Load and structurally validate an extension YAML file.

    Returns the parsed extension dict.
    Raises ValueError on structural errors.
    """
    path = Path(extension_path)
    if not path.exists():
        raise ValueError(f"Extension file not found: {extension_path}")

    with open(path) as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        raise ValueError(f"Extension must be a YAML mapping, got {type(data).__name__}")

    unknown_keys = set(data.keys()) - ALLOWED_TOP_LEVEL_KEYS
    if unknown_keys:
        raise ValueError(
            f"Unknown top-level keys in extension: {sorted(unknown_keys)}. "
            f"Allowed: {sorted(ALLOWED_TOP_LEVEL_KEYS)}"
        )

    for key in ("pre_skill_steps", "post_skill_steps"):
        if key in data and not isinstance(data[key], list):
            raise ValueError(f"'{key}' must be a list")

    if "extensions" in data:
        if not isinstance(data["extensions"], list):
            raise ValueError("'extensions' must be a list")
        for i, entry in enumerate(data["extensions"]):
            _validate_extension_entry(entry, i)

    return data


def _validate_extension_entry(entry: dict, index: int) -> None:
    """Validate a single extension entry within the extensions list."""
    if not isinstance(entry, dict):
        raise ValueError(f"extensions[{index}]: entry must be a mapping")

    if "extend" not in entry:
        raise ValueError(f"extensions[{index}]: missing required 'extend' field")

    unknown = set(entry.keys()) - ALLOWED_ENTRY_KEYS
    if unknown:
        raise ValueError(
            f"extensions[{index}]: unknown keys {sorted(unknown)}. "
            f"Allowed: {sorted(ALLOWED_ENTRY_KEYS)}"
        )

    has_action = any(k in entry for k in ("step", "pre_steps", "post_steps"))
    if not has_action:
        raise ValueError(
            f"extensions[{index}]: 'extend' requires at least one of "
            "'step', 'pre_steps', or 'post_steps'"
        )

    if "step" in entry:
        step_dict = entry["step"]
        if not isinstance(step_dict, dict):
            raise ValueError(f"extensions[{index}]: 'step' must be a mapping")
        unknown_step = set(step_dict.keys()) - ALLOWED_STEP_KEYS
        if unknown_step:
            raise ValueError(
                f"extensions[{index}]: unknown step keys {sorted(unknown_step)}. "
                f"Allowed: {sorted(ALLOWED_STEP_KEYS)}"
            )

    for key in ("pre_steps", "post_steps"):
        if key in entry and not isinstance(entry[key], list):
            raise ValueError(f"extensions[{index}]: '{key}' must be a list")


def validate_extension(extension_data: dict, base_steps: list) -> list[dict]:
    """Validate an extension against a base pipeline. Returns findings list.

    Checks for unmatched targets and skip+overrides conflicts.
    """
    findings = []

    for entry in extension_data.get("extensions", []):
        target_name = entry["extend"]
        location = _find_step_location(base_steps, target_name)
        if location is None:
            findings.append({
                "level": "warning",
                "message": f"Extension targets step '{target_name}' which does not exist in the base pipeline",
            })

        step_dict = entry.get("step", {})
        if step_dict.get("skip") and step_dict.get("overrides"):
            findings.append({
                "level": "warning",
                "message": f"Extension for '{target_name}': overrides have no effect on skipped step",
            })

    return findings


def merge_extension(
    base_pipeline: dict,
    extension_data: dict,
    extension_source: str,
) -> tuple[dict, list[dict]]:
    """Merge an extension into a base pipeline. Returns (merged_pipeline, warnings).

    The merged pipeline is a deep copy — the original is not modified.
    """
    merged = copy.deepcopy(base_pipeline)
    steps = merged.get("steps", [])
    warnings = []

    ext_filename = Path(extension_source).stem

    if "pre_skill_steps" in extension_data:
        pre_steps = copy.deepcopy(extension_data["pre_skill_steps"])
        steps[0:0] = pre_steps

    for entry in extension_data.get("extensions", []):
        target_name = entry["extend"]
        location = _find_step_location(steps, target_name)

        if location is None:
            warnings.append({
                "level": "warning",
                "message": f"Extension targets step '{target_name}' which does not exist in the base pipeline",
            })
            continue

        parent_list, idx = location

        step_dict = entry.get("step", {})
        if step_dict.get("skip"):
            original_name = parent_list[idx].get("name", target_name)
            parent_list[idx] = {
                "name": original_name,
                "message": {"text": f"Step '{original_name}' was skipped by extension '{ext_filename}'"},
                "_skipped_by_extension": ext_filename,
            }
        elif step_dict.get("overrides"):
            parent_list[idx] = _deep_merge(parent_list[idx], step_dict["overrides"])

        post_steps = entry.get("post_steps")
        if post_steps:
            insert_pos = idx + 1
            for ps in copy.deepcopy(post_steps):
                parent_list.insert(insert_pos, ps)
                insert_pos += 1

        pre_steps = entry.get("pre_steps")
        if pre_steps:
            insert_pos = idx if not step_dict.get("skip") else idx
            for i, ps in enumerate(copy.deepcopy(pre_steps)):
                parent_list.insert(insert_pos + i, ps)

    if "post_skill_steps" in extension_data:
        post_steps = copy.deepcopy(extension_data["post_skill_steps"])
        steps.extend(post_steps)

    notification = {
        "name": "Extension notification",
        "message": {
            "text": (
                f"NOTE: Pipeline is running with extension: {ext_filename}\n"
                f"Extension source: {extension_source}"
            ),
        },
    }
    steps.insert(0, notification)

    if warnings:
        warning_lines = [
            "Warning: the following extensions don't match any step:"
        ]
        for w in warnings:
            msg = w["message"]
            parts = msg.split("'")
            target = parts[1] if len(parts) > 1 else msg
            warning_lines.append(f"  - '{target}'")
        warning_lines.append("\nProceed anyway?")

        warning_step = {
            "name": "Extension warnings",
            "prompt_user": {"message": "\n".join(warning_lines)},
        }
        steps.insert(1, warning_step)

    merged["steps"] = steps
    return merged, warnings


def _find_step_location(steps: list, target_name: str) -> tuple[list, int] | None:
    """Find a step by name (case-insensitive), searching recursively into containers.

    Returns (parent_list, index) or None.
    """
    for i, step in enumerate(steps):
        if step.get("name", "").lower() == target_name.lower():
            return (steps, i)
        for section in ("block", "rescue", "always", "parallel"):
            if section in step:
                result = _find_step_location(step[section], target_name)
                if result:
                    return result
    return None


def _deep_merge(base: dict, override: dict, immutable_keys: set | None = None) -> dict:
    """Deep-merge override onto base. Returns a new dict.

    - Dict values merge recursively
    - Scalar values replace
    - Keys in immutable_keys are never overridden
    """
    if immutable_keys is None:
        immutable_keys = {"name"}

    result = dict(base)
    for key, value in override.items():
        if key in immutable_keys:
            continue
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value, immutable_keys=set())
        else:
            result[key] = value
    return result
