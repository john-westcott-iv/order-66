"""Tests for parallel execution in PipelineEngine."""

from conftest import execute_past_setup
from order66.engine import PipelineEngine


class TestParallel:
    def test_parallel_emits_branches(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {
                    "parallel": [
                        {"name": "Branch A", "skill": {"name": "skill-a"}, "register": "ra"},
                        {"name": "Branch B", "skill": {"name": "skill-b"}, "register": "rb"},
                    ],
                },
                {"name": "After", "message": {"text": "parallel done"}},
            ],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert output["type"] == "instruction"
        assert "concurrently" in output["instruction"]
        assert "skill-a" in output["instruction"]
        assert "skill-b" in output["instruction"]
