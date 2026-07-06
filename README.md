# Order 66

A data-driven pipeline engine for Claude Code, implemented as an MCP server with companion skills.

## Overview

Order 66 executes YAML-defined pipelines through Claude Code, providing:

- **Declarative pipelines** — define multi-step workflows in YAML with Jinja2 templating
- **Modular step types** — bash, MCP tool calls, skill delegation, user prompts, and more
- **Control flow** — loops, conditionals, parallel execution, goto, retry, and block scoping
- **State management** — persistent state across steps with automatic resume on failure
- **Extension system** — extend pipelines with reusable step libraries

## Quick Start

See [docs/order-66/quick-start.md](docs/order-66/quick-start.md) for getting started.

## Documentation

Full documentation is available in the [docs/order-66/](docs/order-66/) directory.

## License

Apache License 2.0 — see [LICENSE](LICENSE) for details.
