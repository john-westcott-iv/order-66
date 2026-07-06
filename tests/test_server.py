"""Tests for Order 66 MCP server tools — called as plain Python functions."""

import json
import os
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

# Stub mcp so server.py can be imported without the full package
_mcp_stub = types.ModuleType("mcp")
_mcp_server_stub = types.ModuleType("mcp.server")
_mcp_fastmcp_stub = types.ModuleType("mcp.server.fastmcp")


class _FakeFastMCP:
    def __init__(self, name):
        self.name = name

    def tool(self):
        return lambda fn: fn

    def run(self, **kwargs):
        pass


_mcp_fastmcp_stub.FastMCP = _FakeFastMCP
_mcp_stub.server = _mcp_server_stub
_mcp_server_stub.fastmcp = _mcp_fastmcp_stub

sys.modules.setdefault("mcp", _mcp_stub)
sys.modules.setdefault("mcp.server", _mcp_server_stub)
sys.modules.setdefault("mcp.server.fastmcp", _mcp_fastmcp_stub)

import order66.engine  # noqa: E402
import order66.utils  # noqa: E402
import order66.server as order66_server  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate(tmp_path):
    """Redirect state + bundled pipelines to temp dirs, clear engine cache."""
    pipeline_dir = tmp_path / "pipelines"
    pipeline_dir.mkdir()
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    with (
        patch.object(order66.utils, "STATE_DIR", state_dir),
        patch.object(order66.engine, "STATE_DIR", state_dir),
        patch.object(order66_server, "STATE_DIR", state_dir),
        patch.object(order66_server, "BUNDLED_PIPELINES", pipeline_dir),
        patch.object(order66_server, "SCAN_ROOTS", []),
    ):
        order66_server._engines.clear()
        yield tmp_path


@pytest.fixture()
def bundled_dir(tmp_path):
    return tmp_path / "pipelines"


def _write_pipeline(directory, name, data):
    path = directory / f"{name}.yml"
    with open(path, "w") as f:
        yaml.dump(data, f)
    return path


def _simple_pipeline(name="test-pipeline"):
    return {
        "pipeline": {"name": name},
        "vars": {},
        "steps": [
            {"name": "Step One", "message": {"text": "Hello"}},
            {"name": "Step Two", "skill": {"name": "test-skill"}},
        ],
    }


class TestStartPipeline:
    def test_basic_start(self, bundled_dir):
        _write_pipeline(bundled_dir, "demo", _simple_pipeline("Demo"))
        raw = order66_server.start_pipeline("demo")
        out = json.loads(raw)
        assert out["type"] == "setup"
        assert "pipeline_id" in out
        assert any(op["subject"] == "Step One" for op in out["task_ops"])

    def test_with_run_vars(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Vars"},
            "vars": {"base": "val"},
            "steps": [{"name": "s1", "message": {"text": "hi"}}],
        }
        _write_pipeline(bundled_dir, "vars-test", pipeline)
        raw = order66_server.start_pipeline("vars-test", run_vars='{"extra": "data"}')
        out = json.loads(raw)
        assert out["type"] == "setup"
        assert "pipeline_id" in out

    def test_unknown_pipeline(self, bundled_dir):
        with pytest.raises(FileNotFoundError, match="not found"):
            order66_server.start_pipeline("nonexistent")

    def test_unique_ids(self, bundled_dir):
        _write_pipeline(bundled_dir, "multi", _simple_pipeline("Multi"))
        r1 = json.loads(order66_server.start_pipeline("multi"))
        r2 = json.loads(order66_server.start_pipeline("multi"))
        assert r1["pipeline_id"] != r2["pipeline_id"]


