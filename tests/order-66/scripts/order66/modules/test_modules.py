"""Tests for individual module classes — validate, agent_instructions."""

from conftest import execute_past_setup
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


class TestAgentInstructions:
    def test_skill_orchestrator(self):
        module = SkillModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions({"name": "s1"}, {"name": "my-skill"}, resolver, {"x": 1})
        assert "Invoke skill /my-skill directly" in instr
        assert '"x": 1' in instr

    def test_skill_sub_agent(self):
        module = SkillModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {"name": "s1", "target": "sub_agent"}, {"name": "my-skill"}, resolver, {}
        )
        assert "Spawn an Agent" in instr
        assert "/my-skill" in instr

    def test_evaluate_with_response(self):
        module = EvaluateModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {}, {"prompt": "Check this", "response": {"ok": "boolean"}}, resolver, {}
        )
        assert "Check this" in instr
        assert "Respond with JSON" in instr
        assert "ok" in instr

    def test_prompt_user(self):
        module = PromptUserModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions({}, {"message": "Confirm?"}, resolver, {})
        assert "STOP" in instr
        assert "Confirm?" in instr
        assert "Do NOT answer on the user's behalf" in instr

    def test_message(self):
        module = MessageModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions({}, {"text": "Hello world"}, resolver, {})
        assert "Display this exact message" in instr
        assert "Hello world" in instr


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
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "Respond with JSON" in output["instruction"]
        assert "satisfied" in output["instruction"]
        assert "reason" in output["instruction"]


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
        engine = PipelineEngine(path)
        output = execute_past_setup(engine)
        assert "Respond with JSON" in output["instruction"]
        assert "confirmed" in output["instruction"]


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
