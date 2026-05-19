# Control Flow

All control flow is resolved by the engine in deterministic Python before the
orchestrator sees any instruction. The orchestrator never makes branching
decisions.

## `when` — Conditional Execution

Skip a step when a Jinja2 expression evaluates to false.

```yaml
- name: Deploy
  skill:
    name: deploy
  when: "{{ confirmation.confirmed }}"
```

The expression is evaluated by rendering it as a Jinja2 template and checking
the result. Values `true`, `1`, `yes` are truthy; `false`, `0`, `no`, `none`,
empty string are falsy. If a referenced variable is undefined, the condition
evaluates to `false` (the step is skipped).

Skipped steps are recorded in history with `{"status": "skipped"}`.

## `loop` — Iteration

Execute a step once per item in a list.

```yaml
- name: Clone repos
  bash:
    command: "git clone {{ item }}"
  loop: "{{ repos }}"
  register: clone_result
```

Inside a looped step, two variables are available:

| Variable | Description |
|----------|-------------|
| `item` | The current item from the list |
| `loop.index` | 1-based iteration number |
| `loop.index0` | 0-based iteration number |
| `loop.first` | `true` on the first iteration |
| `loop.last` | `true` on the last iteration |
| `loop.length` | Total number of items |

If the `loop` expression resolves to a non-list value, it is wrapped in a
single-element list.

## `register` — Capture Output

Store a step's result in a named variable for use in later steps.

```yaml
- name: Get PR info
  bash:
    command: gh pr view 123 --json title,body
  register: pr_info

- name: Show title
  message:
    text: "PR title: {{ pr_info.title }}"
```

The `register` variable receives the `result` field from the step's JSON
response. If the response has no `result` field, the entire response is stored.

## `retries` / `until` — Retry Logic

Retry a step until a condition is met or retries are exhausted.

```yaml
- name: Wait for CI
  skill:
    name: check-ci
  register: ci
  retries: 5
  until: "{{ ci.passed }}"
  on_retries_exhausted: pause_for_user
```

| Field | Description |
|-------|-------------|
| `retries` | Maximum number of retry attempts |
| `until` | Jinja2 expression — stop retrying when true |
| `on_retries_exhausted` | `error` (default) or `pause_for_user` |

How it works:

1. The step executes and its result is registered
2. The `until` expression is evaluated against current variables
3. If true, retries end and the pipeline advances
4. If false, the retry counter decrements and the step re-executes
5. When retries hit zero: `error` marks the pipeline failed;
   `pause_for_user` pauses and waits for the next invocation

If `retries` is specified without `until`, retries never stop early (the
Inquisitor linter warns about this). If `until` is specified without
`retries`, it defaults to 3.

## `goto` — Named Jumps

Jump to a named step. Usually guarded by `when` to create conditional loops.

```yaml
- name: Fix issues
  skill:
    name: fixer
  register: fix_result

- name: Retry if needed
  when: "{{ not fix_result.all_fixed }}"
  goto: Fix issues

- name: Done
  message:
    text: "All issues fixed."
```

An unguarded `goto` that jumps backward creates an infinite loop. The engine
has a `max_iterations` safety limit (default 200) that catches this. The
Inquisitor linter detects both guarded and unguarded backward gotos and warns
accordingly.

If the goto target name doesn't exist, the engine errors immediately.

## `block` / `rescue` / `always` — Error Handling

Structured error handling inspired by Ansible.

```yaml
- block:
    - name: Risky operation
      skill:
        name: deploy
      register: deploy_result
    - name: Verify
      bash:
        command: curl -f https://app.example.com/health
  rescue:
    - name: Rollback
      skill:
        name: rollback
  always:
    - name: Notify
      skill:
        name: send-notification
      vars:
        status: "{{ deploy_result.status | default('unknown') }}"
```

| Section | Runs when |
|---------|-----------|
| `block` | Always (first) |
| `rescue` | A step in `block` returns `{"status": "failure"}` |
| `always` | Always, after `block` or `rescue` completes |

Execution flow:

1. Steps in `block` execute in order
2. If a step fails, execution jumps to `rescue` (if present) or `always`
3. After `rescue` completes, `always` runs (if present)
4. After the block structure, the pipeline continues with the next top-level
   step

Both `rescue` and `always` are optional.

## `parallel` — Concurrent Execution

Execute multiple steps concurrently.

```yaml
- parallel:
    - name: Lint
      bash:
        command: ruff check .
    - name: Type check
      bash:
        command: mypy src/
    - name: Tests
      bash:
        command: pytest tests/
```

The engine builds a single instruction asking the orchestrator to execute all
branches concurrently and return results as a JSON list. The orchestrator
typically uses the Agent tool to spawn parallel work.

## Combining Modifiers

Modifiers can be combined on a single step:

```yaml
- name: Process each repo
  skill:
    name: analyze-repo
  loop: "{{ repos }}"
  when: "{{ item.needs_analysis }}"
  register: analysis
  retries: 2
  until: "{{ analysis.complete }}"
```

Evaluation order: `when` is checked first (skip the whole step if false), then
`loop` sets up iteration, then the module executes, then `retries`/`until` are
evaluated, then `register` stores the result.
