"""Tests for goto control flow in PipelineEngine."""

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
        output = engine.execute()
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
        engine.execute()
        output = engine.execute({"status": "success", "result": {"value": 5}})
        assert "Display this exact message" in output["instruction"]

    def test_goto_invalid_target(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "Bad goto", "goto": "Nonexistent"}],
        })
        engine = PipelineEngine(path)
        result = engine.execute()
        assert result["type"] == "error"
        assert "not found" in result["instruction"]
