"""Tests for order66.engine — PipelineEngine core functionality."""

import pytest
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
        instruction = engine.execute()
        assert instruction["action"] == "skill"

    def test_complete_run_restarts(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "message": {"text": "hi"}}]})
        engine = PipelineEngine(path)
        engine.execute()
        result = engine.execute({"status": "success"})
        assert result["action"] == "complete"
        instruction = engine.execute()
        assert instruction["action"] == "message"
        assert "_notice" in instruction

    def test_incomplete_run_prompts(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [
            {"name": "s1", "skill": {"name": "t"}},
            {"name": "s2", "message": {"text": "hi"}},
        ]})
        engine = PipelineEngine(path)
        engine.execute()
        instruction = engine.execute()
        assert instruction["action"] == "prompt_user"
        assert "Resume or start over" in instruction["message"]

    def test_incomplete_resume(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [
            {"name": "s1", "skill": {"name": "t"}},
            {"name": "s2", "message": {"text": "done"}},
        ]})
        engine = PipelineEngine(path)
        engine.execute()
        engine.execute({"decision": "resume"})
        instruction = engine.execute({"status": "success", "result": {}})
        assert instruction["action"] == "message"

    def test_incomplete_restart(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [
            {"name": "s1", "skill": {"name": "first"}},
            {"name": "s2", "skill": {"name": "second"}},
        ]})
        engine = PipelineEngine(path)
        engine.execute()
        engine.execute({"status": "success", "result": {}})
        instruction = engine.execute({"decision": "restart"})
        assert instruction["skill"] == "first"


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
        instruction = engine.execute()
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "test-skill"
        assert instruction["vars"]["msg"] == "hello world"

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
        engine.execute()
        instruction = engine.execute({"status": "success", "result": {"data": 1}})
        assert instruction["action"] == "message"
        assert "True" in instruction["text"]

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
        engine.execute()
        engine.execute({"status": "success", "result": {}})
        result = engine.execute({"status": "success"})
        assert result["action"] == "complete"

    def test_register_stores_result(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "s1", "skill": {"name": "t"}, "register": "r1"}],
        })
        engine = PipelineEngine(path)
        engine.execute()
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
        engine.execute()
        instruction = engine.execute({"status": "success", "result": {"enabled": True}})
        assert instruction["skill"] == "true-skill"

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
        engine.execute()
        engine.execute({"status": "success", "result": {"enabled": True}})
        instruction = engine.execute({"status": "success", "result": {}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "end"


class TestTargetOverride:
    def test_skill_default_target(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path)
        instruction = engine.execute()
        assert instruction["target"] == "orchestrator"

    def test_skill_sub_agent_target(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "s1", "skill": {"name": "heavy"}, "target": "sub_agent"}],
        })
        engine = PipelineEngine(path)
        instruction = engine.execute()
        assert instruction["target"] == "sub_agent"
