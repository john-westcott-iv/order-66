---
name: order-66
description: "Data-driven pipeline engine for Claude Code skills. Reads Ansible-inspired YAML pipeline definitions and issues step-by-step JSON instructions to the orchestrator. All control flow (retries, conditionals, block/rescue/always, goto, loops, parallel) is deterministic Python — the orchestrator just executes what it's told."
argument-hint: "<pipeline.yml> --chain-code <identifier>"
model: claude-opus-4-6
allowed-tools:
  - "Bash(python3*)"
  - "Bash(cat*)"
  - Read
  - Agent
  - Skill
---

# Order 66

A data-driven pipeline engine that executes Ansible-inspired YAML workflow definitions. The orchestrator skill (e.g. storm-troopers) calls Order 66 with a pipeline YAML file and a chain-code identifier. Order 66 reads the YAML, manages state, and issues one instruction at a time via stdout JSON. The orchestrator executes each instruction and passes the result back.

## Why Order 66 Exists

Orchestrator skills written as SKILL.md prose have two problems:
1. **The LLM can skip phases** — observed in production when an orchestrator jumped from CI to Human Review, skipping code review entirely.
2. **Teams can't customize workflows** — changing a step requires forking the entire skill.

Order 66 solves both: control flow is deterministic Python (can't skip), and workflows are YAML files (copy and customize).

## How to Use

Any skill that orchestrates a workflow can become a thin wrapper around Order 66:

1. Define your workflow as a YAML pipeline file
2. In your SKILL.md, call `parse_orders.py` with `--init` and your pipeline file
3. Read the JSON instruction from stdout
4. Execute it (run skill, spawn agent, prompt user, etc.)
5. Call `parse_orders.py` again with `--result` or `--result-file`
6. Repeat until you get `{"action": "complete"}`

### CLI

```bash
# Start a new pipeline run
python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline.yml> --init --chain-code <id>

# Advance with a result (small)
python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline.yml> --chain-code <id> --result '<json>'

# Advance with a result (large, saves tokens)
python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline.yml> --chain-code <id> --result-file /tmp/result.json

# Resume after allow_restart or pause
python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline.yml> --chain-code <id>

# Check status without advancing
python3 .claude/skills/order-66/scripts/parse_orders.py <pipeline.yml> --chain-code <id> --status
```

### Chain Code

The `--chain-code` is a unique identifier for the pipeline run. It can be a JIRA key (`AAP-12345`), a URL (`https://issues.redhat.com/browse/AAP-12345`), or any string. URLs are canonicalized to extract the key. If two runs use the same chain-code, they share state — this enables resuming after `allow_restart`.

### State

State is stored at `~/.config/order-66/<chain-code>.state.json`. The orchestrator never sees this file. State includes: current position, all registered variables, retry counters, block stack, and execution history.

## Pipeline YAML Format

```yaml
pipeline:
  name: My Pipeline
  description: What this pipeline does

vars:
  max_retries: 3
  timeout: 3600

steps:
  - name: Step name
    <module>:
      <module params>
    target: orchestrator|sub_agent|orders|user  # optional override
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

### skill
Invoke a Claude Code skill. Default target: `orchestrator`. Use `target: sub_agent` for heavy work.

```yaml
- name: Get issue
  skill:
    name: aap-sdlc-harness:jira-integration
  vars:
    operation: get_issue
    jira_key: "{{ jira_key }}"
  register: issue_info
```

### bash
Run a shell command. Default target: `orders` (runs internally via subprocess, invisible to Claude). Use `target: orchestrator` if the command needs Claude's tool permissions.

```yaml
- name: Clone repo
  bash:
    command: "gh repo clone {{ repo }}"
  register: clone_result
```

### evaluate
Ask the LLM to reason and return structured JSON. Supports `response` schema — the engine appends it to the prompt automatically.

```yaml
- name: Review implementation
  evaluate:
    prompt: "Review the code against acceptance criteria..."
    response:
      satisfied: "boolean - meets requirements"
      reason: "string - explanation"
  register: review
```

### prompt_user
Ask the user for input and wait. Supports `response` schema.

```yaml
- name: Confirm takeover
  prompt_user:
    message: "Take over this story?"
    response:
      confirmed: "boolean"
  register: confirmation
```

### message
Display info to the user. No response expected.

```yaml
- name: Notify
  message:
    text: "Ready for review. PR: #{{ pr_number }}"
```

### allow_restart
Save state and exit. The pipeline resumes when called again with the same chain-code.

```yaml
- name: Wait for approval
  allow_restart:
    message: "Exiting. Re-run with same chain-code to resume."
```

## Container Types

### block / rescue / always

```yaml
- block:
    - name: Try this
      skill:
        name: risky-skill
      register: result
  rescue:
    - name: Handle failure
      evaluate:
        prompt: "Analyze the failure..."
  always:
    - name: Cleanup
      bash:
        command: "rm -rf /tmp/workspace"
```

### parallel

```yaml
- parallel:
    - name: Review PR
      skill:
        name: review-pr
      target: sub_agent
      register: review

    - name: Run DVT
      prompt_user:
        message: "Please run DVT..."
      register: dvt
```

## Control Flow

### when
Skip a step if the condition is false. Uses Jinja2 expressions.

### goto
Jump to a named step. Can be combined with `when` for conditional jumps.

```yaml
- name: Loop back on failure
  when: "{{ ci_result.status == 'failed' }}"
  goto: "Wait for CI"
```

### loop
Iterate over a list. Injects `item` and `loop` (index, first, last, length).

### retries / until
Retry a step up to N times until a condition is met. `on_retries_exhausted` controls behavior when retries run out.

## Instruction Protocol

### Instructions emitted (stdout JSON)

| Action | Fields | Description |
|--------|--------|-------------|
| `skill` | skill, target, vars | Invoke a skill |
| `bash` | command, target | Run a command (only if target != orders) |
| `evaluate` | prompt, target | LLM judgment call |
| `prompt_user` | message, target | Ask user for input |
| `message` | text, target | Display info |
| `parallel` | branches | Run multiple instructions concurrently |
| `allow_restart` | message | Save state and exit |
| `pause` | reason | Retries exhausted |
| `complete` | summary | Pipeline finished |
| `error` | message | Something went wrong |

### Result format (pass back via --result or --result-file)

```json
{"status": "success", "result": {...}}
{"status": "failure", "error": "..."}
{"status": "skipped", "reason": "..."}
```

## Orchestrator Loop Pattern

```
1. Call parse_orders.py --init --chain-code <id> <pipeline.yml>
2. Read JSON instruction from stdout
3. While action is not "complete", "error", or "allow_restart":
   a. Execute the instruction based on action + target
   b. Build result JSON
   c. Call parse_orders.py --chain-code <id> --result-file <path>
   d. Read next JSON instruction from stdout
4. If "allow_restart": inform user, exit
5. If "complete": report summary
6. If "error": report error
```
