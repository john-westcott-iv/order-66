"""Tests for order66.engine — PipelineEngine core functionality."""

import pytest
from conftest import execute_past_setup
from order66.engine import PipelineEngine


class TestPipelineLoading:
    def test_load_valid(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "pipeline": {"name": "Test"},
            "vars": {"x": 1},
            "steps": [{"name": "s1", "skill": {"name": "test"}}],
        })
        engine = PipelineEngine(path)
        assert len(engine.pipeline["steps"]) == 1

    def test_load_missing_file(self, state_dir):
        with pytest.raises(FileNotFoundError):
            PipelineEngine("/nonexistent.yml")

    def test_load_invalid_yaml(self, tmp_path, state_dir):
        bad_file = tmp_path / "bad.yml"
        with open(bad_file, "w") as f:
            f.write("just a string")
        with pytest.raises(ValueError, match="must contain a 'steps' key"):
            PipelineEngine(str(bad_file))


class TestStateManagement:
    def test_execute_creates_state(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path)
        engine.execute()
        assert any(state_dir.glob("*.state.json"))

    def test_run_vars_injected(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {"x": 1}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path, run_vars={"jira_key": "AAP-123"})
        engine.execute()
        state = engine._load_state()
        assert state.variables["jira_key"] == "AAP-123"
        assert state.variables["x"] == 1

    def test_status_no_state(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": []})
        engine = PipelineEngine(path)
        with pytest.raises(FileNotFoundError):
            engine.get_status()

    def test_status_returns_info(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [
            {"name": "s1", "skill": {"name": "t"}},
            {"name": "s2", "message": {"text": "hi"}},
        ]})
        engine = PipelineEngine(path)
        engine.execute()
        status = engine.get_status()
        assert status["status"] == "running"
        assert status["total_steps"] == 2


class TestAutoDetect:
    def test_new_run_inits(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert output["type"] == "instruction"
        assert "Invoke skill /t" in output["instruction"]

    def test_complete_run_restarts(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "message": {"text": "hi"}}]})
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        result = engine.execute({"status": "success"})
        assert result["type"] == "complete"
        output = engine.execute()
        assert output["type"] == "setup"
        assert "_notice" in output

    def test_incomplete_run_prompts(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [
            {"name": "s1", "skill": {"name": "t"}},
            {"name": "s2", "message": {"text": "hi"}},
        ]})
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute()
        assert output["type"] == "decision"
        assert "Resume or start over" in output["instruction"]

    def test_incomplete_resume(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [
            {"name": "s1", "skill": {"name": "t"}},
            {"name": "s2", "message": {"text": "done"}},
        ]})
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        resume_setup = engine.execute({"decision": "resume"})
        assert resume_setup["type"] == "setup"
        output = execute_past_setup(engine, [op["subject"] for op in resume_setup["task_ops"]])
        output = engine.execute({"status": "success", "result": {}})
        assert "Display this exact message" in output["instruction"]

    def test_incomplete_restart(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [
            {"name": "s1", "skill": {"name": "first"}},
            {"name": "s2", "skill": {"name": "second"}},
        ]})
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {}})
        restart_setup = engine.execute({"decision": "restart"})
        assert restart_setup["type"] == "setup"
        output = execute_past_setup(engine, [op["subject"] for op in restart_setup["task_ops"]])
        assert "Invoke skill /first" in output["instruction"]


class TestLinearExecution:
    def test_first_instruction(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {"greeting": "hello"},
            "steps": [
                {"name": "s1", "skill": {"name": "test-skill"},
                 "vars": {"msg": "{{ greeting }} world"}, "register": "r1"},
            ],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "Invoke skill /test-skill" in output["instruction"]
        assert "hello world" in output["instruction"]

    def test_internal_bash_skipped(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "t"}, "register": "r1"},
                {"name": "s2", "bash": {"command": "echo '{\"ok\": true}'"}, "register": "bash_r"},
                {"name": "s3", "message": {"text": "Done: {{ bash_r.ok }}"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {"data": 1}})
        assert "Display this exact message" in output["instruction"]
        assert "True" in output["instruction"]

    def test_complete_pipeline(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "t"}, "register": "r1"},
                {"name": "s2", "bash": {"command": "echo '{\"ok\": true}'"}, "register": "r2"},
                {"name": "s3", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {}})
        result = engine.execute({"status": "success"})
        assert result["type"] == "complete"

    def test_register_stores_result(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "s1", "skill": {"name": "t"}, "register": "r1"}],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {"mykey": "myval"}})
        state = engine._load_state()
        assert state.variables["r1"]["mykey"] == "myval"


class TestWhenConditionals:
    def test_when_true(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "always"}, "register": "r1"},
                {"name": "s2", "skill": {"name": "true-skill"}, "when": "{{ r1.enabled }}"},
                {"name": "s3", "message": {"text": "end"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {"enabled": True}})
        assert "Invoke skill /true-skill" in output["instruction"]

    def test_when_false_skipped(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "always"}, "register": "r1"},
                {"name": "s2", "skill": {"name": "true-skill"}, "when": "{{ r1.enabled }}"},
                {"name": "s3", "skill": {"name": "false-skill"}, "when": "{{ false }}"},
                {"name": "s4", "message": {"text": "end"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {"enabled": True}})
        output = engine.execute({"status": "success", "result": {}})
        assert "Display this exact message" in output["instruction"]
        assert "end" in output["instruction"]


class TestTargetOverride:
    def test_skill_default_orchestrator(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "Invoke skill /t directly" in output["instruction"]

    def test_skill_sub_agent(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "s1", "skill": {"name": "heavy"}, "target": "sub_agent"}],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "Spawn an Agent" in output["instruction"]
        assert "/heavy" in output["instruction"]
