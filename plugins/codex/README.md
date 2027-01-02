# Argus for Codex

Argus is a testing plugin for Claude Code and Codex. Ask Codex to test a
real user journey, reproduce suspected bugs and give you a report with
steps, screenshots and verification results.

## Install Argus

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
make sure Codex can find `uv` on its PATH. Run these commands in a terminal.

```bash
codex plugin marketplace add chriswu727/argus
codex plugin add argus-testing@argus
```

These commands install `argus-testing` from the Argus project’s GitHub marketplace.
Start a fresh Codex session. The plugin configures the local MCP server
for you. If you already have a manual Argus MCP entry, disable it to avoid
loading two copies.

## Test a journey

Ask Codex to use the bundled `argus-test` skill on a test app you control.

> Use argus-test on http://localhost:3000. Add two items to the basket.
> Compare the basket and checkout totals. Stop before placing an order.

You can also describe a feature in plain language. The skill guides Codex
to find your app's address, try the flow in a browser and recheck symptoms
such as a saved change disappearing after a reload. Use test accounts and
data you can change. Replaying a journey can repeat writes.

The report separates reproduced bugs from observations, failed attempts to
reproduce a symptom and inconclusive checks. It also shows which goals were
blocked or left unfinished. Ask Codex for the HTML report path. Argus also
writes JSON, JUnit and SARIF reports.

- **After a fix**, ask Codex to recheck the local regression journal with
  `regression_check`. An empty journal means there were no saved checks to run.
- **To keep a Playwright test**, ask for an export before the session ends.
  Argus can export findings verified by a fresh-load text check. Run the
  test against the buggy version to confirm it fails before using it in CI.

## Include your existing tests

> Run the project's checkout tests and check the same flow in a browser.
> Give me one summary ordered by impact. Include failures and gaps.

Codex looks for test commands in your repository and runs relevant,
authorized suites using its terminal. These may include pytest, Jest,
Vitest, Playwright or Cypress. The summary includes commands, pass and
failure counts, errors, skips, blocked work and any command failures.
It links related findings while distinguishing a failing test from a bug
reproduced in the browser. You can also request a UI-only review.

## Argus Live

The **0.14.0** plugin starts the local server with `--live` by default.
It exposes 33 tools, including the 29 Web tools. The first successful
session opens a private timeline on `127.0.0.1`. Keep the link private.
Pause before the next action, advance one step at a time, pin feedback
to a screenshot or save an editable issue draft locally. Sending a note
adds it to the report and shares it with the agent at its next checkpoint.

> Use your own Computer Use tools to walk through checkout in Argus Live.
> Compare the basket and checkout totals. Stop before placing an order.

Codex needs its own authorized computer controls for this review. It reports
each action and outcome to Argus and checks for pause before the next
action. Screenshots are optional and must come from a directory approved
in `ARGUS_FILE_ROOTS`. The report labels these as host observations.
Use a separate Web session for independent verification.

In an active Web or Computer Use session, `record_test_suite` lets Codex
add suite counts and short failing test names to Live and the report.
Codex runs the commands separately. Argus records the results as
host-reported. [More about Live and Computer Use](https://github.com/chriswu727/argus/blob/main/docs/usage.md#argus-live-and-computer-use).

To run headless, set `ARGUS_LIVE_AUTO_OPEN=0` in the server environment.
Live stays enabled and prints a private URL to server stderr. To disable
Live entirely, use a standalone MCP connection without `--live` and
disable the plugin.

## Jira issues

Codex can use its connected Jira tools when you authorize filing in a
specific site and project. For example, replace the site and project below
with yours.

> Search the SHOP project on our staging Jira site for the checkout bugs
> you verified. Link duplicates and create one Bug for each new verified
> issue. Include reproduction steps and expected and actual totals.
> Leave attachments and assignments out.

Codex checks the returned issue keys before reporting success. If a create
request times out, it searches again and flags any uncertain result without
retrying creation. If access or permission is missing, you get local Markdown
drafts. Sharing links or attachments requires your permission.

## Setup and troubleshooting

The Claude Code and Codex plugins share the local Argus MCP engine.
The published Codex plugin runs Python 3.12 in a virtual environment under
the installed plugin directory. If the first session fails, check Chromium
and the report directory with
`uvx --python 3.12 --from argus-testing==0.14.0 argus-mcp --doctor`.

The published plugin uses `uv.lock` to pin `argus-testing==0.14.0` and its
dependencies, including versions, sources and hashes. A lockfile mismatch
stops startup. The first web test downloads Chromium once (about 150 MB).
To reduce the initial wait, you can prepare the browser from any directory.

```bash
uvx --python 3.12 --from argus-testing==0.14.0 --with playwright==1.66.1 python -m playwright install chromium
```

This command pins Argus and Playwright. uv resolves other dependencies
separately, so the plugin may still need downloads. Linux may also require
[Playwright system dependencies](https://github.com/chriswu727/argus/blob/main/docs/usage.md#quick-start).
The Argus project maintains this plugin independently and distributes it
through its own marketplace. Use the Codex CLI or the ChatGPT desktop app
to run the plugin.

## Privacy Policy

The [Argus privacy policy](https://github.com/chriswu727/argus/blob/main/PRIVACY.md)
covers data collection, storage, sharing and retention. Argus runs locally
without a model API key or telemetry service. Codex and its model provider
receive tool inputs and evidence included in the conversation. Tests contact
the target site and resources it loads. Setup may contact Python distribution
servers, PyPI and Playwright's browser download services.

Reports and screenshots normally go under `./argus-reports` in the server's
working directory. Set `ARGUS_OUTPUT_DIR` to choose another location.
Review evidence for private data before sharing. Report cleanup leaves
journals and state capsules in place. Capsules can contain unencrypted
browser credentials. Keep them private.

## Documentation and support

- [Testing protocol](https://github.com/chriswu727/argus/blob/main/docs/agent-protocol.md)
- [Security and private vulnerability reporting](https://github.com/chriswu727/argus/blob/main/SECURITY.md)
- [Support and bug reports](https://github.com/chriswu727/argus/issues)

Licensed under [MIT](https://github.com/chriswu727/argus/blob/main/LICENSE).
