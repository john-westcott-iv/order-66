"""Constants and utility functions for Order 66."""

import hashlib
import json
import os
import re
from pathlib import Path

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
STATE_DIR = CLAUDE_DIR / "order-66" / "state"


def canonicalize_value(raw: str) -> str:
    """Canonicalize a value — extract JIRA keys from URLs, clean special chars."""
    match = re.search(r"([A-Z]+-\d+)", raw.upper())
    if match:
        return match.group(1)
    return raw


def compute_state_hash(
    pipeline_path: str,
    run_vars: dict,
    merged_pipeline: dict | None = None,
) -> str:
    """Compute a deterministic hash for the state filename.

    Includes pipeline path, run vars, and optionally merged pipeline
    content (when extensions are active). Sorting ensures consistent
    ordering regardless of input order.
    """
    parts = {
        "pipeline": str(Path(pipeline_path).resolve()),
        "vars": run_vars,
    }
    if merged_pipeline is not None:
        parts["merged_content"] = merged_pipeline
    normalized = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]
