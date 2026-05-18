---
name: order-66
description: "Data-driven pipeline engine for Claude Code skills. Reads Ansible-inspired YAML pipeline definitions and issues plain English instructions to the orchestrator. All control flow is deterministic Python — the orchestrator just does what it's told."
argument-hint: "pipeline: <path> [vars: {JSON}] [extensions: <path>]"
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
- `extensions:` — (optional) path to an extension YAML file (overrides auto-discovery)

## Execution

### Step 1: Call parse_orders.py

```bash
python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline> --vars '<json>' [--extensions <path>]
```

If `extensions:` was provided, pass `--extensions <path>`. Otherwise, auto-discovery checks for installed extensions at `.claude/extensions/<skill-name>.yml` (project-local) then `~/.claude/extensions/<skill-name>.yml` (user-global).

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

## Extensions

Extensions modify a base pipeline without forking it. They are YAML files with three optional keys:

- `pre_skill_steps` — steps prepended to the pipeline
- `extensions` — step-level modifications (skip, override, inject pre/post steps)
- `post_skill_steps` — steps appended to the pipeline

### Auto-Discovery

Before every run, Order 66 checks for an installed extension:
1. `.claude/extensions/<skill-name>.yml` (project-local)
2. `~/.claude/extensions/<skill-name>.yml` (user-global)

Use `/bad-batch` to manage extension installation.

### Extension Entry Format

```yaml
extensions:
  - extend: "Step Name"       # case-insensitive match
    step:
      skip: true              # replace step with skip message
      overrides:              # deep-merge onto step (mutually exclusive with skip)
        retries: 6
    pre_steps:                # inject before target step
      - name: "Setup"
        bash: {command: "setup.sh"}
    post_steps:               # inject after target step
      - name: "Cleanup"
        bash: {command: "cleanup.sh"}
```
