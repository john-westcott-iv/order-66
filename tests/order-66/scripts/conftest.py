"""Shared fixtures for Order 66 tests."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "order-66" / "scripts"))

import order66  # noqa: E402, I001
import order66.engine  # noqa: E402, I001
import order66.utils  # noqa: E402, I001


@pytest.fixture()
def state_dir(tmp_path):
    """Override STATE_DIR to use a temp directory."""
    with patch.object(order66.utils, "STATE_DIR", tmp_path), \
         patch.object(order66.engine, "STATE_DIR", tmp_path):
        yield tmp_path


@pytest.fixture()
def pipeline_factory(tmp_path):
    """Factory fixture: call with a pipeline dict to get a YAML file path."""
    def _make(data):
        path = tmp_path / "pipeline.yml"
        with open(path, "w") as f:
            yaml.dump(data, f)
        return str(path)
    return _make


def execute_past_setup(engine, step_names=None):
    """Run setup phase and return first instruction output."""
    setup = engine.execute()
    if setup["type"] != "setup":
        return setup
    if step_names is None:
        step_names = [op["subject"] for op in setup.get("task_ops", [])]
    task_ids = {name: str(i + 1) for i, name in enumerate(step_names)}
    return engine.execute({"status": "success", "task_ids": task_ids})
