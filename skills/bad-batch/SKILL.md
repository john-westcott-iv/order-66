---
name: bad-batch
description: "Manage Order 66 pipeline extensions. Discover, enable, and disable extensions from team extension packages."
argument-hint: "[status] | [enable <skill> <team> [--global]] | [disable <skill>]"
allowed-tools:
  - "Bash(find*)"
  - "Bash(cp*)"
  - "Bash(rm*)"
  - "Bash(mkdir*)"
  - "Bash(ls*)"
  - Read
---

# Bad Batch — Extension Manager

Manages Order 66 pipeline extensions. Extensions let teams customize base pipelines without forking them.

## Commands

### No arguments — list available extensions

Scan for all extension packages (skills matching `*-extensions` naming convention) and list their available extensions.

Search locations:
- `.claude/skills/*-extensions/assets/*.yml`
- `~/.claude/skills/*-extensions/assets/*.yml`

Display each available extension with its source package.

### `status` — show installed extensions

List currently installed extensions from:
- `.claude/extensions/*.yml` (project-local)
- `~/.claude/extensions/*.yml` (user-global)

### `enable <skill> <team>` — install an extension

1. Find the extension package: `<team>-extensions` skill
2. Locate the asset: `assets/<skill>.yml` within that package
3. If an extension already exists at the target location, prompt the user before overwriting
4. Copy to `.claude/extensions/<skill>.yml` (project-local by default)
5. With `--global`: copy to `~/.claude/extensions/<skill>.yml` instead
6. Create the target directory if it doesn't exist

### `disable <skill>` — remove an extension

1. Check `.claude/extensions/<skill>.yml` (project-local first)
2. If not found, check `~/.claude/extensions/<skill>.yml` (user-global)
3. Remove the file
4. Confirm removal

## Extension Package Convention

Teams ship a single skill containing all their extensions:

```
<team>-extensions/
  SKILL.md              # Informational — never invoked directly
  assets/
    storm-troopers.yml  # Extension for the storm-troopers pipeline
    pipeline-triage.yml # Extension for the pipeline-triage pipeline
```

The `-extensions` suffix is the discovery convention. bad-batch finds packages by scanning for skills matching this pattern.
