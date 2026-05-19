# Jinja2 Templating

Order 66 uses Jinja2 to resolve variables in pipeline YAML. Any string value
containing `{{ }}` is treated as a template and rendered against the current
variable context.

## Variable Syntax

```yaml
vars:
  name: world

steps:
  - name: Greet
    message:
      text: "Hello, {{ name }}!"
```

### Nested Access

Access nested values with dot notation:

```yaml
- name: Show status
  message:
    text: "PR status: {{ pr_info.state }}, files: {{ pr_info.files | length }}"
```

### JSON Auto-Parsing

If a rendered template produces valid JSON, it is automatically parsed. This
means `"{{ some_bool }}"` resolves to `true` (boolean), not `"True"` (string).

## Variable Sources

Variables come from three sources, in order of precedence:

| Source | Set by | Precedence |
|--------|--------|------------|
| Run vars | `--vars '{"key": "value"}'` on the CLI | Highest |
| Registered vars | `register:` on completed steps | Middle |
| Pipeline vars | `vars:` at the top of the YAML | Lowest |

Run vars override pipeline vars with the same name. Registered vars are added
as steps complete and can override either.

## Built-In Variables

These variables are set automatically during execution:

| Variable | Available when | Description |
|----------|---------------|-------------|
| `item` | Inside a `loop` | The current loop item |
| `loop.index` | Inside a `loop` | 1-based iteration number |
| `loop.index0` | Inside a `loop` | 0-based iteration number |
| `loop.first` | Inside a `loop` | `true` on first iteration |
| `loop.last` | Inside a `loop` | `true` on last iteration |
| `loop.length` | Inside a `loop` | Total number of items |

## Filters

Standard Jinja2 filters work in templates:

```yaml
# Default value for missing variables
text: "{{ missing_var | default('fallback') }}"

# Join a list
text: "Repos: {{ repo_list | join(', ') }}"

# Length of a list
text: "{{ items | length }} items to process"
```

## Condition Expressions

The `when` and `until` modifiers accept Jinja2 expressions that evaluate to
boolean:

```yaml
# Simple variable check
when: "{{ enabled }}"

# Comparison
when: "{{ count > 3 }}"

# Negation
when: "{{ not result.failed }}"

# Compound
when: "{{ result.status == 'success' and result.score > 80 }}"
```

The expression is rendered as a Jinja2 template. The result string is checked:
`true`, `1`, `yes` are truthy; `false`, `0`, `no`, `none`, empty string are
falsy.

If a variable referenced in the expression is undefined, the condition
evaluates to `false`. The engine uses Jinja2's `StrictUndefined` mode but
catches `UndefinedError` and returns `false` rather than crashing.

## Step-Level Variables

Steps can define their own variables that are resolved before the module
executes:

```yaml
- name: Process PR
  skill:
    name: review
  vars:
    pr_title: "{{ pr_info.title }}"
    pr_body: "{{ pr_info.body }}"
```

Step vars are resolved against the current pipeline variable context and passed
to the module's instruction builder.
