<!-- mcp-name: io.github.chriswu727/argus -->

<div align="center">

<img src="https://raw.githubusercontent.com/chriswu727/argus/main/assets/argus-icon.png" alt="Argus logo" width="100">

# Argus

### A testing plugin for Claude Code and Codex

[![PyPI](https://img.shields.io/pypi/v/argus-testing?color=1a7f37)](https://pypi.org/project/argus-testing/)
[![CI](https://github.com/chriswu727/argus/actions/workflows/ci.yml/badge.svg)](https://github.com/chriswu727/argus/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](pyproject.toml)
[![License MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Install](#quick-start) · [Try the interactive demo](https://yichenwu.dev/projects/argus#argus-live) · [Sample report](https://yichenwu.dev/argus-demo/report.html) · [Documentation](#documentation)

</div>

Describe a workflow in plain English. Argus guides your agent through
existing tests and new scenarios using Playwright or the agent’s own
Computer Use tools. You can pause to investigate a failure as it happens,
then turn a verified check into a regression test without scripting every
scenario up front.

## Argus Live

**Why did two notebooks ring up as one?** Here's a request you can give
Claude Code or Codex on a sample store.

> Run the cart tests, then open the store at `http://localhost:3000`.
> Add two notebooks at `$12` each. Does the subtotal stay at `$24` through
> checkout? Stop before placing the order. Show me what failed.

Argus Live is a private, interactive page that streams browser actions,
screenshots and test results in real time. Here the run is paused at step 6.
The cart still shows **two items**, but the subtotal has fallen to **$12**.
The green pin tells the agent exactly which amount to investigate.

[![Argus Live paused at checkout. The timeline shows the cart and checkout steps. A note marks the incorrect subtotal beside the test results and reproduced finding.](https://raw.githubusercontent.com/chriswu727/argus/main/assets/argus-live.png)](https://yichenwu.dev/projects/argus#argus-live)

**[Play the checkout demo](https://yichenwu.dev/projects/argus#argus-live)** · [Open the full screenshot](https://raw.githubusercontent.com/chriswu727/argus/main/assets/argus-live.png)

Try pausing the replay, stepping from the cart to checkout and pinning a
note to the subtotal. The replay runs in your browser and keeps notes local.

In the recorded run, **two project tests passed and one failed**.
Argus Web independently reproduced the incorrect subtotal on **two fresh
page loads**. The resulting [Jira draft](#reports-and-jira) included the
expected total, the observed amount and the steps to reproduce the bug.

## Quick start

Install [uv](https://docs.astral.sh/uv/) and choose your coding agent.
Both plugins install from GitHub and include a testing skill and a local
MCP server with a locked runtime. Use **0.14.0** or newer for
[Argus Live](#argus-live), project test results and Computer Use.
No separate Argus account or API key is required.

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
to use `argus-test`. Adapt the [checkout prompt](#argus-live) to a test site
you control. Use a test account and disposable data because replaying a
journey can repeat writes.

The first Web session downloads Chromium. Both plugins open Live on your
machine when the first session starts. Set `ARGUS_LIVE_AUTO_OPEN=0` to
keep Live available without opening a tab automatically.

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
| Argus Web | Argus drives Chromium through Playwright, follows state across pages and rechecks specific symptoms. | A save that disappears on reload, an incorrect total or a broken recovery path. |
| Computer Use | Claude Code or Codex uses its own authorized controls and reports each action to Live. | What a person sees when clicking through the app. Observations can be rechecked separately in Web. |

The agent can combine results from several passes in one summary. Runner
support depends on the project's commands and the host's terminal access.
Each Argus session writes its own report.

**Try a Computer Use pass** with an agent that has permission to control
your test browser.

> Use Computer Use to change the quantity from two to one and back again.
> Compare the visible subtotal after each click. Record the steps in Argus
> Live and stop before placing an order.

The agent supplies its own controls and checks for feedback before each
action. Live shows the reported steps and any screenshots the agent shares.
Pause holds the next action. A test command already in progress continues
to run. [How Live and Computer Use work](docs/usage.md#argus-live-and-computer-use)

## From a bug report to a regression test

> Delete “Update API documentation.” Reload the page and check that the
> task stays deleted.

In this recorded Claude session, the app showed a success message and the
task count dropped from three to two. Argus checked again on two fresh
page loads. **The deleted task came back both times.**

| The app reported success | The agent verified the failure |
| --- | --- |
| [![Task list with two remaining items and a Task deleted successfully toast](https://raw.githubusercontent.com/chriswu727/argus/main/assets/task-deleted.jpg)](https://yichenwu.dev/projects/argus#demo) | [![Claude reports the task reappeared on both fresh loads and starts exporting a Playwright test](https://raw.githubusercontent.com/chriswu727/argus/main/assets/argus-verification.jpg)](https://yichenwu.dev/argus-demo/report.html) |

Argus exported the verified text check as a Playwright regression test.
The runnable example adapts that test to two local fixtures. It catches
the bug in the first and passes when the second saves the deletion.

[Replay the session](https://yichenwu.dev/projects/argus#demo) · [Read the original report](https://yichenwu.dev/argus-demo/report.html) · [Download the Playwright example](https://yichenwu.dev/argus-demo/regression-test.py)

## Reports and Jira

The agent groups related bugs by user impact and lists blocked or untested
goals. Argus shows the evidence for each finding, including reproduction
steps, screenshots and expected versus actual behavior. Reports distinguish
reproduced bugs from observations, failed retries and inconclusive checks.

<details>
<summary>View the checkout issue draft</summary>

**Checkout subtotal drops from `$24` to `$12`**

High severity · Reproduced by Argus Web

1. Open the bag with two notebooks priced at `$12` each.
2. Confirm the bag shows a subtotal of `$24`.
3. Click **Checkout** and compare the subtotal.

The subtotal should stay at `$24`. Checkout shows `$12` even though both
notebooks are still in the order.

</details>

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

Built by [Yichen Wu](https://github.com/chriswu727) · [yichenwu.dev](https://yichenwu.dev)
