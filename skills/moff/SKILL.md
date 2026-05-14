---
name: moff
description: "Create and validate Order 66 pipeline YAML files."
argument-hint: "create | validate [pipeline-path]"
model: claude-opus-4-6
allowed-tools:
  - Skill(order-66)
  - Read
  - Write
---

# Moff

Create and validate Order 66 pipeline YAML files. Powered by Order 66.

## Execution

Parse the user's input to determine the mode, then invoke Order 66 with the appropriate pipeline.

### Create Mode

If the argument is `create` or empty:

```
Skill(order-66, "pipeline: .claude/skills/moff/assets/create-pipeline.yml chain-code: moff-create")
```

### Validate Mode

If the argument is `validate` (optionally followed by a path):

```
Skill(order-66, "pipeline: .claude/skills/moff/assets/validate-pipeline.yml chain-code: moff-validate")
```
