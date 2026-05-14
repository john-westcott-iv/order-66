---
name: moff
description: "Create and validate Order 66 pipeline YAML files. Interactive builder walks you through creating a new pipeline step-by-step. Validator checks existing pipelines for structural correctness, module params, goto targets, and variable references."
argument-hint: "create | validate [pipeline-path]"
model: claude-opus-4-6
allowed-tools:
  - Agent
  - Read
  - Write
  - "Bash(python*)"
  - "Bash(cd:*)"
  - "Bash(echo:*)"
---

# Moff

Create and validate Order 66 pipeline YAML files. Moff is itself powered by Order 66 — it's a pipeline that creates pipelines.

## Commands

### `/moff create`

Interactive pipeline builder. Walks you through:
1. Pipeline name and description
2. Pipeline variables
3. Steps — module selection, params, modifiers
4. Validation with padawan linter
5. Writing the file

### `/moff validate [path]`

Validate an existing pipeline YAML. Checks:
- Module presence and required parameters
- Valid target values
- goto targets reference existing step names
- Duplicate step names
- Retry/until consistency
- Block/rescue/always structure
- Variable references (strict mode)

## Execution

Moff runs on Order 66. Parse the user's input to determine the mode:

- If the argument is `create` or empty: run the **create** pipeline
- If the argument is `validate` (optionally followed by a path): run the **validate** pipeline

### Create Mode

```bash
python3 .claude/skills/order-66/scripts/parse_orders.py \
  .claude/skills/moff/assets/create-pipeline.yml \
  --init --chain-code moff-create-$(date +%s)
```

Then follow the standard Order 66 orchestrator loop (see Order 66 SKILL.md).

### Validate Mode

If the user provided a path, set it as a variable before running. Otherwise the pipeline will prompt for it.

```bash
python3 .claude/skills/order-66/scripts/parse_orders.py \
  .claude/skills/moff/assets/validate-pipeline.yml \
  --init --chain-code moff-validate-$(date +%s)
```

Then follow the standard Order 66 orchestrator loop.

## Cross-References

- **Pipeline engine**: `.claude/skills/order-66/SKILL.md`
- **Padawan linter**: `.claude/skills/order-66/scripts/order66/padawan.py`
- **Create pipeline**: `.claude/skills/moff/assets/create-pipeline.yml`
- **Validate pipeline**: `.claude/skills/moff/assets/validate-pipeline.yml`
