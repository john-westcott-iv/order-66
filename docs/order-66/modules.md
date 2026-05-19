# Module Reference

Every step in a pipeline uses exactly one module. Each module has required
parameters, a default execution target, and generates plain English
instructions for the orchestrator.

## Module Summary

| Module | Required Params | Default Target | Description |
|--------|----------------|----------------|-------------|
| `bash` | `command` | `orders` | Run a shell command |
| `skill` | `name` | `orchestrator` | Invoke a Claude Code skill |
| `evaluate` | `prompt` | `orchestrator` | Ask the LLM to reason and return structured JSON |
| `message` | `text` | `user` | Display text to the user (no response needed) |
| `prompt_user` | `message` | `user` | Ask the user a question and wait for a response |
| `allow_restart` | `message` | `orders` | Save state and exit; resume on next run |

## Execution Targets

The `target` modifier overrides where a step executes:

| Target | Meaning |
|--------|---------|
| `orders` | Executed internally by the engine (no orchestrator round-trip) |
| `orchestrator` | Executed by the main Claude Code session |
| `sub_agent` | Executed in a spawned Agent |
| `user` | Presented to the user for interaction |

When a module's default target is `orders`, the engine runs it internally and
advances to the next step without returning to the orchestrator. This is why
`bash` steps appear to be "skipped" — they execute silently inside the engine.

## `bash`

Run a shell command. Default target is `orders` (runs internally).

```yaml
- name: Check repo status
  bash:
    command: git status --porcelain
  register: git_status
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `command` | Yes | Shell command to execute |

When running internally (`target: orders`), the command executes via
`subprocess.run` with a 3600-second timeout. Stdout is parsed as JSON if
possible. The result includes `status`, `result`, and on failure, `error` and
`returncode`.

To have the orchestrator run the command instead (e.g., for commands that need
tool permissions):

```yaml
- name: Run tests
  bash:
    command: pytest tests/ -v
  target: orchestrator
```

## `skill`

Invoke a Claude Code skill.

```yaml
- name: Run code review
  skill:
    name: code-review
  vars:
    pr_url: "{{ pr_info.url }}"
  register: review_result
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `name` | Yes | Skill name (invoked as `/name`) |

Step-level `vars` are passed to the skill. Use `target: sub_agent` to run the
skill in a separate Agent:

```yaml
- name: Heavy analysis
  skill:
    name: deep-analysis
  target: sub_agent
```

## `evaluate`

Ask the LLM to reason about data and return structured JSON.

```yaml
- name: Assess risk
  evaluate:
    prompt: >-
      Given the PR changes: {{ pr_info }}
      Assess the risk level of merging this PR.
    response:
      risk_level: "string - low, medium, or high"
      reason: "string - explanation"
  register: risk
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `prompt` | Yes | The reasoning prompt (Jinja2-resolved) |
| `response` | No | Schema of expected response fields |

When `response` is provided, the instruction includes "Respond with JSON
containing the following fields:" followed by the field names and descriptions.

## `message`

Display text to the user. No response is expected — the orchestrator shows the
message and immediately returns a success result.

```yaml
- name: Status update
  message:
    text: "Pipeline is halfway done. {{ completed }} steps finished."
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `text` | Yes | Text to display (Jinja2-resolved) |

## `prompt_user`

Ask the user a question and wait for their response. The orchestrator must not
answer on the user's behalf.

```yaml
- name: Confirm deployment
  prompt_user:
    message: "Deploy to production?"
    response:
      confirmed: "boolean"
      environment: "string - which environment"
  register: deploy_answer
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `message` | Yes | Question to ask (Jinja2-resolved) |
| `response` | No | Schema of expected response fields |

## `allow_restart`

Save the pipeline state and tell the orchestrator to exit. On the next
invocation, the pipeline resumes from the step after `allow_restart`.

```yaml
- name: Pause for PR review
  allow_restart:
    message: >-
      PR created. Come back after the review is complete
      and run the pipeline again to continue.
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `message` | Yes | Message to display before exiting |

The engine sets the pipeline status to `awaiting_restart`. On the next run, it
detects the existing state and offers to resume or start over.
