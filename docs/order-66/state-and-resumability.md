# State and Resumability

Order 66 persists pipeline state to disk so runs can be interrupted and
resumed across Claude Code sessions.

## State Files

State is stored in `~/.config/order-66/` as JSON files. Each file is named
with a hash derived from the pipeline path, run variables, and (if active)
the merged extension content:

```text
~/.config/order-66/a1b2c3d4e5f6g7h8.state.json
```

A state file contains:

| Field | Description |
|-------|-------------|
| `pipeline_hash` | SHA-256 of the pipeline file content |
| `position` | Current step index and loop state |
| `variables` | All pipeline, run, and registered variables |
| `block_stack` | Active block/rescue/always frames |
| `retry_counters` | Remaining retries per step |
| `history` | Log of completed steps with results and timestamps |
| `iterations` | Total engine iterations (for safety limit) |
| `status` | `running`, `paused`, `awaiting_restart`, `complete`, or `error` |
| `created_at` | ISO timestamp of pipeline start |
| `updated_at` | ISO timestamp of last state write |

## What Changes the Hash

The state filename hash is deterministic. The same inputs always produce the
same hash:

| Input | Effect |
|-------|--------|
| Pipeline file path (resolved) | Different path = different state |
| Run variables | Different `--vars` = different state |
| Merged pipeline content | Active extension changes the hash |

This means you can run the same pipeline with different variables concurrently
— each run gets its own state file.

## Resume vs Restart

When the engine detects an existing state file, it checks the status:

| Status | Behavior |
|--------|----------|
| `running` or `paused` | Prompts: "Resume or start over?" |
| `awaiting_restart` | Prompts: "Resume or start over?" |
| `error` | Prompts: "Resume from failed step or start over?" |
| `complete` | Deletes old state, starts fresh (with a notice) |

Respond with `{"decision": "resume"}` to continue from where the pipeline
stopped, or `{"decision": "restart"}` to delete the state and start over.

### `allow_restart` Flow

The `allow_restart` module is designed for pipelines that need to pause between
sessions (e.g., waiting for a PR review):

1. Step executes `allow_restart` — state is saved, status set to
   `awaiting_restart`, step index advances past the restart point
2. Orchestrator exits the session
3. User returns and runs the pipeline again
4. Engine finds existing state with `awaiting_restart` status
5. Engine prompts: resume or restart
6. On resume, execution continues from the step after `allow_restart`

## Iteration Safety Limit

The engine tracks total iterations (each call to `_next_instruction`
increments the counter). If iterations exceed `max_iterations` (default 200),
the pipeline errors with:

```text
Safety limit reached: 200 iterations. Pipeline may have an infinite loop.
Set pipeline.max_iterations to increase the limit.
```

This catches infinite loops from unguarded backward gotos or pathological retry
configurations. Override it in the pipeline metadata:

```yaml
pipeline:
  max_iterations: 500
```

## Progress Tracking

On each call to `parse_orders.py`, the first line of output is:

```text
PROGRESS:{"completed":[...],"current":"Step Name","upcoming":[...],"step_index":3,"total_steps":10}
```

| Field | Description |
|-------|-------------|
| `completed` | Last 2 completed steps with name and status |
| `current` | Name of the step about to execute |
| `upcoming` | Next 2 step names (estimates — may be skipped) |
| `step_index` | Current position in the step list |
| `total_steps` | Total number of steps |

The orchestrator uses this to maintain a task list showing the user what's
running, what finished, and what's coming next.

## CLI Status Check

Check the current state without advancing the pipeline:

```bash
python3 skills/order-66/scripts/parse_orders.py pipeline.yml \
  --vars '{"key": "value"}' --status
```

Returns JSON with status, current step, position, and timestamps.
