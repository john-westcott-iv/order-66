"""Tests for engine safety limits."""

from conftest import execute_past_setup
from order66.engine import PipelineEngine


class TestMaxIterations:
    def test_infinite_goto_hits_limit(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "pipeline": {"max_iterations": 5},
            "vars": {},
            "steps": [
                {"name": "Loop", "skill": {"name": "infinite"}, "register": "r"},
                {"name": "Back", "goto": "Loop"},
            ],
        })
        engine = PipelineEngine(path)
        result = {"status": "success", "result": {}}
        output = execute_past_setup(engine)
        for _ in range(10):
            if output["type"] == "error":
                break
            output = engine.execute(result)
        assert output["type"] == "error"
        assert "Safety limit" in output["instruction"]

    def test_normal_pipeline_under_limit(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "pipeline": {"max_iterations": 100},
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "test"}, "register": "r1"},
                {"name": "s2", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert output["type"] == "instruction"
        assert "test" in output["instruction"]
