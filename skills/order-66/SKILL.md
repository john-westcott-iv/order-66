---
name: order-66
description: "Data-driven pipeline engine for Claude Code skills. Reads Ansible-inspired YAML pipeline definitions and issues plain English instructions to the orchestrator. All control flow is deterministic Python — the orchestrator just does what it's told."
argument-hint: "pipeline: <path> [vars: {JSON}]"
model: claude-opus-4-6
allowed-tools:
  - "Bash(python3*)"
  - Read
  - Write
  - Agent
  - Skill
---

# Order 66

Data-driven pipeline engine. All control flow is deterministic Python — you cannot skip phases because you don't know what they are.

## Input

Parse the skill argument for:
- `pipeline:` — path to the pipeline YAML file
- `vars:` — (optional) JSON object of run variables

## Execution

### Step 1: Call parse_orders.py

```bash
python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline> --vars '<json>'
```

Read the plain English instruction from stdout.

### Step 2: Orchestrator Loop

1. **Read the instruction** from stdout — it tells you exactly what to do. Instructions start with `[Step: <name>]` — extract the step name.
2. **Do what it says** — invoke a skill, spawn an agent, ask the user, display a message, etc.
3. **Write your result** to a unique temp file as JSON: `{"status": "success", "result": <output>}`
4. **Call parse_orders.py again** with the result. Use the step name as the Bash tool description so the user sees the step name instead of the raw command:
   ```bash
   # description: "Execute: <step name>"
   python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline> --vars '<json>' --result-file <temp-file>
   ```
5. **Read the next instruction** and repeat

**Bash description rule**: Every call to `parse_orders.py` MUST set the Bash tool `description` to `"Execute: <step name>"` where `<step name>` comes from the `[Step: ...]` prefix in the previous instruction. For the initial call (no previous step), use `"Initialize pipeline"`.

### Step 3: Terminal Instructions

When the instruction says the pipeline is complete, errored, or needs to exit for a restart — follow those instructions and stop the loop.