class TestExecuteStep:
    def test_lifecycle(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Lifecycle"},
            "vars": {},
            "steps": [
                {"name": "Greet", "message": {"text": "Hello"}},
                {"name": "Ask", "skill": {"name": "do-thing"}},
            ],
        }
        _write_pipeline(bundled_dir, "lifecycle", pipeline)

        raw_start = order66_server.start_pipeline("lifecycle")
        start = json.loads(raw_start)
        pid = start["pipeline_id"]
        assert start["type"] == "setup"

        task_ids = {op["subject"]: str(i + 1) for i, op in enumerate(start["task_ops"])}
        raw_setup = order66_server.execute_step(pid, json.dumps({"status": "success", "task_ids": task_ids}))
        setup = json.loads(raw_setup)
        assert setup["type"] == "instruction"
        assert "Hello" in setup["instruction"]

        raw_skill = order66_server.execute_step(pid, '{"status": "success"}')
        skill = json.loads(raw_skill)
        assert skill["type"] == "instruction"
        assert "do-thing" in skill["instruction"]

        raw_final = order66_server.execute_step(pid, '{"status": "success"}')
        final = json.loads(raw_final)
        assert final["type"] == "complete"

    def test_unknown_pipeline_id(self):
        raw = order66_server.execute_step("bogus-id-12345")
        out = json.loads(raw)
        assert out["type"] == "error"
        assert "Unknown pipeline" in out["instruction"]


class TestCrashRecovery:
    def test_rehydrate_from_disk(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Recovery"},
            "vars": {},
            "steps": [
                {"name": "Msg", "message": {"text": "hi"}},
                {"name": "Do", "skill": {"name": "thing"}},
            ],
        }
        _write_pipeline(bundled_dir, "recovery", pipeline)

        raw = order66_server.start_pipeline("recovery")
        start = json.loads(raw)
        pid = start["pipeline_id"]

        task_ids = {op["subject"]: str(i + 1) for i, op in enumerate(start["task_ops"])}
        order66_server.execute_step(pid, json.dumps({"status": "success", "task_ids": task_ids}))
        order66_server.execute_step(pid, '{"status": "success"}')

        order66_server._engines.clear()

        raw2 = order66_server.execute_step(pid, '{"status": "success"}')
        out = json.loads(raw2)
        assert out["type"] == "complete"


class TestListPipelines:
    def test_empty(self):
        raw = order66_server.list_pipelines()
        assert json.loads(raw) == []

    def test_lists_active(self, bundled_dir):
        _write_pipeline(bundled_dir, "listed", _simple_pipeline("Listed"))
        raw = order66_server.start_pipeline("listed")
        start = json.loads(raw)
        pid = start["pipeline_id"]

        raw_list = order66_server.list_pipelines()
        items = json.loads(raw_list)
        assert len(items) >= 1
        match = [i for i in items if i["pipeline_id"] == pid]
        assert len(match) == 1

    def test_filter_by_status(self, bundled_dir):
        _write_pipeline(bundled_dir, "filt", _simple_pipeline("Filter"))
        order66_server.start_pipeline("filt")

        raw = order66_server.list_pipelines(status="awaiting_restart")
        items = json.loads(raw)
        assert len(items) == 0


class TestGetStatus:
    def test_returns_status(self, bundled_dir):
        _write_pipeline(bundled_dir, "stat", _simple_pipeline("Status"))
        raw = order66_server.start_pipeline("stat")
        pid = json.loads(raw)["pipeline_id"]

        raw_status = order66_server.get_status(pid)
        status = json.loads(raw_status)
        assert "status" in status
        assert "total_steps" in status

    def test_unknown_id(self):
        raw = order66_server.get_status("missing-id")
        out = json.loads(raw)
        assert out["type"] == "error"


class TestGetSchema:
    def test_returns_schema(self):
        raw = order66_server.get_schema()
        schema = json.loads(raw)
        assert "modules" in schema


class TestValidatePipeline:
    def test_valid_pipeline_path(self, bundled_dir):
        path = _write_pipeline(bundled_dir, "valid", _simple_pipeline("Valid"))
        raw = order66_server.validate_pipeline(pipeline_path=str(path))
        findings = json.loads(raw)
        errors = [f for f in findings if f.get("level") == "error"]
        assert len(errors) == 0

    def test_invalid_pipeline_content(self):
        bad_yaml = "pipeline:\n  name: Bad\nsteps:\n  - name: broken\n    nonexistent_module:\n      foo: bar\n"
        raw = order66_server.validate_pipeline(pipeline_content=bad_yaml)
        findings = json.loads(raw)
        errors = [f for f in findings if f.get("level") == "error"]
        assert len(errors) > 0

    def test_no_input(self):
        raw = order66_server.validate_pipeline()
        findings = json.loads(raw)
        assert findings[0]["level"] == "error"
        assert "Provide" in findings[0]["message"]


