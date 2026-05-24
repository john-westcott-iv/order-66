#!/usr/bin/env python3
"""Order 66 — Data-driven pipeline engine for Claude Code skills.

Reads an Ansible-inspired YAML pipeline definition and issues step-by-step
JSON instructions to a Claude Code orchestrator. All control flow (retries,
conditionals, block/rescue/always, goto, loops) is deterministic Python —
the orchestrator just executes what it's told.

Usage:
    python3 parse_orders.py <pipeline.yml> --vars '{"jira_key": "AAP-12345"}'
    python3 parse_orders.py <pipeline.yml> --vars '{"jira_key": "AAP-12345"}' --result '{"status":"success"}'
    python3 parse_orders.py <pipeline.yml> --vars '{"jira_key": "AAP-12345"}' --result-file /tmp/r.json
    python3 parse_orders.py <pipeline.yml> --vars '{"jira_key": "AAP-12345"}' --status
"""

import argparse
import json
import sys
from pathlib import Path

missing = []
try:
    import yaml  # noqa: F401
except ImportError:
    missing.append("pyyaml")
try:
    import jinja2  # noqa: F401
except ImportError:
    missing.append("jinja2")
if missing:
    print(f"Error: missing dependencies: {', '.join(missing)}. Run: pip install {' '.join(missing)}", file=sys.stderr)
    sys.exit(1)

from order66 import PipelineEngine  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Order 66 — Data-driven pipeline engine for Claude Code skills",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("pipeline", help="Path to the pipeline YAML file")
    parser.add_argument("--vars", help="JSON object of run variables (identifies the run and seeds pipeline context)")
    parser.add_argument("--result", help="JSON result from the previous instruction")
    parser.add_argument("--result-file", help="Path to a file containing the JSON result")
    parser.add_argument("--status", action="store_true", help="Show current status without advancing")
    parser.add_argument("--extensions", help="Path to an extension YAML file (overrides auto-discovery)")
    return parser


def _parse_vars(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            print(json.dumps({
                "action": "error",
                "message": "--vars must be a JSON object",
                "step_name": None,
            }, indent=2))
            sys.exit(1)
        return parsed
    except json.JSONDecodeError as e:
        print(json.dumps({
            "action": "error",
            "message": f"Invalid JSON in --vars: {e}",
            "step_name": None,
        }, indent=2))
        sys.exit(1)


def main():
    parser = build_parser()
    args = parser.parse_args()
    run_vars = _parse_vars(args.vars)

    try:
        engine = PipelineEngine(
            args.pipeline,
            run_vars=run_vars,
            extension_path=args.extensions,
        )
    except (FileNotFoundError, ValueError) as e:
        output = {"action": "error", "message": str(e), "step_name": None}
        print(json.dumps(output, indent=2))
        sys.exit(1)

    if args.status:
        try:
            status = engine.get_status()
            print(json.dumps(status, indent=2))
        except FileNotFoundError as e:
            print(json.dumps({"action": "error", "message": str(e)}, indent=2))
            sys.exit(1)
        return

    result = None
    if args.result:
        try:
            result = json.loads(args.result)
        except json.JSONDecodeError as e:
            print(json.dumps({
                "action": "error",
                "message": f"Invalid JSON in --result: {e}",
                "step_name": None,
            }, indent=2))
            sys.exit(1)
    elif args.result_file:
        result_path = Path(args.result_file)
        if not result_path.exists():
            print(json.dumps({
                "action": "error",
                "message": f"Result file not found: {args.result_file}",
                "step_name": None,
            }, indent=2))
            sys.exit(1)
        with open(result_path) as f:
            result = json.load(f)

    try:
        output = engine.execute(result)
        task_ops = output.get("task_ops", [])
        for op in task_ops:
            if op["op"] == "create":
                parts = [f'subject="{op["subject"]}"']
                if op.get("set_in_progress"):
                    parts.append(f'activeForm="{op["activeForm"]}"')
                    parts.append("set_in_progress=true")
                print(f'TaskCreate({", ".join(parts)})')
            elif op["op"] == "update":
                parts = [f'taskId="{op["taskId"]}"', f'status="{op["status"]}"']
                if "activeForm" in op:
                    parts.append(f'activeForm="{op["activeForm"]}"')
                print(f'TaskUpdate({", ".join(parts)})')
        if task_ops:
            print()
        print(output.get("instruction", ""))
        if output.get("type") == "error":
            sys.exit(1)
    except FileNotFoundError as e:
        print(f"Pipeline error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
