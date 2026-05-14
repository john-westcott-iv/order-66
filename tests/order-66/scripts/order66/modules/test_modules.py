"""Tests for individual module classes — validate, build_instruction."""

from order66.engine import PipelineEngine
from order66.modules import MODULE_REGISTRY
from order66.modules.bash import BashModule
from order66.modules.evaluate import EvaluateModule
from order66.modules.message import MessageModule
from order66.modules.prompt_user import PromptUserModule
from order66.modules.skill import SkillModule
from order66.resolver import JinjaResolver


class TestModuleValidation:
    def test_skill_requires_name(self):
        module = SkillModule()
        assert module.validate({}) == ["skill module requires 'name' parameter"]
        assert module.validate({"name": "test"}) == []

    def test_bash_requires_command(self):
        module = BashModule()
        assert module.validate({}) == ["bash module requires 'command' parameter"]
        assert module.validate({"command": "echo hi"}) == []

    def test_evaluate_requires_prompt(self):
        module = EvaluateModule()
        assert module.validate({}) == ["evaluate module requires 'prompt' parameter"]
        assert module.validate({"prompt": "think"}) == []

    def test_prompt_user_requires_message(self):
        module = PromptUserModule()
        assert module.validate({}) == ["prompt_user module requires 'message' parameter"]
        assert module.validate({"message": "confirm?"}) == []

    def test_message_requires_text(self):
        module = MessageModule()
        assert module.validate({}) == ["message module requires 'text' parameter"]
        assert module.validate({"text": "hello"}) == []


class TestModuleRegistry:
    def test_all_modules_registered(self):
        expected = {"skill", "bash", "evaluate", "prompt_user", "message", "allow_restart"}
        assert set(MODULE_REGISTRY.keys()) == expected

    def test_default_targets(self):
        assert MODULE_REGISTRY["skill"].default_target == "orchestrator"
        assert MODULE_REGISTRY["bash"].default_target == "orders"
        assert MODULE_REGISTRY["evaluate"].default_target == "orchestrator"
        assert MODULE_REGISTRY["prompt_user"].default_target == "user"
        assert MODULE_REGISTRY["message"].default_target == "user"
        assert MODULE_REGISTRY["allow_restart"].default_target == "orders"


class TestEvaluateResponseSchema:
    def test_evaluate_appends_response_schema(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "name": "Eval",
                "evaluate": {
                    "prompt": "Check this",
                    "response": {"satisfied": "boolean - is it good", "reason": "string - why"},
                },
                "register": "eval_r",
            }],
        })
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "evaluate"
        assert "Respond with JSON" in instruction["prompt"]
        assert "satisfied" in instruction["prompt"]
        assert "reason" in instruction["prompt"]


class TestPromptUserResponseSchema:
    def test_prompt_user_appends_response_schema(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {},
            "steps": [{
                "name": "Ask",
                "prompt_user": {"message": "Confirm?", "response": {"confirmed": "boolean"}},
                "register": "ask_r",
            }],
        })
        engine = PipelineEngine(path, "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "prompt_user"
        assert "Respond with JSON" in instruction["message"]
        assert "confirmed" in instruction["message"]


class TestBashInternalExecution:
    def test_bash_success(self):
        module = BashModule()
        resolver = JinjaResolver({})
        result = module.execute_internal({}, {"command": "echo '{\"ok\": true}'"}, resolver)
        assert result["status"] == "success"
        assert result["result"]["ok"] is True

    def test_bash_failure(self):
        module = BashModule()
        resolver = JinjaResolver({})
        result = module.execute_internal({}, {"command": "exit 1"}, resolver)
        assert result["status"] == "failure"
