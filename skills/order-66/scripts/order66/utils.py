"""Constants and utility functions for Order 66."""

import re
from pathlib import Path

STATE_DIR = Path.home() / ".config" / "order-66"


def canonicalize_chain_code(raw: str) -> str:
    """Extract a clean identifier from a URL or key string."""
    match = re.search(r"([A-Z]+-\d+)", raw.upper())
    if match:
        return match.group(1)
    return re.sub(r"[^a-zA-Z0-9_-]", "_", raw)
