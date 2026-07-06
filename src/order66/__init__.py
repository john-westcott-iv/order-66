"""Order 66 — Data-driven pipeline engine for Claude Code skills."""

from order66.engine import PipelineEngine
from order66.extensions import (
    discover_extension,
    load_extension,
    merge_extension,
    validate_extension,
)
from order66.resolver import JinjaResolver
from order66.state import PipelineState, Position
from order66.utils import CLAUDE_DIR, STATE_DIR, compute_state_hash

__all__ = [
    "PipelineEngine",
    "JinjaResolver",
    "PipelineState",
    "Position",
    "CLAUDE_DIR",
    "STATE_DIR",
    "compute_state_hash",
    "discover_extension",
    "load_extension",
    "merge_extension",
    "validate_extension",
]
