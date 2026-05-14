"""Tests for loop execution in PipelineEngine."""

from order66.engine import PipelineEngine


class TestLoop:
    def test_loop_iterates_internal_bash(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {"repos": ["ansible/jewel", "ansible/dab"]},
            "steps": [
                {"name": "Clone", "bash": {"command": "echo '{\"cloned\": \"{{ item }}\"}'"},
                 "loop": "{{ repos }}", "register": "clone_r"},
                {"name": "After", "message": {"text": "cloned all"}},
            ],
        })
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "message"
        assert instruction["text"] == "cloned all"
        state = engine._load_state()
        assert "clone_r" in state.variables
