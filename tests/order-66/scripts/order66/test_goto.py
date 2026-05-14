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
        instruction = engine.execute()
        assert instruction["skill"] == "counter"
        instruction = engine.execute({"status": "success", "result": {"value": 1}})
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "counter"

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
        instruction = engine.execute({"status": "success", "result": {"value": 5}})
        assert instruction["action"] == "message"

    def test_goto_invalid_target(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "Bad goto", "goto": "Nonexistent"}],
        })
        engine = PipelineEngine(path)
        result = engine.execute()
        assert result["action"] == "error"
        assert "not found" in result["message"]
