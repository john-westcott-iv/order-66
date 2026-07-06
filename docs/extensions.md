# Extensions

> **Why "extensions"?** In the Star Wars universe, clone troopers can be
> modified with specialized training and equipment without changing the base
> template. Extensions work the same way — they modify a base pipeline
> without forking it.

Extensions let teams customize pipelines they don't own. You can skip steps,
override parameters, or inject new steps before/after existing ones — all
without modifying the original pipeline YAML.

## Extension YAML Format

An extension file has three optional top-level keys:

```yaml
pre_skill_steps:           # Steps prepended to the pipeline
  - name: Team setup
    bash:
      command: ./setup.sh

extensions:                # Step-level modifications
  - extend: "Run Tests"
    step:
      overrides:
        retries: 6
    pre_steps:
      - name: Seed test data
        bash:
          command: ./seed.sh
    post_steps:
      - name: Collect coverage
        bash:
          command: coverage report

post_skill_steps:          # Steps appended to the pipeline
  - name: Team cleanup
    bash:
      command: ./cleanup.sh
```

## Extension Entries

Each entry in the `extensions` list targets a specific step by name:

| Field | Type | Description |
|-------|------|-------------|
| `extend` | string | Name of the step to modify (case-insensitive) |
| `step.skip` | boolean | Replace the step with a skip message |
| `step.overrides` | mapping | Deep-merge onto the target step |
| `pre_steps` | list | Steps injected before the target |
| `post_steps` | list | Steps injected after the target |

### Skip a Step

```yaml
extensions:
  - extend: "Deploy to Production"
    step:
      skip: true
```

The original step is replaced with a message:
`Step 'Deploy to Production' was skipped by extension 'my-ext'`

### Override Parameters

```yaml
extensions:
  - extend: "Run Tests"
    step:
      overrides:
        retries: 6
        bash:
          command: pytest tests/ -x --timeout=600
```

Overrides use deep merge: dict values merge recursively, scalar values replace.
The step `name` is immutable and cannot be overridden.

### Skip + Overrides

If both `skip` and `overrides` are set, `skip` wins. The Inquisitor linter
warns about this combination since the overrides have no effect.

### Inject Steps

```yaml
extensions:
  - extend: "Run Tests"
    pre_steps:
      - name: Start mock server
        bash:
          command: ./start-mock.sh
    post_steps:
      - name: Stop mock server
        bash:
          command: ./stop-mock.sh
```

`pre_steps` are inserted immediately before the target step. `post_steps` are
inserted immediately after. Both can be combined with `skip` or `overrides`.

## Name Matching

Step names are matched case-insensitively. The search is recursive — it finds
steps inside `block`, `rescue`, `always`, and `parallel` containers.

If an extension targets a step name that doesn't exist in the base pipeline,
the engine emits a warning and presents a prompt asking whether to proceed.

## Auto-Discovery

Before every run, Order 66 checks for an installed extension matching the
pipeline's skill name:

1. **Project-local**: `.claude/extensions/<skill-name>.yml`
2. **User-global**: `~/.claude/extensions/<skill-name>.yml`

The skill name is derived from the pipeline path by convention:
`.claude/skills/<skill-name>/assets/...` extracts `<skill-name>`.

First match wins. To override auto-discovery, pass `--extensions <path>` on
the CLI or `extensions: <path>` in the skill argument.

Use [Bad Batch](managing-extensions.md) to install and manage extensions.

## State Hash

When an extension is active, the merged pipeline content is included in the
state hash. This means:

- Changing the extension produces a different state file
- Removing an extension produces a different state file
- The same pipeline + extension combination always resumes from the same state

## Notification

When running with an extension, the engine injects a notification step at the
beginning of the pipeline:

```
NOTE: Pipeline is running with extension: my-ext
Extension source: .claude/extensions/my-skill.yml
```