class TestPipelineConflicts:
    def test_conflict_raises_error(self, tmp_path, bundled_dir):
        scan_a = tmp_path / "plugin-a" / "pipelines"
        scan_a.mkdir(parents=True)
        scan_b = tmp_path / "plugin-b" / "pipelines"
        scan_b.mkdir(parents=True)

        pipeline = _simple_pipeline("Conflict")
        _write_pipeline(scan_a, "shared", pipeline)
        _write_pipeline(scan_b, "shared", pipeline)

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            with pytest.raises(ValueError, match="Multiple pipelines"):
                order66_server.start_pipeline("shared")

    def test_bundled_wins_over_scanned(self, tmp_path, bundled_dir):
        pipeline = _simple_pipeline("Bundled wins")
        _write_pipeline(bundled_dir, "winner", pipeline)

        scan_dir = tmp_path / "plugin" / "pipelines"
        scan_dir.mkdir(parents=True)
        _write_pipeline(scan_dir, "winner", _simple_pipeline("Scanned"))

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            raw = order66_server.start_pipeline("winner")
            out = json.loads(raw)
            assert out["type"] == "setup"


class TestExtensionConflicts:
    def test_extension_conflict_raises(self, tmp_path, bundled_dir):
        _write_pipeline(bundled_dir, "ext-test", _simple_pipeline("ExtTest"))

        ext_a = tmp_path / "plug-a" / "extensions"
        ext_a.mkdir(parents=True)
        ext_b = tmp_path / "plug-b" / "extensions"
        ext_b.mkdir(parents=True)

        ext_data = {"extension": {"name": "ext-test"}, "steps_append": []}
        for d in [ext_a, ext_b]:
            with open(d / "ext-test.yml", "w") as f:
                yaml.dump(ext_data, f)

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            with pytest.raises(ValueError, match="Multiple extensions"):
                order66_server.start_pipeline("ext-test")


class TestNearMissDiscovery:
    def test_near_miss_reported(self, tmp_path, bundled_dir):
        scan_dir = tmp_path / "my-skill" / "pipelines"
        scan_dir.mkdir(parents=True)
        bad_pipeline = {"vars": {}, "steps": [{"name": "s1", "message": {"text": "hi"}}]}
        with open(scan_dir / "my-skill.yml", "w") as f:
            yaml.dump(bad_pipeline, f)

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            with pytest.raises(FileNotFoundError, match="candidate file"):
                order66_server.start_pipeline("my-skill")

    def test_near_miss_includes_reason(self, tmp_path, bundled_dir):
        scan_dir = tmp_path / "broken" / "pipelines"
        scan_dir.mkdir(parents=True)
        bad = {"vars": {}, "steps": [{"name": "s1", "message": {"text": "hi"}}]}
        with open(scan_dir / "broken.yml", "w") as f:
            yaml.dump(bad, f)

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            with pytest.raises(FileNotFoundError, match="'pipeline' top-level key"):
                order66_server.start_pipeline("broken")

    def test_valid_pipeline_not_near_miss(self, tmp_path, bundled_dir):
        scan_dir = tmp_path / "good" / "pipelines"
        scan_dir.mkdir(parents=True)
        good = _simple_pipeline("Good")
        _write_pipeline(scan_dir, "good", good)

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            raw = order66_server.start_pipeline("good")
            out = json.loads(raw)
            assert out["type"] == "setup"


