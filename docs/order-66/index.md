# Order 66

> **Why "Order 66"?** In Star Wars, Order 66 is the Emperor's directive that
> clone troopers execute without question. The Order 66 engine works the same
> way — it issues step-by-step instructions that the orchestrator executes
> without deviation. All control flow is deterministic Python; the
> orchestrator can't skip or reinterpret steps because it doesn't know what
> comes next.

## What It Does

Order 66 is a data-driven pipeline engine for Claude Code skills. You write an
Ansible-inspired YAML pipeline that defines the steps of a workflow, and the
engine feeds those steps one at a time to a Claude Code orchestrator as plain
English instructions.

This means:

- **Workflows are declarative** — define *what* should happen in YAML, not how
  to prompt Claude
- **Control flow is deterministic** — conditionals, loops, retries, and error
  handling are all resolved by Python before the orchestrator sees anything
- **Pipelines are portable** — any skill can ship a pipeline YAML and get the
  same behavior every time

## The Three Tools

```mermaid
graph LR
    A[Moff] -->|creates| B[Pipeline YAML]
    B -->|executed by| C[Order 66]
    D[Bad Batch] -->|extends| B
```

| Tool | Purpose |
|------|---------|
| **Order 66** | The engine. Reads pipeline YAML and emits step instructions. |
| **Moff** | The builder. Interactive pipeline creator and validator. |
| **Bad Batch** | The extension manager. Installs, lists, and removes pipeline extensions. |

## Start Here

| I want to... | Read |
|---|---|
| Get running in 5 minutes | [Quick Start](quick-start.md) |
| Understand the YAML format | [Pipeline YAML Reference](pipeline-yaml.md) |
| See what modules are available | [Module Reference](modules.md) |
| Learn about conditionals, loops, retries | [Control Flow](control-flow.md) |
| Use variables and Jinja2 templates | [Jinja2 Templating](jinja-templating.md) |
| Customize a pipeline without forking it | [Extensions](extensions.md) |
| Build a pipeline from scratch | [Creating Pipelines](creating-pipelines.md) |
| Install or manage extensions | [Managing Extensions](managing-extensions.md) |
| Understand state files and resume behavior | [State & Resumability](state-and-resumability.md) |
