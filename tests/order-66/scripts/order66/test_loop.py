"""Tests for loop execution in PipelineEngine."""

from conftest import execute_past_setup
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
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "Display this exact message" in output["instruction"]
        assert "cloned all" in output["instruction"]
        state = engine._load_state()
        assert "clone_r" in state.variables
