# Managing Extensions with Bad Batch

> **Why "Bad Batch"?** Clone Force 99 — the Bad Batch — is a squad of enhanced
> clones who operate outside the standard chain of command. Bad Batch manages
> extensions that operate outside the base pipeline, modifying behavior without
> changing the original.

Bad Batch discovers, installs, and removes Order 66 pipeline extensions.

## Commands

### List Available Extensions

```text
/bad-batch
```

Scans for extension packages (skills matching the `*-extensions` naming
convention) and lists their available extensions.

Search locations:

- `.claude/skills/*-extensions/assets/*.yml`
- `~/.claude/skills/*-extensions/assets/*.yml`

### Show Installed Extensions

```text
/bad-batch status
```

Lists currently installed extensions from:

- `.claude/extensions/*.yml` (project-local)
- `~/.claude/extensions/*.yml` (user-global)

### Enable an Extension

```text
/bad-batch enable <skill> <team>
```

Installs an extension from a team's extension package:

1. Finds the extension package: `<team>-extensions` skill
2. Locates the asset: `assets/<skill>.yml` within that package
3. Copies to `.claude/extensions/<skill>.yml` (project-local)

If an extension already exists at the target location, Bad Batch prompts
before overwriting.

For user-global installation:

```text
/bad-batch enable <skill> <team> --global
```

This copies to `~/.claude/extensions/<skill>.yml` instead.

### Disable an Extension

```text
/bad-batch disable <skill>
```

Removes the extension file. Checks project-local first, then user-global.

## Extension Package Convention

Teams ship extensions as a single skill containing all their customizations:

```text
<team>-extensions/
  SKILL.md              # Informational — never invoked directly
  assets/
    storm-troopers.yml  # Extension for the storm-troopers pipeline
    pipeline-triage.yml # Extension for the pipeline-triage pipeline
```

The `-extensions` suffix is the discovery convention. Bad Batch finds packages
by scanning for skills matching this pattern.

## Creating Your Own Extension Package

1. Create a skill directory: `.claude/skills/<team>-extensions/`
2. Add a `SKILL.md` describing the package (it won't be invoked directly)
3. Create `assets/` with one YAML file per pipeline you want to extend
4. Each YAML file follows the [extension format](extensions.md)

Example `assets/code-review.yml`:

```yaml
pre_skill_steps:
  - name: Team lint check
    bash:
      command: ./team-lint.sh

extensions:
  - extend: "Run Review"
    step:
      overrides:
        retries: 5
    post_steps:
      - name: Post to team channel
        skill:
          name: slack-send
        vars:
          channel: "#team-reviews"
```

Team members install it with:

```text
/bad-batch enable code-review <team>
```
