"""Tests for block/rescue/always in PipelineEngine."""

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
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
        assert instruction["skill"] == "block-skill"
        instruction = engine.advance({"status": "success", "result": {"ok": True}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "done"

    def test_block_failure_to_rescue(self, pipeline_factory, state_dir):
        path = self._block_pipeline(pipeline_factory)
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        instruction = engine.advance({"status": "failure", "error": "crash"})
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "rescue-skill"

    def test_block_rescue_then_always(self, pipeline_factory, state_dir):
        path = self._block_pipeline(pipeline_factory)
        engine = PipelineEngine(path, "TEST-1")
        engine.initialize()
        engine.advance({"status": "failure", "error": "crash"})
        instruction = engine.advance({"status": "success", "result": {"recovered": True}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "done"
        state = engine._load_state()
        assert "ar" in state.variables
