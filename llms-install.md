# Install Argus for Claude Code or Codex

Argus is a testing plugin for Claude Code and Codex. Test real user journeys,
reproduce bugs and get reports with evidence. Each plugin includes a testing
skill and launches the same local MCP engine.

The current release is 0.14.0. The 0.14.0 plugins pin `argus-testing==0.14.0`
and start [Argus Live](docs/usage.md#argus-live-and-computer-use) with 33 tools.
The standalone server uses the `web` profile with 29 tools unless Live is
enabled. The four Live tools add Computer Use, feedback and project suite results.
Set `ARGUS_LIVE_AUTO_OPEN=0` in the host environment to suppress the browser
tab. Live remains available at the private URL printed to server stderr.

## Install the published plugin

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
make sure your host can find `uv` on its PATH. Run the commands for your
host in a terminal. The plugin configures its own MCP server. Disable any
duplicate manual Argus entry in that host.

### Claude Code

```bash
claude plugin marketplace add chriswu727/argus
claude plugin install argus-testing@argus
```

Start a fresh Claude Code session and use `/argus-testing:test`.

### Codex

```bash
codex plugin marketplace add chriswu727/argus
codex plugin add argus-testing@argus
```

Start a fresh Codex session and ask Codex to use the `argus-test` skill.

## Test a journey

Use a test account and an app you control. Replace the example address
with your app's URL.

> Test http://localhost:3000. Add two items to the basket, reload, and
> compare the basket and checkout totals. Stop before placing an order.
> Give me the steps, screenshots, verification results and HTML report path.

Both skills can use the host's shell to run the project's existing test
commands. For Computer Use, the host needs its own authorized controls.
Jira creation requires your explicit request and the host's Jira tools.
Keep drafts local when Jira is unavailable. Argus needs no Jira credentials.

The plugins use `uv` to run Python 3.12. The first web session downloads
Chromium once (about 150 MB). If `start_session` reports a download still
in progress, wait a minute and retry. To prepare the matching browser
ahead of time, run the following command.

```bash
uvx --python 3.12 --from argus-testing==0.14.0 --with playwright==1.66.1 python -m playwright install chromium
```

Set `ARGUS_AUTO_INSTALL_BROWSER=0` to disable automatic browser downloads.
For Linux dependencies and browser troubleshooting, see the
[setup reference](docs/usage.md#quick-start).

## Verify the local engine

Run these checks outside an Argus checkout without invoking a model. The first two
show the installed package version and the tool list. The third checks
stdio discovery and structured errors without opening a browser. The last
checks Chromium and the report directory.

```bash
uvx --python 3.12 --from argus-testing==0.14.0 argus-mcp --version
uvx --python 3.12 --from argus-testing==0.14.0 argus-mcp --live --list-tools
uvx --python 3.12 --from argus-testing==0.14.0 python -m argus.install_check
uvx --python 3.12 --from argus-testing==0.14.0 --with playwright==1.66.1 argus-mcp --doctor
```

These commands check the published package separately from the host.
In your host, confirm that the plugin skill and tools such as `start_session`,
`record_bug`, `regression_check` and `end_session` are available.
Restart the host after an upgrade so it loads the new tool definitions.

## Optional direct MCP setup

For clients that need only the engine, choose one manual setup below.
It requires `uvx` and Python 3.11 or newer. The following commands resolve
the published package. Replace `argus-testing` with `argus-testing==0.14.0`
to pin the runtime.

```bash
claude mcp add argus -- uvx --from argus-testing argus-mcp
```

```bash
codex mcp add argus -- uvx --from argus-testing argus-mcp
```

For clients using `mcpServers`, use this configuration.

```json
{
  "mcpServers": {
    "argus": {
      "command": "uvx",
      "args": ["--from", "argus-testing", "argus-mcp"]
    }
  }
}
```

See [tool profiles](docs/usage.md#tool-surface) for advanced browser
and native macOS tools. If you have older journals or exported tests,
read the [regression migration guide](docs/agent-protocol.md#regression-checks-and-migration)
before using them in CI.
