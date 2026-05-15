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
        engine = PipelineEngine(path)
        engine.execute()
        output = engine.execute({"status": "success", "result": {"done": True}})
        assert "Come back later" in output["instruction"]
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
        engine = PipelineEngine(path)
        engine.execute()
        engine.execute({"status": "success", "result": {"done": True}})
        output = engine.execute()
        assert output["type"] == "decision"
        output = engine.execute({"decision": "resume"})
        assert "resumed" in output["instruction"]
