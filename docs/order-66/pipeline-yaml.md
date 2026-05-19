# Pipeline YAML Reference

A pipeline is a YAML file with three top-level keys.

## Top-Level Structure

```yaml
pipeline:                # Optional metadata
  name: My Pipeline
  description: What this pipeline does
  max_iterations: 200    # Safety limit (default 200)

vars:                    # Default variables
  timeout: 3600
  repo: ansible/jewel

steps:                   # Ordered list of steps
  - name: Step 1
    skill:
      name: my-skill
```

### `pipeline` (optional)

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `name` | string | — | Display name |
| `description` | string | — | Human-readable description |
| `max_iterations` | integer | 200 | Safety limit before the engine errors out |

### `vars`

Default variables available to all steps via Jinja2 templates. These are
merged with run vars passed via `--vars` on the command line. Run vars take
precedence over pipeline vars.

### `steps`

An ordered list of steps. Each step is a YAML mapping with a `name`, exactly
one module key, and optional modifiers.

## Step Structure

```yaml
- name: Descriptive step name     # Required (used in progress, goto targets)
  skill:                           # Module key (exactly one per step)
    name: my-skill
  vars:                            # Step-scoped variables (resolved via Jinja2)
    msg: "{{ greeting }} world"
  register: result_var             # Store step output in this variable
  when: "{{ some_condition }}"     # Skip if false
  loop: "{{ list_var }}"           # Iterate over a list
  retries: 3                       # Retry count
  until: "{{ result_var.ok }}"     # Stop retrying when true
  on_retries_exhausted: error      # "error" (default) or "pause_for_user"
  target: orchestrator             # Execution target override
```

### Module Keys

Each step must have exactly one module key: `bash`, `skill`, `evaluate`,
`message`, `prompt_user`, or `allow_restart`. See [Module
Reference](modules.md) for details.

### Modifiers

Modifiers are optional keys that change how a step executes. They work with
any module:

| Modifier | Purpose | See |
|----------|---------|-----|
| `when` | Conditional execution | [Control Flow](control-flow.md) |
| `loop` | Iterate over a list | [Control Flow](control-flow.md) |
| `register` | Capture output to a variable | [Control Flow](control-flow.md) |
| `retries` / `until` | Retry logic | [Control Flow](control-flow.md) |
| `goto` | Jump to a named step | [Control Flow](control-flow.md) |
| `target` | Override execution target | [Module Reference](modules.md) |
| `vars` | Step-scoped variables | [Jinja2 Templating](jinja-templating.md) |

### Containers

Two step types act as containers for other steps instead of using a module key:

```yaml
# Block/rescue/always — error handling
- block:
    - name: Try this
      skill: { name: risky }
  rescue:
    - name: Handle failure
      message: { text: "Recovering..." }
  always:
    - name: Cleanup
      bash: { command: "rm -f /tmp/scratch" }

# Parallel — concurrent execution
- parallel:
    - name: Branch A
      skill: { name: skill-a }
    - name: Branch B
      skill: { name: skill-b }
```

## Complete Example

```yaml
pipeline:
  name: Code Review Pipeline
  description: Fetch a PR, review it, post results

vars:
  review_output_dir: /tmp/reviews

steps:
  - name: Get PR details
    bash:
      command: gh pr view {{ pr_number }} --json title,body,files
    register: pr_info

  - name: Run code review
    skill:
      name: code-review
    vars:
      pr_data: "{{ pr_info }}"
    register: review_result

  - name: Ask user to confirm posting
    prompt_user:
      message: >-
        Review complete. Post the review to the PR?
      response:
        confirmed: "boolean"
    register: confirmation

  - name: Post review
    skill:
      name: post-review
    vars:
      review: "{{ review_result }}"
    when: "{{ confirmation.confirmed }}"

  - name: Done
    message:
      text: "Review complete for PR #{{ pr_number }}."
```
