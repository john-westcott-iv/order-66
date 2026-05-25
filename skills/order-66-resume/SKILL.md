---
name: order-66-resume
description: "Resume a paused Order 66 pipeline."
model: claude-opus-4-6
allowed-tools:
  - "mcp__order-66__list_pipelines"
  - "mcp__order-66__execute_step"
  - Skill(order-66)
  - TaskCreate
  - TaskUpdate
---

# Order 66 Resume

Resume a paused Order 66 pipeline that was stopped via `allow_restart`.

## Execution

### Step 1: List Paused Pipelines

Call `mcp__order-66__list_pipelines(status="awaiting_restart")` to find paused pipelines.

If no paused pipelines exist, tell the user and stop.

### Step 2: Select Pipeline

If there is exactly one paused pipeline, use it automatically.

If there are multiple paused pipelines, present them to the user with:
- Pipeline name
- Run variables
- Current step
- Last updated time

Ask the user which one to resume.

### Step 3: Resume

Call `mcp__order-66__execute_step(pipeline_id="<selected-id>")` to resume the pipeline.

The engine will return the next instruction. Continue the normal Order 66 execution loop — apply task operations, execute instructions, call `execute_step` with results, repeat until terminal.
