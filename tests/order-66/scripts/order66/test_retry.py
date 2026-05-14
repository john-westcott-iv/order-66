"""Tests for retry/until logic in PipelineEngine."""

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
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
        assert instruction["skill"] == "flaky"
        instruction = engine.advance({"status": "success", "result": {"success": False}})
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "flaky"

    def test_retry_until_success(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [_retry_step(), {"name": "after", "message": {"text": "passed"}}],
        })
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"success": False}})
        instruction = engine.advance({"status": "success", "result": {"success": True}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "passed"

    def test_retries_exhausted_pauses(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [_retry_step(), {"name": "after", "message": {"text": "passed"}}],
        })
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"success": False}})
        engine.advance({"status": "success", "result": {"success": False}})
        engine.advance({"status": "success", "result": {"success": False}})
        state = engine._load_state()
        assert state.status == "paused"
