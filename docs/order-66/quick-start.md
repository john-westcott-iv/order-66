# Quick Start

Get a pipeline running in 5 minutes.

## Prerequisites

- Python 3.11+
- `pyyaml` and `jinja2` (`pip install pyyaml jinja2`)
- Claude Code with the Order 66 skill installed

## Option 1: Create a Pipeline with Moff

The fastest way to build a pipeline is interactively:

```text
/moff create
```

Moff walks you through naming your pipeline, defining variables, and adding
steps. It validates the result and writes both the pipeline YAML and a
`SKILL.md` wrapper.

## Option 2: Write a Minimal Pipeline by Hand

Create a file at `.claude/skills/my-skill/assets/pipeline.yml`:

```yaml
pipeline:
  name: Hello World
  description: A minimal three-step pipeline

vars:
  greeting: hello

steps:
  - name: Greet the user
    message:
      text: "{{ greeting }}, world!"

  - name: Ask a question
    prompt_user:
      message: "What's your name?"
      response:
        name: "string - the user's name"
    register: answer

  - name: Say goodbye
    message:
      text: "Goodbye, {{ answer.name }}!"
```

This pipeline:

1. Displays a greeting (internal — no orchestrator round-trip needed)
2. Asks the user for their name and stores the response
3. Uses the stored name in a farewell message

## Run It

```text
/order-66 pipeline: .claude/skills/my-skill/assets/pipeline.yml
```

Or with runtime variables:

```text
/order-66 pipeline: .claude/skills/my-skill/assets/pipeline.yml vars: {"greeting": "hey"}
```

## What You'll See

On each call to `parse_orders.py`, the engine emits:

1. A `PROGRESS:` line with JSON showing completed, current, and upcoming steps
2. The step instruction in plain English

The orchestrator creates a task list from the progress data, executes the
instruction, writes the result to a temp file, and calls `parse_orders.py`
again with `--result-file`. This loop continues until the pipeline completes.

## Next Steps

- [Pipeline YAML Reference](pipeline-yaml.md) — full YAML format
- [Module Reference](modules.md) — all available step types
- [Control Flow](control-flow.md) — conditionals, loops, retries, error
  handling
