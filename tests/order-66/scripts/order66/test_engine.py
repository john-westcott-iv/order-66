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
        engine = PipelineEngine(path, "TEST-1")
        assert len(engine.pipeline["steps"]) == 1

    def test_load_missing_file(self, state_dir):
        with pytest.raises(FileNotFoundError):
            PipelineEngine("/nonexistent.yml", "TEST-1")

    def test_load_invalid_yaml(self, tmp_path, state_dir):
        bad_file = tmp_path / "bad.yml"
        with open(bad_file, "w") as f:
            f.write("just a string")
        with pytest.raises(ValueError, match="must contain a 'steps' key"):
            PipelineEngine(str(bad_file), "TEST-1")


class TestStateManagement:
    def test_init_creates_state(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        assert (state_dir / "TEST-1.state.json").exists()

    def test_init_sets_variables(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {"greeting": "hello"}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        state = engine._load_state()
        assert state.variables["greeting"] == "hello"
        assert state.variables["chain_code"] == "TEST-1"

    def test_init_running_pipeline_errors(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        result = engine.initialize()
        assert result["action"] == "error"
        assert "already in progress" in result["message"]

    def test_status_no_state(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": []})
        engine = PipelineEngine(path, "TEST-1")
        with pytest.raises(FileNotFoundError):
            engine.get_status()

    def test_status_returns_info(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [
            {"name": "s1", "skill": {"name": "t"}},
            {"name": "s2", "message": {"text": "hi"}},
        ]})
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        status = engine.get_status()
        assert status["chain_code"] == "TEST-1"
        assert status["status"] == "running"
        assert status["total_steps"] == 2


class TestLinearExecution:
    def test_first_instruction(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {"greeting": "hello"},
            "steps": [
                {"name": "s1", "skill": {"name": "test-skill"},
                 "vars": {"msg": "{{ greeting }} world"}, "register": "r1"},
            ],
        })
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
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
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        instruction = engine.advance({"status": "success", "result": {"data": 1}})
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
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {}})
        result = engine.advance({"status": "success"})
        assert result["action"] == "complete"

    def test_register_stores_result(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "s1", "skill": {"name": "t"}, "register": "r1"}],
        })
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"mykey": "myval"}})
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
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        instruction = engine.advance({"status": "success", "result": {"enabled": True}})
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
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"enabled": True}})
        instruction = engine.advance({"status": "success", "result": {}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "end"


class TestTargetOverride:
    def test_skill_default_target(self, pipeline_factory, state_dir):
        path = pipeline_factory({"vars": {}, "steps": [{"name": "s1", "skill": {"name": "t"}}]})
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
        assert instruction["target"] == "orchestrator"

    def test_skill_sub_agent_target(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{"name": "s1", "skill": {"name": "heavy"}, "target": "sub_agent"}],
        })
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
        assert instruction["target"] == "sub_agent"
