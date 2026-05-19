---
name: moff
description: "Create and validate Order 66 pipeline YAML files."
argument-hint: "create | validate [pipeline-path]"
model: sonnet
allowed-tools:
  - Skill(order-66)
---

# Moff

Create and validate Order 66 pipeline YAML files. Powered by Order 66.

## Execution

First, verify that the order-66 skill is available. If it is not installed, display this error and stop:

```
Error: Order 66 skill not found. Moff requires the order-66 skill to be installed.
```

Parse the user's input to determine the mode, then invoke Order 66 with the appropriate pipeline.

### Create Mode

If the argument is `create` or empty:

```
Skill(order-66, "pipeline: skills/moff/assets/create-pipeline.yml")
```

### Validate Mode

If the argument is `validate` (optionally followed by a path):

```
Skill(order-66, "pipeline: skills/moff/assets/validate-pipeline.yml")
```
