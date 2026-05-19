# Creating Pipelines

> **Why "Moff"?** A Moff is an Imperial governor who oversees the construction
> and administration of star systems. Moff oversees the construction of
> pipelines, guiding you through building them correctly.

There are two ways to create a pipeline: interactively with Moff, or by
writing the YAML by hand.

## Using Moff

### Create a Pipeline

```text
/moff create
```

Moff walks you through:

1. **Pipeline metadata** — skill name and description
2. **Output path** — where to write the YAML (defaults to
   `.claude/skills/<name>/assets/default-pipeline.yml`)
3. **Variables** — default key/value pairs for the pipeline
4. **Steps** — one at a time, choosing a module and filling in parameters
5. **Validation** — runs the Inquisitor linter; fixes errors automatically
6. **Write** — saves the pipeline YAML and generates a `SKILL.md` wrapper

The generated `SKILL.md` delegates to Order 66:

```markdown
---
name: my-skill
description: "What this skill does"
allowed-tools:
  - Skill(order-66)
---

# my-skill

## Execution

    Skill(order-66, "pipeline: .claude/skills/my-skill/assets/default-pipeline.yml")
```

### Validate a Pipeline

```text
/moff validate
```

Moff prompts for the pipeline path, runs the Inquisitor linter in strict mode,
and presents findings grouped by severity.

## Writing YAML by Hand

For simple pipelines or when you want precise control, write the YAML
directly. See [Pipeline YAML Reference](pipeline-yaml.md) for the full format.

A minimal pipeline:

```yaml
pipeline:
  name: My Pipeline

vars:
  default_branch: main

steps:
  - name: Step 1
    bash:
      command: echo "hello"
    register: result

  - name: Step 2
    message:
      text: "Output: {{ result }}"
```

## Inquisitor CLI

> **Why "Inquisitor"?** Inquisitors are Force-sensitive hunters who track down
> Jedi. The Inquisitor hunts down errors, invalid YAML, and structural
> problems in your pipelines.

For advanced validation beyond what Moff provides, use the Inquisitor directly:

```bash
# Basic validation
python3 -m order66.inquisitor pipeline.yml

# Strict mode (checks variable references)
python3 -m order66.inquisitor pipeline.yml --strict

# JSON output (for programmatic consumption)
python3 -m order66.inquisitor pipeline.yml --strict --json

# Validate an extension file
python3 -m order66.inquisitor --extensions ext.yml

# Cross-validate extension against a pipeline
python3 -m order66.inquisitor pipeline.yml --extensions ext.yml

# Dump module schema
python3 -m order66.inquisitor --schema
```

The Inquisitor checks for:

- Missing `steps` key
- Steps without a recognized module key
- Missing required module parameters (e.g., `bash` without `command`)
- Invalid `target` values
- Duplicate step names
- `goto` targets that don't exist
- Backward goto cycles (warns if unguarded, info if guarded by `when`)
- `retries` without `until` (and vice versa)
- Invalid `on_retries_exhausted` values
- Undefined variable references (strict mode only)
- `until` expressions that reference variables not registered by the step

## Best Practices

**Name every step.** Names are used in progress tracking, goto targets, error
messages, and extension matching. Unnamed steps generate linter warnings.

**Use unique names.** Duplicate step names cause linter errors and break goto
and extension targeting.

**Keep steps focused.** One module per step, one action per module. If a step
does multiple things, split it.

**Use `register` liberally.** Captured output makes later steps more useful.
Variable names should describe what they contain (`pr_info`, not `r1`).

**Guard backward gotos.** Always use `when` on a goto that jumps to an earlier
step. The Inquisitor warns about unguarded backward gotos because they create
infinite loops.

**Use `block`/`rescue` for risky steps.** If a step might fail and you need
cleanup or recovery, wrap it in a block structure rather than letting the
pipeline error out.
