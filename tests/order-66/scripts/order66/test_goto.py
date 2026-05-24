"""Tests for goto control flow in PipelineEngine."""

from conftest import execute_past_setup
from order66.engine import PipelineEngine


class TestGoto:
    def test_goto_jumps(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {"name": "Target", "skill": {"name": "counter"}, "register": "r"},
                {"name": "Check", "when": "{{ r.value < 3 }}", "goto": "Target"},
                {"name": "After", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "counter" in output["instruction"]
        output = engine.execute({"status": "success", "result": {"value": 1}})
        assert output["type"] == "instruction"
        assert "counter" in output["instruction"]

    def test_goto_skipped_when_false(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {"name": "Target", "skill": {"name": "counter"}, "register": "r"},
                {"name": "Check", "when": "{{ r.value < 3 }}", "goto": "Target"},
                {"name": "After", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {"value": 5}})
        assert "Display this exact message" in output["instruction"]

    def test_goto_invalid_target(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "Bad goto", "goto": "Nonexistent"}],
        })
        engine = PipelineEngine(path)
        setup = engine.execute()
        assert setup["type"] == "setup"
        result = engine.execute({"status": "success", "task_ids": {"Bad goto": "1"}})
        assert result["type"] == "error"
        assert "not found" in result["instruction"]
