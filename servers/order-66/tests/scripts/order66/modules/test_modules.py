"""Tests for individual module classes — validate, agent_instructions."""

from conftest import execute_past_setup
from order66.engine import PipelineEngine
from order66.modules import MODULE_REGISTRY
from order66.modules.bash import BashModule
from order66.modules.evaluate import EvaluateModule
from order66.modules.mcp_tool import McpToolModule
from order66.modules.message import MessageModule
from order66.modules.prompt_user import PromptUserModule
from order66.modules.negotiations import NegotiationsModule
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
        expected = {"skill", "bash", "evaluate", "prompt_user", "message", "allow_restart", "mcp_tool", "negotiations"}
        assert set(MODULE_REGISTRY.keys()) == expected

    def test_default_targets(self):
        assert MODULE_REGISTRY["skill"].default_target == "orchestrator"
        assert MODULE_REGISTRY["bash"].default_target == "orders"
        assert MODULE_REGISTRY["evaluate"].default_target == "orchestrator"
        assert MODULE_REGISTRY["prompt_user"].default_target == "user"
        assert MODULE_REGISTRY["message"].default_target == "user"
        assert MODULE_REGISTRY["allow_restart"].default_target == "orders"
        assert MODULE_REGISTRY["negotiations"].default_target == "user"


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


class TestMcpToolModule:
    def test_validation(self):
        module = McpToolModule()
        assert module.validate({}) == [
            "mcp_tool module requires 'server' parameter",
            "mcp_tool module requires 'tool' parameter",
        ]
        assert module.validate({"server": "order-66", "tool": "get_schema"}) == []

    def test_default_target(self):
        assert MODULE_REGISTRY["mcp_tool"].default_target == "orchestrator"

    def test_basic_instructions(self):
        module = McpToolModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {"name": "s1"}, {"server": "order-66", "tool": "get_schema"}, resolver, {}
        )
        assert "mcp__order-66__get_schema" in instr
        assert "Return the tool's output" in instr

    def test_instructions_with_args(self):
        module = McpToolModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {"name": "s1"},
            {"server": "order-66", "tool": "validate_pipeline", "args": {"pipeline_path": "/tmp/test.yml", "strict": "true"}},
            resolver, {},
        )
        assert "mcp__order-66__validate_pipeline" in instr
        assert "pipeline_path" in instr
        assert "/tmp/test.yml" in instr
        assert "strict" in instr

    def test_instructions_with_response(self):
        module = McpToolModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {"name": "s1"},
            {"server": "order-66", "tool": "get_schema", "response": {"modules": "object - module defs"}},
            resolver, {},
        )
        assert "Respond with JSON" in instr
        assert "modules" in instr

    def test_template_resolution(self):
        module = McpToolModule()
        resolver = JinjaResolver({"my_server": "custom-srv", "my_tool": "do_stuff"})
        instr = module.agent_instructions(
            {"name": "s1"}, {"server": "{{ my_server }}", "tool": "{{ my_tool }}"}, resolver, {}
        )
        assert "mcp__custom-srv__do_stuff" in instr


class TestNegotiationsValidation:
    def test_requires_system_and_goal(self):
        module = NegotiationsModule()
        errors = module.validate({})
        assert any("system" in e for e in errors)
        assert any("goal" in e for e in errors)

    def test_requires_goal(self):
        module = NegotiationsModule()
        errors = module.validate({"system": "advisor"})
        assert any("goal" in e for e in errors)
        assert not any("system" in e for e in errors)

    def test_valid_minimal(self):
        module = NegotiationsModule()
        assert module.validate({"system": "advisor", "goal": "decide"}) == []

    def test_valid_full(self):
        module = NegotiationsModule()
        errors = module.validate({
            "system": "advisor",
            "goal": "decide",
            "response": {"strategy": "string"},
            "max_turns": 10,
            "decay": False,
        })
        assert errors == []

    def test_invalid_max_turns_string(self):
        module = NegotiationsModule()
        errors = module.validate({"system": "x", "goal": "y", "max_turns": "abc"})
        assert any("max_turns" in e for e in errors)

    def test_invalid_max_turns_negative(self):
        module = NegotiationsModule()
        errors = module.validate({"system": "x", "goal": "y", "max_turns": -5})
        assert any("negative" in e for e in errors)

    def test_max_turns_false_disables(self):
        module = NegotiationsModule()
        errors = module.validate({"system": "x", "goal": "y", "max_turns": False})
        assert errors == []

    def test_max_turns_zero_disables(self):
        module = NegotiationsModule()
        errors = module.validate({"system": "x", "goal": "y", "max_turns": 0})
        assert errors == []

    def test_max_turns_true_invalid(self):
        module = NegotiationsModule()
        errors = module.validate({"system": "x", "goal": "y", "max_turns": True})
        assert any("max_turns" in e for e in errors)

    def test_invalid_decay(self):
        module = NegotiationsModule()
        errors = module.validate({"system": "x", "goal": "y", "decay": "yes"})
        assert any("decay" in e for e in errors)

    def test_invalid_response(self):
        module = NegotiationsModule()
        errors = module.validate({"system": "x", "goal": "y", "response": "not a dict"})
        assert any("response" in e for e in errors)


class TestNegotiationsInstructions:
    def test_contains_system(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {}, {"system": "You are a security expert.", "goal": "done"}, resolver, {}
        )
        assert "security expert" in instr

    def test_contains_goal(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {}, {"system": "advisor", "goal": "User has confirmed the deployment plan."}, resolver, {}
        )
        assert "confirmed the deployment plan" in instr

    def test_contains_exit_conditions(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {}, {"system": "advisor", "goal": "decide"}, resolver, {}
        )
        assert "EXIT CONDITIONS" in instr
        assert "user confirms" in instr.lower() or "confirmation" in instr.lower()

    def test_contains_negotiations_marker(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {}, {"system": "advisor", "goal": "decide"}, resolver, {}
        )
        assert "NEGOTIATIONS" in instr

    def test_contains_response_schema(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {},
            {"system": "advisor", "goal": "decide", "response": {"strategy": "string", "env": "string"}},
            resolver, {},
        )
        assert "strategy" in instr
        assert "env" in instr
        assert "Respond with JSON" in instr

    def test_no_response_schema(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {}, {"system": "advisor", "goal": "decide"}, resolver, {}
        )
        assert "Respond with JSON" not in instr

    def test_jinja_resolution(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({"role": "architect"})
        instr = module.agent_instructions(
            {}, {"system": "You are a {{ role }}.", "goal": "done"}, resolver, {}
        )
        assert "architect" in instr

    def test_disabled_check_ins(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {}, {"system": "advisor", "goal": "decide", "max_turns": 0}, resolver, {}
        )
        assert "No periodic check-ins" in instr

    def test_check_in_schedule_present(self):
        module = NegotiationsModule()
        resolver = JinjaResolver({})
        instr = module.agent_instructions(
            {}, {"system": "advisor", "goal": "decide", "max_turns": 10}, resolver, {}
        )
        assert "CHECK-IN SCHEDULE" in instr
