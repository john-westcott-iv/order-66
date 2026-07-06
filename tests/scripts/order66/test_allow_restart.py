"""Tests for allow_restart module in PipelineEngine."""

from conftest import execute_past_setup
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
        execute_past_setup(engine)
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
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {"done": True}})
        output = engine.execute()
        assert output["type"] == "decision"
        resume_setup = engine.execute({"decision": "resume"})
        assert resume_setup["type"] == "setup"
        step_names = [op["subject"] for op in resume_setup["task_ops"]]
        task_ids = {name: str(i + 1) for i, name in enumerate(step_names)}
        output = engine.execute({"status": "success", "task_ids": task_ids})
        assert "resumed" in output["instruction"]
