"""Pipeline state management for Order 66."""

from dataclasses import asdict, dataclass, field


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

    pipeline_hash: str
    position: dict = field(default_factory=lambda: asdict(Position()))
    variables: dict = field(default_factory=dict)
    block_stack: list = field(default_factory=list)
    retry_counters: dict = field(default_factory=dict)
    history: list = field(default_factory=list)
    iterations: int = 0
    status: str = "running"
    created_at: str = ""
    updated_at: str = ""
    task_ids: dict = field(default_factory=dict)
    needs_task_setup: bool = True
    _pipeline_name: str = ""
    _pipeline_path: str = ""
    _run_vars: dict = field(default_factory=dict)
    _extension_path: str = ""
    _cwd: str = ""

    def get_position(self) -> Position:
        return Position(**self.position)

    def set_position(self, pos: Position) -> None:
        self.position = asdict(pos)
