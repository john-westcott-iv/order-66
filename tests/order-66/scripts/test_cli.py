"""Tests for parse_orders.py CLI entry point."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / ".claude" / "skills" / "order-66" / "scripts"))

from parse_orders import build_parser  # noqa: E402, I001


class TestCLI:
    def test_build_parser(self):
        parser = build_parser()
        args = parser.parse_args(["pipeline.yml", "--init", "--chain-code", "AAP-123"])
        assert args.pipeline == "pipeline.yml"
        assert args.init is True
        assert args.chain_code == "AAP-123"

    def test_result_arg(self):
        parser = build_parser()
        args = parser.parse_args([
            "pipeline.yml", "--chain-code", "AAP-123",
            "--result", '{"status": "success"}',
        ])
        assert args.result == '{"status": "success"}'

    def test_result_file_arg(self):
        parser = build_parser()
        args = parser.parse_args([
            "pipeline.yml", "--chain-code", "AAP-123",
            "--result-file", "/tmp/result.json",
        ])
        assert args.result_file == "/tmp/result.json"

    def test_status_arg(self):
        parser = build_parser()
        args = parser.parse_args(["pipeline.yml", "--chain-code", "AAP-123", "--status"])
        assert args.status is True
