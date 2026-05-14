---
name: moff
description: "Create and validate Order 66 pipeline YAML files."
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

Create and validate Order 66 pipeline YAML files. Powered by Order 66.

## Execution

Parse the user's input to determine the mode, then run the appropriate pipeline via Order 66. Follow the standard Order 66 orchestrator loop described in `.claude/skills/order-66/SKILL.md`.

### Create Mode

If the argument is `create` or empty:

```bash
python3 .claude/skills/order-66/scripts/parse_orders.py \
  .claude/skills/moff/assets/create-pipeline.yml \
  --init --chain-code moff-create-$(date +%s)
```

### Validate Mode

If the argument is `validate` (optionally followed by a path):

```bash
python3 .claude/skills/order-66/scripts/parse_orders.py \
  .claude/skills/moff/assets/validate-pipeline.yml \
  --init --chain-code moff-validate-$(date +%s)
```
