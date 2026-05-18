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
  - TaskCreate
  - TaskUpdate
---

# Order 66

Data-driven pipeline engine. All control flow is deterministic Python — you cannot skip phases because you don't know what they are.

## CRITICAL — Two Rules You Must Follow

### Rule 1: Bash Description

EVERY call to `parse_orders.py` MUST include a `description` parameter on the Bash tool. Never call it without one.

- **Initial call** (no previous step): `description: "Initialize pipeline"`
- **Subsequent calls**: `description: "Execute: <step name>"` where `<step name>` comes from the `[Step: ...]` prefix in the previous instruction

**Why**: Without a description, the user sees a long `python3 /path/to/parse_orders.py ...` command that tells them nothing about what's happening. The description shows them which pipeline step is running at a glance.

### Rule 2: Task Progress from PROGRESS Line

The first line of `parse_orders.py` output starts with `PROGRESS:` followed by JSON. You MUST parse it and manage tasks BEFORE executing the step instruction.

The JSON contains: `completed` (list of `{"name", "status"}`), `current` (string), `upcoming` (list of strings).

**Why**: The task list gives the user real-time visibility into pipeline progress — they can see which steps completed, what's running now, and how far along they are. Without it, the user has no way to tell if the pipeline is stuck or how much work remains. This is essential for user confidence during long-running pipelines.

**On every call to parse_orders.py, do this immediately after reading the output:**

1. If any step in `completed` has a task you created that is still in_progress, mark it completed with TaskUpdate
2. Call TaskCreate with `subject` set to `current` and `activeForm` set to `current`, then immediately call TaskUpdate to set it to `in_progress`
3. Do NOT create tasks for `upcoming` — they are estimates and may be skipped

**Then** execute the step instruction that follows the PROGRESS line.

---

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

Read the output from stdout. The first line is `PROGRESS:{json}` — apply Rule 2 above. The remaining lines are the step instruction.

### Step 2: Orchestrator Loop

1. **Read the output** — first line is PROGRESS (apply Rule 2), rest is the step instruction starting with `[Step: <name>]`
2. **Do what the instruction says** — invoke a skill, spawn an agent, ask the user, display a message, etc.
3. **Write your result** to a unique temp file as JSON: `{"status": "success", "result": <output>}`
4. **Call parse_orders.py again** with the result (apply Rule 1 for description):
   ```bash
   python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline> --vars '<json>' --result-file <temp-file>
   ```
5. **Read the output** — apply Rule 2 for the PROGRESS line, then execute the next step instruction
6. **Repeat** until terminal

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
