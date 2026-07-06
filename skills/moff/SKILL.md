---
name: moff
description: "Create and validate Order 66 pipeline YAML files."
argument-hint: "[create] | validate [pipeline-path]"
model: claude-opus-4-6
allowed-tools:
  - Skill(order-66)
  - "mcp__plugin_order-66_order-66__get_schema"
  - "mcp__plugin_order-66_order-66__validate_pipeline"
---

# Moff

Create and validate Order 66 pipeline YAML files. Powered by Order 66.

## CRITICAL: Order 66 Dependency

If Order 66 is not installed or its MCP tools are unavailable, this is a **CRITICAL** error. Tell the user immediately and stop — do not attempt to proceed.

## Execution

Parse the user's input to determine the mode, then invoke Order 66 with the appropriate pipeline.

### Create Mode

If the argument is `create` or empty:

```
Skill(order-66, "pipeline: moff-create")
```

### Validate Mode

If the argument is `validate` (optionally followed by a path):

```
Skill(order-66, "pipeline: moff-validate")
```
