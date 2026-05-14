"""Shared fixtures for Order 66 tests."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / ".claude" / "skills" / "order-66" / "scripts"))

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
