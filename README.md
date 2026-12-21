# aishell — a shell for your AI

**Connect an AI agent to a persistent, self-hosted Linux environment through the Model Context Protocol (MCP).**

aishell lets an agent run commands, work with files and maintain interactive sessions on infrastructure you control. Unlike a temporary execution sandbox, the environment persists between conversations: installed tools, project files and long-running processes remain available.

The project is designed for developers and researchers who want AI-assisted automation integrated with their own tools, workflows and infrastructure. It is developed and used in my own daily workflows.

## What you can do

- Execute Linux commands and receive their output and exit status.
- Start and monitor long-running jobs in persistent [tmux](https://github.com/tmux/tmux) sessions that you can also inspect over SSH.
- Send input files to the server and retrieve generated artifacts through time-limited download links.
- Return small supported images directly as MCP content for inspection by the agent.
- Inspect command history and output in a browser-based log viewer.
- Give different authorized users access to separate Unix accounts, with permissions controlled by OAuth scopes.

### Example workflow

Ask an agent to analyze a dataset, generate a figure and return the result. It can transfer the data to the server, run a script in the appropriate environment, inspect the output, and return the generated image. If the analysis takes longer than a normal tool call, it can continue in a tmux session.

The same primitives support recurring automation, software development, infrastructure maintenance and research computing without requiring a specialized API for every task.

## Architecture

Version 2 is a standalone MCP server that uses a privileged executor to enforce operating-system identities and the permissions configured by the administrator. The legacy OpenAPI/FastAPI backend is not required.

```mermaid
flowchart TD
    A["AI client · MCP"]
    B["HTTPS reverse proxy"]
    C["MCP + OAuth server<br/>Unprivileged Linux service"]
    D["Unix socket"]
    E["Executor<br/>Token, scope and Unix identity validation"]
    F["Authorized Unix account<br/>Shell · tmux · Files"]
    G["Command history<br/>Scoped log viewer"]
    A <-->|OAuth + MCP| B
    B <--> C
    C <--> D
    D <--> E
    E <--> F
    E --> G
    G -.-> C
```

The Python MCP frontend handles OAuth authentication, tool discovery and MCP requests. The executor independently validates access tokens and maps authenticated identities to administrator-configured Unix accounts. Users cannot choose the operating-system identity of an execution through tool arguments.

## Authentication and security model

aishell v2 implements OAuth authorization-code flow with PKCE, dynamic client registration, token refresh and revocation. Shell control and file access use separate scopes. The executor checks both the local Unix socket peer identity and the OAuth token before performing an operation.

Non-root users execute commands with their mapped Unix UID/GID and have separate tmux sessions and file-transfer directories. An administrator may explicitly authorize root access; root commands have the full privileges of the host.

**This is a remote execution service, not an isolation sandbox.** Deploy it only on infrastructure you control, restrict access to trusted users, prefer dedicated unprivileged accounts for agent workflows, and require human approval for consequential operations. The OAuth service is part of the trusted computing base. Command logs and generated files may contain sensitive data and must be protected accordingly.

See the [v2 documentation](mcp-v2/README.md) for the detailed security model, limitations and deployment considerations.

## Getting started

The v2 deployment targets Debian 12 with Python 3.11, systemd, tmux and an HTTPS reverse proxy using nginx.

```bash
git clone https://github.com/jan-glx/aishell.git
cd aishell
sudo apt-get install python3-venv python3-pip tmux
sudo AISHELL_DOMAIN=mcp.example.com bash mcp-v2/scripts/bootstrap.sh
```

The installer stages the application, systemd units and configuration. It does **not** start the services, configure TLS, rewrite nginx or migrate existing OAuth state.

Review account mappings (the fresh installer creates a privileged owner identity), configure HTTPS and the reverse-proxy routes, then follow the [installation and verification instructions](mcp-v2/README.md) before enabling the services. The MCP endpoint can then be connected to an OAuth-capable MCP client, such as a private ChatGPT connector.

## Repository layout

| Path | Description |
| --- | --- |
| [`mcp-v2/src/`](mcp-v2/src/) | MCP/OAuth frontend, Unix executor and command-history viewer |
| [`mcp-v2/tests/`](mcp-v2/tests/) | Tests for execution, OAuth integration, user/file isolation, downloads and logging |
| [`mcp-v2/scripts/`](mcp-v2/scripts/) | Installation, user provisioning and dependency auditing |
| [`mcp-v2/deploy/`](mcp-v2/deploy/) | systemd units and nginx integration |
| [`mcp-v2/config/`](mcp-v2/config/) | Example configuration templates |

Dependencies are pinned with artifact hashes, and a [GitHub Actions workflow](.github/workflows/mcp-pip-audit.yml) runs a scheduled `pip-audit` scan. Some integration tests require a dedicated staging installation; they should not be run against production infrastructure indiscriminately.

The original v1 implementation in `aishell/` and `deploy/` is retained for historical reference. New installations should use v2.
