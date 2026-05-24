"""Tests for block/rescue/always in PipelineEngine."""

from conftest import execute_past_setup
from order66.engine import PipelineEngine


class TestBlockRescueAlways:
    def _block_pipeline(self, pipeline_factory):
        return pipeline_factory({
            "vars": {},
            "steps": [
                {
                    "block": [{"name": "Block step", "skill": {"name": "block-skill"}, "register": "br"}],
                    "rescue": [{"name": "Rescue", "skill": {"name": "rescue-skill"}, "register": "rr"}],
                    "always": [{"name": "Always", "bash": {"command": "echo '{\"cleanup\": true}'"}, "register": "ar"}],
                },
                {"name": "After block", "message": {"text": "done"}},
            ],
        })

    def test_block_success_path(self, pipeline_factory, state_dir):
        path = self._block_pipeline(pipeline_factory)
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "block-skill" in output["instruction"]
        output = engine.execute({"status": "success", "result": {"ok": True}})
        assert "Display this exact message" in output["instruction"]
        assert "done" in output["instruction"]

    def test_block_failure_to_rescue(self, pipeline_factory, state_dir):
        path = self._block_pipeline(pipeline_factory)
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "failure", "error": "crash"})
        assert "rescue-skill" in output["instruction"]

    def test_block_rescue_then_always(self, pipeline_factory, state_dir):
        path = self._block_pipeline(pipeline_factory)
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "failure", "error": "crash"})
        output = engine.execute({"status": "success", "result": {"recovered": True}})
        assert "Display this exact message" in output["instruction"]
        assert "done" in output["instruction"]
        state = engine._load_state()
        assert "ar" in state.variables
