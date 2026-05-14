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
        instruction = engine.execute({"status": "success", "result": {"done": True}})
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
        engine = PipelineEngine(path)
        engine.execute()
        engine.execute({"status": "success", "result": {"done": True}})
        # Simulate re-invocation — execute with no result triggers resume prompt
        instruction = engine.execute()
        assert instruction["action"] == "prompt_user"
        # User chooses resume
        instruction = engine.execute({"decision": "resume"})
        assert instruction["action"] == "message"
        assert instruction["text"] == "resumed"