class TestListAvailablePipelines:
    def test_empty(self):
        raw = order66_server.list_available_pipelines()
        out = json.loads(raw)
        assert out["pipelines"] == {}
        assert "conflicts" not in out
        assert "near_misses" not in out

    def test_lists_bundled(self, bundled_dir):
        _write_pipeline(bundled_dir, "alpha", _simple_pipeline("Alpha"))
        _write_pipeline(bundled_dir, "beta", _simple_pipeline("Beta"))

        raw = order66_server.list_available_pipelines()
        out = json.loads(raw)
        assert "alpha" in out["pipelines"]
        assert "beta" in out["pipelines"]
        assert out["pipelines"]["alpha"]["path"].endswith("alpha.yml")

    def test_includes_description(self, bundled_dir):
        pipeline = _simple_pipeline("Described")
        pipeline["pipeline"]["description"] = "A pipeline that does things"
        _write_pipeline(bundled_dir, "described", pipeline)

        raw = order66_server.list_available_pipelines()
        out = json.loads(raw)
        assert out["pipelines"]["described"]["description"] == "A pipeline that does things"
        assert out["pipelines"]["described"]["display_name"] == "Described"

    def test_missing_description_omitted(self, bundled_dir):
        _write_pipeline(bundled_dir, "nodesc", _simple_pipeline("NoDesc"))

        raw = order66_server.list_available_pipelines()
        out = json.loads(raw)
        assert "description" not in out["pipelines"]["nodesc"]
        assert out["pipelines"]["nodesc"]["display_name"] == "NoDesc"

    def test_lists_scanned(self, tmp_path, bundled_dir):
        scan_dir = tmp_path / "skill" / "pipelines"
        scan_dir.mkdir(parents=True)
        _write_pipeline(scan_dir, "scanned", _simple_pipeline("Scanned"))

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert "scanned" in out["pipelines"]

    def test_reports_conflicts(self, tmp_path, bundled_dir):
        scan_a = tmp_path / "plug-a" / "pipelines"
        scan_a.mkdir(parents=True)
        scan_b = tmp_path / "plug-b" / "pipelines"
        scan_b.mkdir(parents=True)
        _write_pipeline(scan_a, "dup", _simple_pipeline("Dup"))
        _write_pipeline(scan_b, "dup", _simple_pipeline("Dup"))

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert "dup" not in out["pipelines"]
            assert "dup" in out["conflicts"]
            assert len(out["conflicts"]["dup"]) == 2

    def test_reports_near_misses(self, tmp_path, bundled_dir):
        scan_dir = tmp_path / "broken" / "pipelines"
        scan_dir.mkdir(parents=True)
        bad = {"vars": {}, "steps": [{"name": "s1", "message": {"text": "hi"}}]}
        with open(scan_dir / "broken.yml", "w") as f:
            yaml.dump(bad, f)

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert "broken" not in out["pipelines"]
            assert "broken" in out["near_misses"]
            assert "reason" in out["near_misses"]["broken"][0]

    def test_has_extension_flag(self, tmp_path, bundled_dir):
        _write_pipeline(bundled_dir, "with-ext", _simple_pipeline("WithExt"))

        ext_dir = tmp_path / "plug" / "extensions"
        ext_dir.mkdir(parents=True)
        ext_data = {"extension": {"name": "with-ext"}, "steps_append": []}
        with open(ext_dir / "with-ext.yml", "w") as f:
            yaml.dump(ext_data, f)

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert out["pipelines"]["with-ext"]["has_extension"] is True


