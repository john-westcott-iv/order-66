---
name: order-66
description: "Data-driven pipeline engine for Claude Code skills. Reads Ansible-inspired YAML pipeline definitions and issues plain English instructions to the orchestrator. All control flow is deterministic Python — the orchestrator just does what it's told."
argument-hint: "pipeline: <name> [vars: {JSON}] | list | show: <name> [view: summary|visual|export]"
model: claude-opus-4-6
allowed-tools:
  - "mcp__plugin_order-66_order-66__start_pipeline"
  - "mcp__plugin_order-66_order-66__execute_step"
  - "mcp__plugin_order-66_order-66__list_pipelines"
  - "mcp__plugin_order-66_order-66__list_available_pipelines"
  - "mcp__plugin_order-66_order-66__show_pipeline"
  - "mcp__plugin_order-66_order-66__get_status"
  - "mcp__plugin_order-66_order-66__get_schema"
  - "mcp__plugin_order-66_order-66__validate_pipeline"
  - Read
  - Write
  - "Bash(mkdir *)"
  - Agent
  - Skill
  - TaskCreate
  - TaskUpdate
---

# Order 66

Data-driven pipeline engine. All control flow is deterministic Python — you cannot skip phases because you don't know what they are.

## CRITICAL — Two Rules You Must Follow

### Rule 1: Task Operations

Output from the MCP tools may contain a `task_ops` array in the JSON response.

1. Execute each task operation in order, exactly as written
2. For `"op": "create"`, call TaskCreate with the given subject and return the task ID in your next result as `"task_ids": {"<subject>": "<id>", ...}`
3. For `"op": "create"` with `set_in_progress: true`, immediately set the new task to in_progress with the given `activeForm`
4. For `"op": "update"`, call TaskUpdate with the given `taskId`, `status`, and optional `activeForm`
5. After all task operations, execute the step instruction

**Why**: The engine determines which tasks to create and update — you execute them mechanically.

### Rule 2: Never Read Pipeline YAMLs

Pipeline definitions are hosted inside the MCP server. Do NOT attempt to read, interpret, or reference pipeline YAML files directly. Only interact with pipelines through the MCP tools.

---

## Input

Parse the skill argument for one of:
- `list` — list all available pipeline definitions
- `pipeline:` — pipeline name (e.g. `moff-create`, `code-review`)
- `vars:` — (optional) JSON object of run variables

## Execution

### List Mode

If the argument is `list` (or empty with no pipeline specified):

Call `list_available_pipelines()` and present the results to the user as a table with columns: Name, Path, Has Extension. If there are conflicts or near-misses, show those in separate sections so the user can fix them.

Then stop — do not start a pipeline.

### Show Mode

If the argument matches `show: <pipeline-name>` with optional `view: summary|visual|export`:

Call `show_pipeline(name="<pipeline-name>", view="<view>")`.

- Default view is `summary` if not specified.
- `summary`: Displays structured pipeline overview (metadata, vars, steps with module types and details, modifiers).
- `visual`: Returns a Mermaid flowchart diagram of the pipeline flow.
- `export`: Returns the raw YAML content of the pipeline.

Then stop — do not start a pipeline.

### Step 1: Start the Pipeline

Call the MCP tool to start a new pipeline:

```
start_pipeline(name="<pipeline-name>", run_vars="<json>", cwd="<working-directory>")
```

- `name`: The pipeline name from the skill argument
- `run_vars`: JSON string of run variables (default `"{}"`)
- `cwd`: Current working directory for bash command execution (optional)

Parse the JSON response. Apply Rule 1 for any `task_ops` in the response.

### Step 2: Orchestrator Loop

1. **Read the response** — apply Rule 1 for task operations, then read the `instruction` field
2. **Do what the instruction says** — invoke a skill, spawn an agent, ask the user, display a message, etc.
3. **Call execute_step** with your result:
   ```
   execute_step(pipeline_id="<id>", previous_result="<json>")
   ```
   Where `previous_result` is a JSON string: `{"status": "success", "result": <output>}` or `{"status": "failure", "error": "<what went wrong>"}`
4. **Read the response** — apply Rule 1 for task operations, then execute the next step instruction
5. **Repeat** until terminal

### Handling Negotiations Steps

When the response `type` is `"negotiations"`, the step is a multi-turn conversation with the user. Do NOT treat it as a single-shot instruction.

1. **Read the instruction** — it contains a system context, a goal, a response schema, check-in rules, and exit conditions.
2. **Enter a conversation loop with the user:**
   - Adopt the system context as your persona for this conversation
   - Work toward the stated goal through natural dialogue
   - Track your turn count (one turn = one user message + one assistant response)
   - Apply the check-in rules described in the instruction (decay intervals, cadence resets)
3. **Watch for exit conditions** (user always decides):
   - The user says they want to move on (unprompted, at any time)
   - You infer the goal is met — ask the user to confirm before concluding
   - A periodic check-in fires — ask the user if they want to continue
4. **When the user confirms the conversation is done:**
   - If a response schema was provided, extract the structured data from the conversation
   - Call `execute_step` with `{"status": "success", "result": <extracted data or summary>}`
5. **Resume the normal orchestrator loop** — read the next response, apply Rule 1, continue.

**Do NOT** exit negotiations without user confirmation. You may suggest wrapping up, but only the user decides.

### Step 3: Terminal Instructions

When the response `type` is `complete`, `error`, or the instruction says to exit — follow those instructions and stop the loop.

## Extensions

Extensions modify a base pipeline without forking it. They are auto-discovered from `pipelines/` and `extensions/` directories. Use `/bad-batch` to manage extensions.
