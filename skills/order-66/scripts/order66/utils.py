"""Constants and utility functions for Order 66."""

import hashlib
import json
import re
from pathlib import Path

STATE_DIR = Path.home() / ".config" / "order-66"


def canonicalize_value(raw: str) -> str:
    """Canonicalize a value — extract JIRA keys from URLs, clean special chars."""
    match = re.search(r"([A-Z]+-\d+)", raw.upper())
    if match:
        return match.group(1)
    return raw


def compute_state_hash(pipeline_path: str, run_vars: dict) -> str:
    """Compute a deterministic hash for the state filename.

    Includes pipeline path and all run vars. Sorting ensures
    consistent ordering regardless of input order.
    """
    parts = {
        "pipeline": str(Path(pipeline_path).resolve()),
        "vars": run_vars,
    }
    normalized = json.dumps(parts, sort_keys=True)
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]
