<!-- mcp-name: io.github.chriswu727/argus -->

<div align="center">

<img src="https://raw.githubusercontent.com/chriswu727/argus/main/assets/argus-icon.png" alt="Argus logo" width="100">

# Argus

### A testing plugin for Claude Code and Codex

[![PyPI](https://img.shields.io/pypi/v/argus-testing?color=1a7f37)](https://pypi.org/project/argus-testing/)
[![CI](https://github.com/chriswu727/argus/actions/workflows/ci.yml/badge.svg)](https://github.com/chriswu727/argus/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](pyproject.toml)
[![License MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Install](#quick-start) · [Argus Live](#argus-live) · [Reports and Jira](#reports-and-jira) · [Documentation](#documentation)

</div>

Ask your agent to test a change. Argus guides it through your existing tests
and real user journeys, helps it reproduce bugs, and gives you a prioritized
list of fixes with evidence.

> Run the cart tests, then try checkout at localhost:3000. Add two $12 items.
> Does the subtotal stay at $24 after a reload and at checkout? Stop before
> placing the order. Show me what failed and what you couldn't test.

The plugin pairs a **testing skill** with a local **MCP server**. The skill
guides the agent to choose relevant tests, predict the expected result before
each change, check what actually persisted and investigate gaps. Argus Web
drives Chromium through Playwright and saves the evidence. Your host supplies
the model and permissions. No separate Argus account or API key is required.

## Quick start

Install [uv](https://docs.astral.sh/uv/) and choose your host. The marketplace
plugins include a testing skill and a locked runtime. Use **0.14.0** or
newer for [Argus Live](#argus-live), project test results and Computer Use.
Earlier plugin versions expose the standalone Web tools only.

**[Claude plugin](plugins/claude)**

```bash
claude plugin marketplace add chriswu727/argus
claude plugin install argus-testing@argus
```

**[Codex plugin](plugins/codex)**

```bash
codex plugin marketplace add chriswu727/argus
codex plugin add argus-testing@argus
```

Start a fresh session. Run `/argus-testing:test` in Claude Code or ask Codex
to use `argus-test` with the checkout prompt above. The first Web session
downloads Chromium. Use a test account and disposable data because replaying
a journey can repeat writes.

<details>
<summary>Manual MCP setup for other workflows</summary>

The plugins already configure MCP. To use only the local server, choose one
command or use the [Cursor and stdio instructions](docs/usage.md#quick-start).

```bash
claude mcp add argus -- uvx --from argus-testing argus-mcp
codex mcp add argus -- uvx --from argus-testing argus-mcp
```

Run `uvx --from argus-testing argus-mcp --doctor` to diagnose a standalone
installation. The server requires Python 3.11 or newer.

</details>

## How Argus tests a change

| Method | What runs | What to look for |
| --- | --- | --- |
| Existing tests | Your agent uses the project's own commands, such as pytest, Jest, Vitest, Playwright or Cypress. | Failed assertions, skipped tests and setup errors. |
| Argus Web | The agent works through a real browser, follows state across pages and rechecks specific symptoms. | A save that disappears on reload, an incorrect total or a broken recovery path. |
| Computer Use | Claude Code or Codex uses its own authorized controls and reports each action to Live. | What a person sees when clicking through the app. Observations can be rechecked separately in Web. |

The agent can combine results from several passes in one summary. Runner
support depends on the project's commands and the host's terminal access.
Each Argus session writes its own report.

## Argus Live

Both 0.14.0 plugins open a private local page when your first test starts.
[Watch the test step by step](docs/usage.md#argus-live-and-computer-use). Slow it down, pause before the next action,
or pin a note to the screenshot where the total changed. The agent receives
the note at a checkpoint. The timeline also shows project test results as
the host reports them.

![Argus Live paused on checkout, with a pinned subtotal question and a timeline of screenshots](https://raw.githubusercontent.com/chriswu727/argus/main/assets/argus-live.png)

Set `ARGUS_LIVE_AUTO_OPEN=0` in your host environment to keep Live available
without opening a browser tab. Computer Use requires the host's own tools. The host checks for pause before each
action and may supply a screenshot. Live cannot interrupt a running command.

## Reports and Jira

The agent groups related failures by user impact and calls out blocked or
untested goals. Argus separates reproduced symptoms, observations, failed
reproduction attempts and inconclusive checks. Each finding can include
steps, expected and actual behavior, screenshots and a verification result.

- **Review** the [sample report](https://raw.githubusercontent.com/chriswu727/argus/main/assets/report.png). Argus writes HTML, JSON,
  JUnit and SARIF locally. Check screenshots and application data before sharing.
- **File an issue** through your agent's connected Jira tools. Name the site,
  project and findings to file. The skill guides the agent to check for
  duplicates and return verified issue keys. Without access or approval it
  provides drafts. Live also offers an editable local draft per finding.
- **Prevent a repeat** by rechecking the regression journal after a fix.
  Findings verified by fresh-load text checks can become
  [standalone Playwright tests](docs/usage.md#exporting-regression-tests).
  Confirm the test fails on the buggy build before relying on it in CI.

## Documentation

- [Setup, existing suites and tool reference](docs/usage.md) · [Agent guide](AGENTS.md) · [Installation for agents](llms-install.md)
- [Agent protocol](docs/agent-protocol.md) · [Architecture](docs/architecture.md) · [Design decisions](docs/decisions.md)
- [Evaluation and limits](docs/evaluation.md) · [Small paired Codex study](docs/evaluation-0.8.md) · [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [Product page](https://yichenwu.dev/projects/argus)

Argus is in alpha. The 34 seeded scenarios measure tool behavior under
scripted steps. They do not predict how many bugs your agent will find.

A fresh load reuses the current browser context.
See [checking where data persisted](docs/usage.md#checking-where-data-persisted)
for the storage boundary and how to verify account-wide persistence.

Built by [Yichen Wu](https://github.com/chriswu727) · [yichenwu.dev](https://yichenwu.dev)
