"""Tests for negotiations module — engine integration."""

from conftest import execute_past_setup
from order66.engine import PipelineEngine


class TestNegotiationsEmission:
    def test_negotiations_emits_negotiations_type(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {
                    "system": "You are a deployment advisor.",
                    "goal": "User has chosen a strategy.",
                },
            }],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert output["type"] == "negotiations"

    def test_negotiations_instruction_contains_system(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {
                    "system": "You are a deployment advisor.",
                    "goal": "User has chosen a strategy.",
                },
            }],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "deployment advisor" in output["instruction"]

    def test_negotiations_instruction_contains_goal(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {
                    "system": "advisor",
                    "goal": "User has chosen a deployment strategy.",
                },
            }],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "chosen a deployment strategy" in output["instruction"]

    def test_negotiations_instruction_contains_response_schema(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {
                    "system": "advisor",
                    "goal": "decide",
                    "response": {"strategy": "string", "env": "string"},
                },
            }],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "strategy" in output["instruction"]
        assert "env" in output["instruction"]

    def test_negotiations_with_jinja_resolution(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {"role": "security expert"},
            "steps": [{
                "name": "discuss",
                "negotiations": {
                    "system": "You are a {{ role }}.",
                    "goal": "done",
                },
            }],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "security expert" in output["instruction"]


class TestNegotiationsAdvance:
    def test_result_advances_pipeline(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {
                    "name": "discuss",
                    "negotiations": {"system": "advisor", "goal": "decide"},
                    "register": "plan",
                },
                {"name": "done", "message": {"text": "finished"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {"strategy": "blue-green"}})
        assert "Display this exact message" in output["instruction"]
        assert "finished" in output["instruction"]

    def test_register_stores_result(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {"system": "advisor", "goal": "decide"},
                "register": "plan",
            }],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {"strategy": "canary"}})
        state = engine._load_state()
        assert state.variables["plan"]["strategy"] == "canary"

    def test_negotiations_then_complete(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {"system": "advisor", "goal": "decide"},
            }],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {}})
        assert output["type"] == "complete"

    def test_negotiations_followed_by_skill(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [
                {
                    "name": "discuss",
                    "negotiations": {"system": "advisor", "goal": "decide"},
                    "register": "plan",
                },
                {"name": "deploy", "skill": {"name": "deploy-it"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {"target": "prod"}})
        assert output["type"] == "instruction"
        assert "Invoke skill /deploy-it" in output["instruction"]


class TestNegotiationsInBlock:
    def test_negotiations_inside_block(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "block": [{
                    "name": "discuss",
                    "negotiations": {"system": "advisor", "goal": "decide"},
                }],
            }],
        })
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert output["type"] == "negotiations"
        assert "advisor" in output["instruction"]

    def test_negotiations_in_block_advances(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "block": [
                    {
                        "name": "discuss",
                        "negotiations": {"system": "advisor", "goal": "decide"},
                    },
                    {"name": "done", "message": {"text": "block done"}},
                ],
            }],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {}})
        assert "block done" in output["instruction"]
