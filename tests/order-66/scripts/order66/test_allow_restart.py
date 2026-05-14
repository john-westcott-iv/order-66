"""Tests for allow_restart module in PipelineEngine."""

from order66.engine import PipelineEngine


class TestAllowRestart:
    def test_allow_restart_saves_and_exits(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {"name": "Work", "skill": {"name": "work"}, "register": "wr"},
                {"name": "Wait", "allow_restart": {"message": "Come back later"}},
                {"name": "After", "message": {"text": "resumed"}},
            ],
        })
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        instruction = engine.advance({"status": "success", "result": {"done": True}})
        assert instruction["action"] == "allow_restart"
        assert "Come back later" in instruction["message"]
        state = engine._load_state()
        assert state.status == "awaiting_restart"

    def test_resume_after_restart(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {"name": "Work", "skill": {"name": "work"}, "register": "wr"},
                {"name": "Wait", "allow_restart": {"message": "Come back later"}},
                {"name": "After", "message": {"text": "resumed"}},
            ],
        })
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"done": True}})
        instruction = engine.advance(None)
        assert instruction["action"] == "message"
        assert instruction["text"] == "resumed"
