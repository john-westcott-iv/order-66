"""Tests for retry/until logic in PipelineEngine."""

from conftest import execute_past_setup
from order66.engine import PipelineEngine


def _retry_step(on_exhausted="pause_for_user"):
    return {
        "name": "retry", "skill": {"name": "flaky"}, "register": "r",
        "retries": 3, "until": "{{ r.success }}",
        "on_retries_exhausted": on_exhausted,
    }


class TestRetryUntil:
    def test_retry_on_failure(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [_retry_step(), {"name": "after", "message": {"text": "passed"}}],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "flaky" in output["instruction"]
        output = engine.execute({"status": "success", "result": {"success": False}})
        assert output["type"] == "instruction"
        assert "flaky" in output["instruction"]

    def test_retry_until_success(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [_retry_step(), {"name": "after", "message": {"text": "passed"}}],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {"success": False}})
        output = engine.execute({"status": "success", "result": {"success": True}})
        assert "Display this exact message" in output["instruction"]
        assert "passed" in output["instruction"]

    def test_retries_exhausted_pauses(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [_retry_step(), {"name": "after", "message": {"text": "passed"}}],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {"success": False}})
        engine.execute({"status": "success", "result": {"success": False}})
        engine.execute({"status": "success", "result": {"success": False}})
        state = engine._load_state()
        assert state.status == "paused"
