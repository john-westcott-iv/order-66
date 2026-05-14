---
name: order-66
description: "Data-driven pipeline engine for Claude Code skills. Reads Ansible-inspired YAML pipeline definitions and issues step-by-step JSON instructions to the orchestrator. All control flow (retries, conditionals, block/rescue/always, goto, loops, parallel) is deterministic Python — the orchestrator just executes what it's told."
argument-hint: "pipeline: <path> chain-code: <identifier>"
model: claude-opus-4-6
allowed-tools:
  - "Bash(python3*)"
  - "Bash(cat*)"
  - Read
  - Write
  - Agent
  - Skill
---

# Order 66

Data-driven pipeline engine. Executes Ansible-inspired YAML workflow definitions step-by-step. All control flow is deterministic Python — the orchestrator cannot skip phases because it doesn't know what they are.

## Input

Parse the skill argument for:
- `pipeline:` — path to the pipeline YAML file
- `chain-code:` — unique identifier for this run

## Execution

### Step 1: Start or Resume

Check if a state file exists for the chain-code:

```bash
python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline> --chain-code <chain-code> --status
```

- If no state file exists (error): initialize a new run with `--init`
- If state file exists and status is `running`, `paused`, or `awaiting_restart`: resume without `--init`
- If state file exists and status is `complete` or `error`: initialize a new run with `--init`

Read the JSON instruction from stdout.

### Step 2: Orchestrator Loop

Repeat until the action is `complete`, `error`, or `allow_restart`:

1. **Read the JSON instruction** from parse_orders.py stdout
2. **Execute it** based on `action` and `target`:
   - `skill` + `orchestrator` → invoke the skill directly
   - `skill` + `sub_agent` → spawn an Agent to invoke the skill
   - `evaluate` + `orchestrator` → read the prompt, reason, respond with JSON
   - `prompt_user` + `user` → display message, collect response
   - `message` + `user` → display text (no response needed)
   - `parallel` → execute all branches concurrently, collect results as a list
3. **Build result JSON**: `{"status": "success", "result": <output>}` or `{"status": "failure", "error": "..."}`
4. **Write result** to `/tmp/order66-result.json`
5. **Call parse_orders.py** with the result:
   ```bash
   python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline> --chain-code <chain-code> --result-file /tmp/order66-result.json
   ```
6. **Read next instruction** and repeat

### Step 3: Handle Terminal Actions

- `complete` → report summary, done
- `error` → report error
- `allow_restart` → display message, exit (caller re-invokes with `resume` to continue)
- `pause` → retries exhausted, wait for user guidance, then call without `--result` to resume

## Pipeline YAML Format

```yaml
pipeline:
  name: My Pipeline
  description: What this pipeline does

vars:
  max_retries: 3

steps:
  - name: Step name
    <module>:
      <module params>
    target: orchestrator|sub_agent|orders|user
    vars:
      key: "{{ jinja2_template }}"
    register: result_var
    when: "{{ condition }}"
    loop: "{{ list_expression }}"
    retries: 3
    until: "{{ success_condition }}"
    on_retries_exhausted: pause_for_user|error
    goto: "Target step name"
```

## Modules

| Module | Default target | Description |
|--------|---------------|-------------|
| `skill` | orchestrator | Invoke a Claude Code skill |
| `bash` | orders | Run shell command (internally, invisible to Claude) |
| `evaluate` | orchestrator | LLM judgment with structured `response` schema |
| `prompt_user` | user | Ask user for input with optional `response` schema |
| `message` | user | Display info, no response |
| `allow_restart` | orders | Save state and exit |

## Containers

- **`block`** / `rescue` / `always` — sequential with error handling
- **`parallel`** — concurrent branches

## Control Flow

- **`when`** — conditional skip
- **`goto`** — jump to named step
- **`loop`** — iterate with `item`, `loop.index`, `loop.first`, `loop.last`
- **`retries`** / **`until`** — retry with counter

## Chain Code

Unique run identifier. Can be a JIRA key, URL, or any string. Canonicalized internally. Same chain-code = same state file = resume support.

## State

Stored at `~/.config/order-66/<chain-code>.state.json`. Internal to the engine — callers never see it.
