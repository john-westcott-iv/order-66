"""Unit tests for Order 66 pipeline engine (parse_orders.py)."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / ".claude" / "skills" / "order-66" / "scripts"))

import parse_orders  # noqa: I001, E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def state_dir(tmp_path):
    """Override STATE_DIR to use a temp directory."""
    with patch.object(parse_orders, "STATE_DIR", tmp_path):
        yield tmp_path


@pytest.fixture()
def simple_pipeline(tmp_path):
    """Create a simple pipeline YAML file."""
    pipeline = {
        "pipeline": {"name": "Test Pipeline"},
        "vars": {"greeting": "hello", "target_repo": "ansible/jewel"},
        "steps": [
            {
                "name": "First step",
                "skill": {"name": "test-skill"},
                "vars": {"msg": "{{ greeting }} world"},
                "register": "step1_result",
            },
            {
                "name": "Second step",
                "bash": {"command": "echo '{\"ok\": true}'"},
                "register": "bash_result",
            },
            {
                "name": "Third step",
                "message": {"text": "Done: {{ bash_result.ok }}"},
            },
        ],
    }
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(pipeline, f)
    return str(path)


@pytest.fixture()
def conditional_pipeline(tmp_path):
    """Pipeline with when conditions."""
    pipeline = {
        "vars": {},
        "steps": [
            {
                "name": "Always runs",
                "skill": {"name": "always-skill"},
                "register": "always_result",
            },
            {
                "name": "Conditional true",
                "skill": {"name": "true-skill"},
                "when": "{{ always_result.enabled }}",
                "register": "true_result",
            },
            {
                "name": "Conditional false",
                "skill": {"name": "false-skill"},
                "when": "{{ false }}",
                "register": "false_result",
            },
            {
                "name": "Final step",
                "message": {"text": "end"},
            },
        ],
    }
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(pipeline, f)
    return str(path)


@pytest.fixture()
def retry_pipeline(tmp_path):
    """Pipeline with retry/until logic."""
    pipeline = {
        "vars": {},
        "steps": [
            {
                "name": "Retry step",
                "skill": {"name": "flaky-skill"},
                "register": "flaky_result",
                "retries": 3,
                "until": "{{ flaky_result.success }}",
                "on_retries_exhausted": "pause_for_user",
            },
            {
                "name": "After retry",
                "message": {"text": "passed"},
            },
        ],
    }
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(pipeline, f)
    return str(path)


@pytest.fixture()
def goto_pipeline(tmp_path):
    """Pipeline with goto."""
    pipeline = {
        "vars": {"counter": 0},
        "steps": [
            {
                "name": "Target step",
                "skill": {"name": "counter-skill"},
                "register": "counter_result",
            },
            {
                "name": "Check and goto",
                "when": "{{ counter_result.value < 3 }}",
                "goto": "Target step",
            },
            {
                "name": "After loop",
                "message": {"text": "done looping"},
            },
        ],
    }
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(pipeline, f)
    return str(path)


@pytest.fixture()
def block_pipeline(tmp_path):
    """Pipeline with block/rescue/always."""
    pipeline = {
        "vars": {},
        "steps": [
            {
                "block": [
                    {
                        "name": "Block step 1",
                        "skill": {"name": "block-skill"},
                        "register": "block_result",
                    },
                ],
                "rescue": [
                    {
                        "name": "Rescue step",
                        "skill": {"name": "rescue-skill"},
                        "register": "rescue_result",
                    },
                ],
                "always": [
                    {
                        "name": "Always step",
                        "bash": {"command": "echo '{\"cleanup\": true}'"},
                        "register": "always_result",
                    },
                ],
            },
            {
                "name": "After block",
                "message": {"text": "block complete"},
            },
        ],
    }
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(pipeline, f)
    return str(path)


@pytest.fixture()
def loop_pipeline(tmp_path):
    """Pipeline with loop."""
    pipeline = {
        "vars": {"repos": ["ansible/jewel", "ansible/dab"]},
        "steps": [
            {
                "name": "Clone repos",
                "bash": {"command": "echo '{\"cloned\": \"{{ item }}\"}'"},
                "loop": "{{ repos }}",
                "register": "clone_results",
            },
            {
                "name": "After loop",
                "message": {"text": "cloned all"},
            },
        ],
    }
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(pipeline, f)
    return str(path)


@pytest.fixture()
def parallel_pipeline(tmp_path):
    """Pipeline with parallel steps."""
    pipeline = {
        "vars": {},
        "steps": [
            {
                "parallel": [
                    {
                        "name": "Branch A",
                        "skill": {"name": "skill-a"},
                        "register": "result_a",
                    },
                    {
                        "name": "Branch B",
                        "skill": {"name": "skill-b"},
                        "register": "result_b",
                    },
                ],
            },
            {
                "name": "After parallel",
                "message": {"text": "parallel done"},
            },
        ],
    }
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(pipeline, f)
    return str(path)


# ---------------------------------------------------------------------------
# Chain Code Canonicalization
# ---------------------------------------------------------------------------

class TestChainCode:
    def test_jira_key(self):
        assert parse_orders.canonicalize_chain_code("AAP-12345") == "AAP-12345"

    def test_jira_url(self):
        result = parse_orders.canonicalize_chain_code(
            "https://issues.redhat.com/browse/AAP-12345"
        )
        assert result == "AAP-12345"

    def test_anstrat_key(self):
        assert parse_orders.canonicalize_chain_code("ANSTRAT-1568") == "ANSTRAT-1568"

    def test_lowercase(self):
        assert parse_orders.canonicalize_chain_code("aap-999") == "AAP-999"

    def test_arbitrary_string(self):
        result = parse_orders.canonicalize_chain_code("my custom id!")
        assert "!" not in result


# ---------------------------------------------------------------------------
# Pipeline Loading
# ---------------------------------------------------------------------------

class TestPipelineLoading:
    def test_load_valid(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        assert "steps" in engine.pipeline
        assert len(engine.pipeline["steps"]) == 3

    def test_load_missing_file(self, state_dir):
        with pytest.raises(FileNotFoundError):
            parse_orders.PipelineEngine("/nonexistent.yml", "TEST-1")

    def test_load_invalid_yaml(self, tmp_path, state_dir):
        bad_file = tmp_path / "bad.yml"
        with open(bad_file, "w") as f:
            f.write("just a string")
        with pytest.raises(ValueError, match="must contain a 'steps' key"):
            parse_orders.PipelineEngine(str(bad_file), "TEST-1")


# ---------------------------------------------------------------------------
# State Management
# ---------------------------------------------------------------------------

class TestStateManagement:
    def test_init_creates_state(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        engine.initialize()
        assert (state_dir / "TEST-1.state.json").exists()

    def test_init_sets_variables(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        engine.initialize()
        state = engine._load_state()
        assert state.variables["greeting"] == "hello"
        assert state.variables["chain_code"] == "TEST-1"

    def test_init_running_pipeline_errors(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        engine.initialize()
        result = engine.initialize()
        assert result["action"] == "error"
        assert "already in progress" in result["message"]

    def test_status_no_state(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        with pytest.raises(FileNotFoundError):
            engine.get_status()

    def test_status_returns_info(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        engine.initialize()
        status = engine.get_status()
        assert status["chain_code"] == "TEST-1"
        assert status["status"] == "running"
        assert status["total_steps"] == 3


# ---------------------------------------------------------------------------
# Jinja2 Resolution
# ---------------------------------------------------------------------------

class TestJinjaResolver:
    def test_simple_variable(self):
        resolver = parse_orders.JinjaResolver({"name": "world"})
        assert resolver.resolve("{{ name }}") == "world"

    def test_no_template(self):
        resolver = parse_orders.JinjaResolver({})
        assert resolver.resolve("plain string") == "plain string"

    def test_nested_dict(self):
        resolver = parse_orders.JinjaResolver({"x": "1"})
        result = resolver.resolve({"key": "{{ x }}", "static": "ok"})
        assert result == {"key": 1, "static": "ok"}

    def test_list_resolution(self):
        resolver = parse_orders.JinjaResolver({"x": "a"})
        result = resolver.resolve(["{{ x }}", "b"])
        assert result == ["a", "b"]

    def test_json_parse(self):
        resolver = parse_orders.JinjaResolver({"x": "true"})
        result = resolver.resolve("{{ x }}")
        assert result is True

    def test_condition_true(self):
        resolver = parse_orders.JinjaResolver({"x": True})
        assert resolver.evaluate_condition("{{ x }}") is True

    def test_condition_false(self):
        resolver = parse_orders.JinjaResolver({"x": False})
        assert resolver.evaluate_condition("{{ x }}") is False

    def test_condition_expression(self):
        resolver = parse_orders.JinjaResolver({"x": 5})
        assert resolver.evaluate_condition("{{ x > 3 }}") is True
        assert resolver.evaluate_condition("{{ x > 10 }}") is False

    def test_undefined_returns_false(self):
        resolver = parse_orders.JinjaResolver({})
        assert resolver.evaluate_condition("{{ undefined_var }}") is False

    def test_filter_default(self):
        resolver = parse_orders.JinjaResolver({})
        result = resolver.resolve("{{ missing | default('fallback') }}")
        assert result == "fallback"


# ---------------------------------------------------------------------------
# Linear Step Execution
# ---------------------------------------------------------------------------

class TestLinearExecution:
    def test_first_instruction(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "test-skill"
        assert instruction["vars"]["msg"] == "hello world"

    def test_internal_bash_skipped(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        engine.initialize()
        instruction = engine.advance({"status": "success", "result": {"data": 1}})
        assert instruction["action"] == "message"
        assert "True" in instruction["text"]

    def test_complete_pipeline(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"data": 1}})
        result = engine.advance({"status": "success"})
        assert result["action"] == "complete"

    def test_register_stores_result(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"mykey": "myval"}})
        state = engine._load_state()
        assert state.variables["step1_result"]["mykey"] == "myval"


# ---------------------------------------------------------------------------
# When Conditionals
# ---------------------------------------------------------------------------

class TestWhenConditionals:
    def test_when_true(self, conditional_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(conditional_pipeline, "TEST-1")
        engine.initialize()
        instruction = engine.advance({"status": "success", "result": {"enabled": True}})
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "true-skill"

    def test_when_false_skipped(self, conditional_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(conditional_pipeline, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"enabled": True}})
        instruction = engine.advance({"status": "success", "result": {}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "end"


# ---------------------------------------------------------------------------
# Retry / Until
# ---------------------------------------------------------------------------

class TestRetryUntil:
    def test_retry_on_failure(self, retry_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(retry_pipeline, "TEST-1")
        instruction = engine.initialize()
        assert instruction["skill"] == "flaky-skill"

        instruction = engine.advance({"status": "success", "result": {"success": False}})
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "flaky-skill"

    def test_retry_until_success(self, retry_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(retry_pipeline, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"success": False}})
        instruction = engine.advance({"status": "success", "result": {"success": True}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "passed"

    def test_retries_exhausted_pauses(self, retry_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(retry_pipeline, "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"success": False}})
        engine.advance({"status": "success", "result": {"success": False}})
        engine.advance({"status": "success", "result": {"success": False}})
        state = engine._load_state()
        assert state.status == "paused"


# ---------------------------------------------------------------------------
# Goto
# ---------------------------------------------------------------------------

class TestGoto:
    def test_goto_jumps(self, goto_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(goto_pipeline, "TEST-1")
        instruction = engine.initialize()
        assert instruction["skill"] == "counter-skill"

        instruction = engine.advance({"status": "success", "result": {"value": 1}})
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "counter-skill"

    def test_goto_skipped_when_false(self, goto_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(goto_pipeline, "TEST-1")
        engine.initialize()
        instruction = engine.advance({"status": "success", "result": {"value": 5}})
        assert instruction["action"] == "message"

    def test_goto_invalid_target(self, tmp_path, state_dir):
        pipeline = {
            "vars": {},
            "steps": [{"name": "Bad goto", "goto": "Nonexistent step"}],
        }
        path = tmp_path / "pipeline.yml"
        with open(path, "w") as f:
            yaml.dump(pipeline, f)
        engine = parse_orders.PipelineEngine(str(path), "TEST-1")
        result = engine.initialize()
        assert result["action"] == "error"
        assert "not found" in result["message"]


# ---------------------------------------------------------------------------
# Block / Rescue / Always
# ---------------------------------------------------------------------------

class TestBlockRescueAlways:
    def test_block_success_path(self, block_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(block_pipeline, "TEST-1")
        instruction = engine.initialize()
        assert instruction["skill"] == "block-skill"

        instruction = engine.advance({"status": "success", "result": {"ok": True}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "block complete"

    def test_block_failure_to_rescue(self, block_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(block_pipeline, "TEST-1")
        engine.initialize()

        instruction = engine.advance({"status": "failure", "error": "crash"})
        assert instruction["action"] == "skill"
        assert instruction["skill"] == "rescue-skill"

    def test_block_rescue_then_always(self, block_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(block_pipeline, "TEST-1")
        engine.initialize()
        engine.advance({"status": "failure", "error": "crash"})
        instruction = engine.advance({"status": "success", "result": {"recovered": True}})
        assert instruction["action"] == "message"
        assert instruction["text"] == "block complete"

        state = engine._load_state()
        assert "always_result" in state.variables


# ---------------------------------------------------------------------------
# Loop
# ---------------------------------------------------------------------------

class TestLoop:
    def test_loop_iterates(self, loop_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(loop_pipeline, "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "message"
        assert instruction["text"] == "cloned all"

        state = engine._load_state()
        assert "clone_results" in state.variables


# ---------------------------------------------------------------------------
# Parallel
# ---------------------------------------------------------------------------

class TestParallel:
    def test_parallel_emits_branches(self, parallel_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(parallel_pipeline, "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "parallel"
        assert len(instruction["branches"]) == 2
        assert instruction["branches"][0]["skill"] == "skill-a"
        assert instruction["branches"][1]["skill"] == "skill-b"


# ---------------------------------------------------------------------------
# Allow Restart
# ---------------------------------------------------------------------------

class TestAllowRestart:
    def test_allow_restart_saves_and_exits(self, tmp_path, state_dir):
        pipeline = {
            "vars": {},
            "steps": [
                {
                    "name": "Do work",
                    "skill": {"name": "work-skill"},
                    "register": "work_result",
                },
                {
                    "name": "Wait for review",
                    "allow_restart": {"message": "Come back later"},
                },
                {
                    "name": "After restart",
                    "message": {"text": "resumed"},
                },
            ],
        }
        path = tmp_path / "pipeline.yml"
        with open(path, "w") as f:
            yaml.dump(pipeline, f)

        engine = parse_orders.PipelineEngine(str(path), "TEST-1")
        engine.initialize()
        instruction = engine.advance({"status": "success", "result": {"done": True}})
        assert instruction["action"] == "allow_restart"
        assert "Come back later" in instruction["message"]

        state = engine._load_state()
        assert state.status == "awaiting_restart"

    def test_resume_after_restart(self, tmp_path, state_dir):
        pipeline = {
            "vars": {},
            "steps": [
                {
                    "name": "Do work",
                    "skill": {"name": "work-skill"},
                    "register": "work_result",
                },
                {
                    "name": "Wait for review",
                    "allow_restart": {"message": "Come back later"},
                },
                {
                    "name": "After restart",
                    "message": {"text": "resumed"},
                },
            ],
        }
        path = tmp_path / "pipeline.yml"
        with open(path, "w") as f:
            yaml.dump(pipeline, f)

        engine = parse_orders.PipelineEngine(str(path), "TEST-1")
        engine.initialize()
        engine.advance({"status": "success", "result": {"done": True}})

        instruction = engine.advance(None)
        assert instruction["action"] == "message"
        assert instruction["text"] == "resumed"


# ---------------------------------------------------------------------------
# Evaluate Module
# ---------------------------------------------------------------------------

class TestEvaluateModule:
    def test_evaluate_with_response_schema(self, tmp_path, state_dir):
        pipeline = {
            "vars": {},
            "steps": [
                {
                    "name": "Evaluate something",
                    "evaluate": {
                        "prompt": "Check this thing",
                        "response": {
                            "satisfied": "boolean - is it good",
                            "reason": "string - why",
                        },
                    },
                    "register": "eval_result",
                },
            ],
        }
        path = tmp_path / "pipeline.yml"
        with open(path, "w") as f:
            yaml.dump(pipeline, f)

        engine = parse_orders.PipelineEngine(str(path), "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "evaluate"
        assert "Respond with JSON" in instruction["prompt"]
        assert "satisfied" in instruction["prompt"]
        assert "reason" in instruction["prompt"]


# ---------------------------------------------------------------------------
# CLI Argument Parsing
# ---------------------------------------------------------------------------

class TestCLI:
    def test_build_parser(self):
        parser = parse_orders.build_parser()
        args = parser.parse_args(["pipeline.yml", "--init", "--chain-code", "AAP-123"])
        assert args.pipeline == "pipeline.yml"
        assert args.init is True
        assert args.chain_code == "AAP-123"

    def test_result_arg(self):
        parser = parse_orders.build_parser()
        args = parser.parse_args([
            "pipeline.yml", "--chain-code", "AAP-123",
            "--result", '{"status": "success"}',
        ])
        assert args.result == '{"status": "success"}'

    def test_result_file_arg(self):
        parser = parse_orders.build_parser()
        args = parser.parse_args([
            "pipeline.yml", "--chain-code", "AAP-123",
            "--result-file", "/tmp/result.json",
        ])
        assert args.result_file == "/tmp/result.json"

    def test_status_arg(self):
        parser = parse_orders.build_parser()
        args = parser.parse_args(["pipeline.yml", "--chain-code", "AAP-123", "--status"])
        assert args.status is True


# ---------------------------------------------------------------------------
# Response Schema
# ---------------------------------------------------------------------------

class TestResponseSchema:
    def test_prompt_user_with_response(self, tmp_path, state_dir):
        pipeline = {
            "vars": {},
            "steps": [
                {
                    "name": "Ask user",
                    "prompt_user": {
                        "message": "Confirm?",
                        "response": {"confirmed": "boolean"},
                    },
                    "register": "user_response",
                },
            ],
        }
        path = tmp_path / "pipeline.yml"
        with open(path, "w") as f:
            yaml.dump(pipeline, f)

        engine = parse_orders.PipelineEngine(str(path), "TEST-1")
        instruction = engine.initialize()
        assert instruction["action"] == "prompt_user"
        assert "Respond with JSON" in instruction["message"]
        assert "confirmed" in instruction["message"]


# ---------------------------------------------------------------------------
# Target Override
# ---------------------------------------------------------------------------

class TestTargetOverride:
    def test_skill_default_target(self, simple_pipeline, state_dir):
        engine = parse_orders.PipelineEngine(simple_pipeline, "TEST-1")
        instruction = engine.initialize()
        assert instruction["target"] == "orchestrator"

    def test_skill_sub_agent_target(self, tmp_path, state_dir):
        pipeline = {
            "vars": {},
            "steps": [
                {
                    "name": "Agent step",
                    "skill": {"name": "heavy-skill"},
                    "target": "sub_agent",
                    "register": "agent_result",
                },
            ],
        }
        path = tmp_path / "pipeline.yml"
        with open(path, "w") as f:
            yaml.dump(pipeline, f)

        engine = parse_orders.PipelineEngine(str(path), "TEST-1")
        instruction = engine.initialize()
        assert instruction["target"] == "sub_agent"
