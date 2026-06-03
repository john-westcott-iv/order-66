"""Tests for Order 66 MCP server tools — called as plain Python functions."""

import json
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

# Add server directory to path (order66 package + server.py both live there)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import order66.engine  # noqa: E402
import order66.utils  # noqa: E402
import server as order66_server  # noqa: E402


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
