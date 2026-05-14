"""Tests for parallel execution in PipelineEngine."""

from order66.engine import PipelineEngine


class TestParallel:
    def test_parallel_emits_branches(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {
                    "parallel": [
                        {"name": "Branch A", "skill": {"name": "skill-a"}, "register": "ra"},
                        {"name": "Branch B", "skill": {"name": "skill-b"}, "register": "rb"},
                    ],
                },
                {"name": "After", "message": {"text": "parallel done"}},
            ],
        })
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "parallel"
        assert len(instruction["branches"]) == 2
        assert instruction["branches"][0]["skill"] == "skill-a"
        assert instruction["branches"][1]["skill"] == "skill-b"
