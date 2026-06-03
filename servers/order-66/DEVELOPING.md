# Developing Order 66

Guide for making changes to the Order 66 MCP server, its engine, and
the skills that drive it.

## Architecture

```
harness/servers/order-66/
  server.py              # MCP server — exposes tools to Claude Code
  order66/               # Engine package
    engine.py            # Pipeline executor — steps, state, crash recovery
    resolver.py          # Jinja2 variable resolution
    extensions.py        # Extension merging (steps_append, steps_prepend, etc.)
    inquisitor.py        # Pipeline YAML linter/validator
    negotiation_tracker.py
    state.py             # State persistence
    utils.py
    modules/             # Step type handlers
      base.py            # Base class for modules
      bash.py            # bash: steps
      evaluate.py        # evaluate: steps (conditionals)
      mcp_tool.py        # mcp_tool: steps
      message.py         # message: steps
      negotiations.py    # negotiations: steps (multi-turn)
      prompt_user.py     # prompt_user: steps
      skill.py           # skill: steps
      allow_restart.py   # allow_restart: steps
  pipelines/             # Bundled pipeline YAMLs (ship with the server)
  tests/
    test_server.py       # MCP tool tests (call functions directly)
    scripts/order66/     # Engine + module unit tests
  pyproject.toml
```

### Source vs Installed

The source lives in `harness/servers/order-66/`. At install time (via
`atat setup` or the plugin system), it gets copied to
`~/.claude/servers/order-66/`. The MCP server runs from the installed
location.

**After making changes, you must sync to the installed location:**

```bash
cp harness/servers/order-66/server.py ~/.claude/servers/order-66/server.py
```

Then restart the MCP server (kill the process; Claude Code relaunches
it on the next tool call) or restart the Claude Code session.

### Skills

Skills that interact with Order 66 live in `harness/skills/` and are
installed to `~/.claude/skills/`. The same sync-and-restart pattern
applies:

```bash
cp harness/skills/order-66/SKILL.md ~/.claude/skills/order-66/SKILL.md
```

Skills only need a session restart to reload — no process to kill.

## Two types of changes

### MCP server changes (server.py, order66/)

These are changes to the tools that Claude Code calls: adding a new
tool, modifying tool output, changing discovery/resolution logic, or
modifying the engine.

**Workflow:**

1. Edit the source files in `harness/servers/order-66/`
2. Add or update tests in `tests/`
3. Run the test suite (see below)
4. Sync `server.py` (and any changed `order66/` files) to
   `~/.claude/servers/order-66/`
5. Kill the running MCP server process:
   ```bash
   ps aux | grep order-66 | grep -v grep
   kill <pid>    # kill the uv parent process
   ```
6. If you added a **new tool**: restart the Claude Code session
   (`/exit` + relaunch) — tool discovery is cached per session
7. If you modified an **existing tool**: killing the process is enough;
   the server restarts on the next tool call

### Skill changes (SKILL.md)

These are changes to how Claude Code invokes Order 66: adding new
modes, changing allowed-tools, modifying execution instructions.

**Workflow:**

1. Edit the source in `harness/skills/<skill-name>/SKILL.md`
2. Copy to `~/.claude/skills/<skill-name>/SKILL.md`
3. Restart the Claude Code session — skills are loaded at session start

**If your skill change depends on a new MCP tool**, do the MCP change
first, sync + restart, then do the skill change.

## Adding a new MCP tool

1. Add the function to `server.py` with the `@mcp.tool()` decorator
2. Write tests in `tests/test_server.py` — tests call the function
   directly (no MCP transport needed)
3. Add the tool name to `allowed-tools` in any skills that need it
   (e.g., `harness/skills/order-66/SKILL.md`)
4. Sync both `server.py` and the skill SKILL.md to their installed
   locations
5. Restart the Claude Code session (new tools require full restart)

## Running tests

The test suite stubs out the `mcp` package and calls server functions
directly. pytest is not in the project dependencies — inject it at
run time:

```bash
cd harness/servers/order-66
uv run --with pytest python -m pytest tests/test_server.py -v
```

For engine/module tests:

```bash
cd harness/servers/order-66
uv run --with pytest python -m pytest tests/scripts/ -v
```

All tests:

```bash
cd harness/servers/order-66
uv run --with pytest python -m pytest tests/ -v
```

### Test isolation

The `_isolate` fixture in `test_server.py` patches `STATE_DIR`,
`BUNDLED_PIPELINES`, and `SCAN_ROOTS` to temp directories and clears
the engine cache. Tests use `_write_pipeline()` and
`_simple_pipeline()` helpers to create test fixtures. Follow this
pattern for new tests.

## Pipeline discovery

The `_discover()` function in `server.py` scans for pipeline YAMLs:

- **Bundled pipelines**: `harness/servers/order-66/pipelines/*.yml`
- **Scan roots**: `~/.claude/` and `/sandbox/`, recursively matching
  `**/pipelines/*.yml` and `**/pipelines/*.yaml`
- **Extensions**: same roots, matching `**/extensions/*.yml` and
  `**/extensions/*.yaml`

A YAML file is a valid pipeline if it has both `pipeline:` (a mapping)
and `steps:` top-level keys. Files with `steps:` but missing or
malformed `pipeline:` are reported as near-misses.

When multiple pipelines share the same stem name:
- Bundled always wins (no conflict)
- Two non-bundled with the same name → conflict (error on start)

## Pipeline YAML metadata

The `pipeline:` block supports these fields used by tooling:

```yaml
pipeline:
  name: Human-Readable Name    # display_name in list output
  description: >-              # shown by list_available_pipelines
    What this pipeline does.
```

Always include both `name` and `description` in new pipelines.