class TestShowPipeline:
    # --- Summary view ---

    def test_summary_basic(self, bundled_dir):
        _write_pipeline(bundled_dir, "basic", _simple_pipeline("Basic"))
        raw = order66_server.show_pipeline("basic")
        out = json.loads(raw)
        assert out["pipeline"]["name"] == "Basic"
        assert out["total_step_count"] == 2
        assert len(out["steps"]) == 2
        assert out["steps"][0]["name"] == "Step One"
        assert out["steps"][0]["module"] == "message"
        assert out["steps"][1]["module"] == "skill"
        assert out["has_extension"] is False

    def test_summary_with_description(self, bundled_dir):
        pipeline = _simple_pipeline("Described")
        pipeline["pipeline"]["description"] = "A test pipeline"
        pipeline["pipeline"]["max_iterations"] = 50
        _write_pipeline(bundled_dir, "described", pipeline)
        raw = order66_server.show_pipeline("described")
        out = json.loads(raw)
        assert out["pipeline"]["description"] == "A test pipeline"
        assert out["pipeline"]["max_iterations"] == 50

    def test_summary_with_vars(self, bundled_dir):
        pipeline = _simple_pipeline("Vars")
        pipeline["vars"] = {"timeout": 3600, "retries": 3}
        _write_pipeline(bundled_dir, "with-vars", pipeline)
        raw = order66_server.show_pipeline("with-vars")
        out = json.loads(raw)
        assert out["vars"]["timeout"] == 3600
        assert out["vars"]["retries"] == 3

    def test_summary_step_detail(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Detail"},
            "vars": {},
            "steps": [
                {"name": "Run cmd", "bash": {"command": "echo hello"}},
                {"name": "Call skill", "skill": {"skill_name": "code-review"}},
                {"name": "Show msg", "message": {"text": "Done!"}},
            ],
        }
        _write_pipeline(bundled_dir, "detail", pipeline)
        raw = order66_server.show_pipeline("detail")
        out = json.loads(raw)
        assert out["steps"][0]["detail"] == "echo hello"
        assert out["steps"][1]["detail"] == "code-review"
        assert out["steps"][2]["detail"] == "Done!"

    def test_summary_modifiers(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Mods"},
            "vars": {},
            "steps": [
                {
                    "name": "Conditional",
                    "message": {"text": "maybe"},
                    "when": "{{ do_it }}",
                    "register": "result",
                },
            ],
        }
        _write_pipeline(bundled_dir, "mods", pipeline)
        raw = order66_server.show_pipeline("mods")
        out = json.loads(raw)
        mods = out["steps"][0]["modifiers"]
        assert mods["when"] == "{{ do_it }}"
        assert mods["register"] == "result"

    def test_summary_block_container(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Block"},
            "vars": {},
            "steps": [
                {
                    "name": "Try it",
                    "block": [
                        {"name": "Inner", "message": {"text": "try"}},
                    ],
                    "rescue": [
                        {"name": "Handle", "message": {"text": "rescue"}},
                    ],
                    "always": [
                        {"name": "Cleanup", "message": {"text": "always"}},
                    ],
                },
            ],
        }
        _write_pipeline(bundled_dir, "block-test", pipeline)
        raw = order66_server.show_pipeline("block-test")
        out = json.loads(raw)
        step = out["steps"][0]
        assert step["type"] == "block"
        assert len(step["block"]) == 1
        assert len(step["rescue"]) == 1
        assert len(step["always"]) == 1
        assert out["total_step_count"] == 3

    def test_summary_parallel_container(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Parallel"},
            "vars": {},
            "steps": [
                {
                    "name": "Fan out",
                    "parallel": [
                        {"name": "Branch A", "bash": {"command": "echo a"}},
                        {"name": "Branch B", "bash": {"command": "echo b"}},
                    ],
                },
            ],
        }
        _write_pipeline(bundled_dir, "parallel-test", pipeline)
        raw = order66_server.show_pipeline("parallel-test")
        out = json.loads(raw)
        step = out["steps"][0]
        assert step["type"] == "parallel"
        assert len(step["branches"]) == 2
        assert out["total_step_count"] == 2

    def test_summary_has_extension(self, tmp_path, bundled_dir):
        _write_pipeline(bundled_dir, "ext-show", _simple_pipeline("ExtShow"))
        ext_dir = tmp_path / "plug" / "extensions"
        ext_dir.mkdir(parents=True)
        ext_data = {"extension": {"name": "ext-show"}, "steps_append": []}
        with open(ext_dir / "ext-show.yml", "w") as f:
            yaml.dump(ext_data, f)

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path]):
            raw = order66_server.show_pipeline("ext-show")
            out = json.loads(raw)
            assert out["has_extension"] is True

    def test_summary_default_view(self, bundled_dir):
        _write_pipeline(bundled_dir, "default", _simple_pipeline("Default"))
        raw = order66_server.show_pipeline("default")
        out = json.loads(raw)
        assert "pipeline" in out
        assert "steps" in out

    # --- Visual view ---

    def test_visual_returns_mermaid(self, bundled_dir):
        _write_pipeline(bundled_dir, "viz", _simple_pipeline("Viz"))
        raw = order66_server.show_pipeline("viz", view="visual")
        out = json.loads(raw)
        assert out["format"] == "mermaid"
        assert "flowchart TD" in out["diagram"]

    def test_visual_contains_step_names(self, bundled_dir):
        _write_pipeline(bundled_dir, "viz-names", _simple_pipeline("VizNames"))
        raw = order66_server.show_pipeline("viz-names", view="visual")
        out = json.loads(raw)
        assert "Step One" in out["diagram"]
        assert "Step Two" in out["diagram"]

    def test_visual_contains_module_types(self, bundled_dir):
        _write_pipeline(bundled_dir, "viz-mods", _simple_pipeline("VizMods"))
        raw = order66_server.show_pipeline("viz-mods", view="visual")
        out = json.loads(raw)
        assert "message" in out["diagram"]
        assert "skill" in out["diagram"]

    def test_visual_conditional_diamond(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Cond"},
            "vars": {},
            "steps": [
                {"name": "Check", "message": {"text": "hi"}, "when": "{{ ready }}"},
            ],
        }
        _write_pipeline(bundled_dir, "viz-cond", pipeline)
        raw = order66_server.show_pipeline("viz-cond", view="visual")
        out = json.loads(raw)
        assert "{" in out["diagram"] or "&#123;" in out["diagram"]

    def test_visual_goto_dashed_edge(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Goto"},
            "vars": {},
            "steps": [
                {"name": "Start", "message": {"text": "hi"}},
                {"name": "Jump", "message": {"text": "jump"}, "goto": "Start"},
            ],
        }
        _write_pipeline(bundled_dir, "viz-goto", pipeline)
        raw = order66_server.show_pipeline("viz-goto", view="visual")
        out = json.loads(raw)
        assert "-.->" in out["diagram"]

    def test_visual_parallel_fork_join(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Par"},
            "vars": {},
            "steps": [
                {
                    "name": "Fan",
                    "parallel": [
                        {"name": "A", "bash": {"command": "echo a"}},
                        {"name": "B", "bash": {"command": "echo b"}},
                    ],
                },
            ],
        }
        _write_pipeline(bundled_dir, "viz-par", pipeline)
        raw = order66_server.show_pipeline("viz-par", view="visual")
        out = json.loads(raw)
        assert "fork" in out["diagram"]
        assert "join" in out["diagram"]

    def test_visual_loop_self_edge(self, bundled_dir):
        pipeline = {
            "pipeline": {"name": "Loop"},
            "vars": {},
            "steps": [
                {"name": "Repeat", "message": {"text": "again"}, "loop": "{{ items }}"},
            ],
        }
        _write_pipeline(bundled_dir, "viz-loop", pipeline)
        raw = order66_server.show_pipeline("viz-loop", view="visual")
        out = json.loads(raw)
        assert "loop:" in out["diagram"]

    # --- Export view ---

    def test_export_returns_yaml(self, bundled_dir):
        pipeline = _simple_pipeline("Export")
        _write_pipeline(bundled_dir, "export", pipeline)
        raw = order66_server.show_pipeline("export", view="export")
        out = json.loads(raw)
        assert out["format"] == "yaml"
        parsed = yaml.safe_load(out["content"])
        assert parsed["pipeline"]["name"] == "Export"

    def test_export_preserves_content(self, bundled_dir):
        pipeline = _simple_pipeline("Preserve")
        _write_pipeline(bundled_dir, "preserve", pipeline)
        raw = order66_server.show_pipeline("preserve", view="export")
        out = json.loads(raw)
        parsed = yaml.safe_load(out["content"])
        assert len(parsed["steps"]) == 2

    # --- Error cases ---

    def test_unknown_pipeline(self, bundled_dir):
        with pytest.raises(FileNotFoundError, match="not found"):
            order66_server.show_pipeline("nonexistent")

    def test_invalid_view_mode(self, bundled_dir):
        _write_pipeline(bundled_dir, "inv", _simple_pipeline("Inv"))
        raw = order66_server.show_pipeline("inv", view="invalid")
        out = json.loads(raw)
        assert "error" in out
        assert "invalid" in out["error"].lower() or "Invalid" in out["error"]


class TestCwdPropagation:
    def test_cwd_passed_to_engine(self, bundled_dir, tmp_path):
        pipeline = {
            "pipeline": {"name": "CWD"},
            "vars": {},
            "steps": [{"name": "echo", "bash": {"command": "pwd"}}],
        }
        _write_pipeline(bundled_dir, "cwd-test", pipeline)
        target_dir = str(tmp_path / "workdir")
        Path(target_dir).mkdir()

        raw = order66_server.start_pipeline("cwd-test", cwd=target_dir)
        start = json.loads(raw)
        pid = start["pipeline_id"]

        engine = order66_server._engines[pid]
        assert engine.cwd == target_dir


class TestScanRoots:
    def test_project_local_pipeline_discovered(self, tmp_path, bundled_dir):
        project_dir = tmp_path / "project" / ".claude" / "pipelines"
        project_dir.mkdir(parents=True)
        _write_pipeline(project_dir, "local-only", _simple_pipeline("Local"))

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path / "project" / ".claude"]):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert "local-only" in out["pipelines"]

    def test_global_pipeline_discovered(self, tmp_path, bundled_dir):
        global_dir = tmp_path / "global-claude" / "pipelines"
        global_dir.mkdir(parents=True)
        _write_pipeline(global_dir, "global-only", _simple_pipeline("Global"))

        with patch.object(order66_server, "SCAN_ROOTS", [tmp_path / "global-claude"]):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert "global-only" in out["pipelines"]

    def test_both_roots_scanned(self, tmp_path, bundled_dir):
        project_dir = tmp_path / "project" / ".claude" / "pipelines"
        project_dir.mkdir(parents=True)
        global_dir = tmp_path / "global-claude" / "pipelines"
        global_dir.mkdir(parents=True)

        _write_pipeline(project_dir, "proj-pipe", _simple_pipeline("Project"))
        _write_pipeline(global_dir, "glob-pipe", _simple_pipeline("Global"))

        with patch.object(
            order66_server, "SCAN_ROOTS",
            [tmp_path / "project" / ".claude", tmp_path / "global-claude"],
        ):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert "proj-pipe" in out["pipelines"]
            assert "glob-pipe" in out["pipelines"]

    def test_nonexistent_scan_root_ignored(self, tmp_path, bundled_dir):
        _write_pipeline(bundled_dir, "bundled", _simple_pipeline("Bundled"))

        with patch.object(
            order66_server, "SCAN_ROOTS",
            [tmp_path / "does-not-exist", tmp_path / "also-missing"],
        ):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert "bundled" in out["pipelines"]

    def test_same_name_across_roots_conflicts(self, tmp_path, bundled_dir):
        project_dir = tmp_path / "project" / ".claude" / "pipelines"
        project_dir.mkdir(parents=True)
        global_dir = tmp_path / "global-claude" / "pipelines"
        global_dir.mkdir(parents=True)

        _write_pipeline(project_dir, "shared", _simple_pipeline("Project"))
        _write_pipeline(global_dir, "shared", _simple_pipeline("Global"))

        with patch.object(
            order66_server, "SCAN_ROOTS",
            [tmp_path / "project" / ".claude", tmp_path / "global-claude"],
        ):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert "shared" not in out["pipelines"]
            assert "shared" in out["conflicts"]

    def test_extension_discovered_across_roots(self, tmp_path, bundled_dir):
        _write_pipeline(bundled_dir, "ext-multi", _simple_pipeline("ExtMulti"))

        ext_dir = tmp_path / "project" / ".claude" / "extensions"
        ext_dir.mkdir(parents=True)
        ext_data = {"extension": {"name": "ext-multi"}, "steps_append": []}
        with open(ext_dir / "ext-multi.yml", "w") as f:
            yaml.dump(ext_data, f)

        with patch.object(
            order66_server, "SCAN_ROOTS",
            [tmp_path / "project" / ".claude"],
        ):
            raw = order66_server.list_available_pipelines()
            out = json.loads(raw)
            assert out["pipelines"]["ext-multi"]["has_extension"] is True


class TestClaudeDir:
    def test_default_claude_dir(self):
        with patch.dict("os.environ", {}, clear=False):
            os.environ.pop("CLAUDE_CONFIG_DIR", None)
            import importlib
            importlib.reload(order66.utils)
            assert order66.utils.CLAUDE_DIR == Path.home() / ".claude"

    def test_custom_claude_config_dir(self, tmp_path):
        custom_dir = str(tmp_path / "custom-claude")
        with patch.dict("os.environ", {"CLAUDE_CONFIG_DIR": custom_dir}):
            import importlib
            importlib.reload(order66.utils)
            assert order66.utils.CLAUDE_DIR == Path(custom_dir)
            assert order66.utils.STATE_DIR == Path(custom_dir) / "order-66" / "state"

    def test_state_dir_under_claude_dir(self):
        import importlib
        importlib.reload(order66.utils)
        assert order66.utils.STATE_DIR == order66.utils.CLAUDE_DIR / "order-66" / "state"
