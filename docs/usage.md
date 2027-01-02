# Usage and reference

[Project overview](../README.md) · [Agent protocol](agent-protocol.md) · [Changelog](../CHANGELOG.md)

## Quick start

Argus is a testing plugin for Claude Code and Codex. Install
[`uv`](https://docs.astral.sh/uv/) and choose one host. The plugin loads a
testing skill and a local MCP server with a pinned Python environment.

**[Claude Code](../plugins/claude)**

```bash
claude plugin marketplace add chriswu727/argus
claude plugin install argus-testing@argus
```

Start a fresh session and use `/argus-testing:test`. Claude Code also
supports `/plugin install argus-testing --marketplace chriswu727/argus`.

**[Codex](../plugins/codex)**

```bash
codex plugin marketplace add chriswu727/argus
codex plugin add argus-testing@argus
```

Start a fresh session and ask Codex to use `argus-test`. In either host,
try a concrete task with test data you can change.

> Run the project's cart tests. Then add two $12 items at localhost:3000.
> Check that the subtotal stays at $24 after a reload and at checkout.
> Stop before placing an order. Summarize failures and gaps by impact.

Remove duplicate manual MCP entries. Both 0.14.0 marketplace plugins
enable [Argus Live](#argus-live-and-computer-use) for
interactive review, Computer Use and project test results in the timeline.

## Existing tests and Jira

The plugin skill starts with the repository's documented test commands,
scripts and CI workflows. The host can run authorized commands through its
terminal, including unit, integration and end-to-end tests. Existing suites
keep their configuration and native reports. Argus Web can then check the
same feature in Chromium, including negative cases and persistence after
a reload. Ask for a UI-only review to skip project commands.

The agent combines results in one prioritized reply. A test failure can be
a setup problem, and an observation can be inconclusive. Keep failed
commands, skipped cases and blocked journeys visible. Each Argus session
writes its own evidence report. Independent Web verification requires a
separate session from host Computer Use.

To create tickets, connect your host's Jira tools and specify the destination
and scope. For example, after reviewing the report, ask the agent to do this.

> On our connected staging Jira site, search project SHOP for matching
> issues. File a Bug for each new, reproduced checkout defect from this run.
> Include reproduction steps and expected and actual totals. Return the
> issue keys. Do not attach screenshots or assign anyone.

The skill checks for duplicates and reads back each created issue. If access
or approval is missing, it prepares drafts. After an ambiguous response it
searches again before reporting an unconfirmed result. The host owns the
Jira connection. Argus stores no Jira token. Live's **Draft Jira issue**
button prepares editable Markdown locally and never submits it.

## Manual MCP setup and troubleshooting

Use these commands for direct server access without the plugin skill.
Argus needs **Python 3.11+**. With [`uv`](https://docs.astral.sh/uv/) there is
nothing to install globally, and the first session downloads the Chromium build
it needs (about 150 MB, once; the same happens after an upgrade that expects a
newer build). To fetch it ahead of time, or to check the setup:

```bash
uvx --from argus-testing python -m playwright install chromium   # optional
uvx --from argus-testing argus-mcp --doctor     # checks Chromium, a real launch and the report directory
```

Set `ARGUS_AUTO_INSTALL_BROWSER=0` where downloads are not allowed; a missing
browser is then reported with the command to run.

`--doctor` exits 0 when web testing can run. A browser that has not been
downloaded yet is listed as arriving on first use, and on macOS the screen-mode
grants are listed without affecting the result unless you pass
`--tool-profile screen` or `full`. Each failed check prints the exact fix. If your default interpreter is
older than 3.11, use `uvx --python 3.12 --from argus-testing argus-mcp`. If an
upgrade reports a missing browser, run `uvx --from argus-testing python -m playwright install chromium`.

On minimal Debian-based images, an error loading `libatomic.so.1` means
Playwright's bundled Node driver cannot start. Install the `libatomic1` system
package before running Playwright, including `install --with-deps chromium`.
For the Glama build configuration, see [Contributing](../CONTRIBUTING.md#verification-and-releases).

<details>
<summary><b>Claude Code or Codex</b></summary>

Choose the command for your host.

```bash
claude mcp add argus -- uvx --from argus-testing argus-mcp
codex mcp add argus -- uvx --from argus-testing argus-mcp
```

</details>

<details>
<summary><b>Cursor</b></summary>

[![Add Argus to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/install-mcp?name=argus&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJhcmd1cy10ZXN0aW5nIiwiYXJndXMtbWNwIl19)

The button registers the server in Cursor. The first web test downloads Chromium automatically.

</details>

<details>
<summary><b>Any stdio MCP client</b></summary>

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

</details>

<details>
<summary><b>pip installation</b></summary>

```bash
pip install argus-testing
playwright install chromium
# Choose your host
claude mcp add argus -- argus-mcp
codex mcp add argus -- argus-mcp
```

</details>

<details>
<summary><b>Screen mode (macOS, experimental): test native apps, not just the web</b></summary>

```bash
pip install 'argus-testing[mac]'
brew install cliclick          # keystroke / coordinate fallback
argus-mcp --doctor --tool-profile screen   # web checks plus Screen Recording + Accessibility grants
# Choose your host
claude mcp add argus-screen -- argus-mcp --tool-profile screen
codex mcp add argus-screen -- argus-mcp --tool-profile screen
```

The same description-keyed tools, aimed at whatever app is in front on macOS (Notes,
Safari, your in-progress feature) through the Accessibility tree.

</details>

Then ask your agent to test your app. For a scoped review, it can pass
`start_session` explicit `goals`, `constraints` and an advisory
`time_budget_minutes`. To confirm the installed version, stdio handshake and
discovery without a browser or a model, run `uvx --from argus-testing python -m argus.install_check`.

---

## Argus Live and Computer Use

With either 0.14.0 plugin, the first successful session opens a private page
on 127.0.0.1. Use the usual `/argus-testing:test` or `argus-test` skill.
If you installed an earlier development build, disable `argus-live@argus-live`
before enabling the stable plugin. Version 0.13.2 lacks the four Live tools.

Set `ARGUS_LIVE_AUTO_OPEN=0` in the host environment to suppress automatic
opening while keeping Live controls available. Open the private URL printed
to server stderr. Keep the link private. Never expose the port publicly.

For a direct MCP setup, choose one command instead of the plugin.

```bash
codex mcp add argus -- uvx --from argus-testing==0.14.0 argus-mcp --live
claude mcp add argus -- uvx --from argus-testing==0.14.0 argus-mcp --live
```

Restart the host and use the same server throughout the pass.
`ARGUS_LIVE=1` also enables auto-open. For manual opening, use
`--live-port 0` or `ARGUS_LIVE_PORT=0` alone and open the private link
printed to server stderr. Zero picks a free port. Keep the link private.
Use a separate port for the optional read-only monitor.

Try asking the host to do the following on a test site you control.

> Use Argus Live and your own Computer Use tools. Open the basket on
> http://localhost:3000, note quantity, unit price and subtotal, then click
> Checkout. Compare the amounts. Stop before placing an order. Record
> each step and give me the report.

For an automated pass, ask for Argus Web on the same server. Each pass
gets its own report. Select a step to review it, click a point on the image
if one is available, and send a note. The note stays with that step even
if the agent has moved on. The agent receives it at a checkpoint. Sending
also saves it in the report. The issue draft is editable Markdown for
local download. Publishing or assigning a ticket is a separate action.

- **Web and screen.** Live updates after Argus operations. Pause stops the
  next operation. A single step allows one operation, which may involve
  several interactions. In-flight work can finish. Pacing sets a minimum
  interval of 0, 1 or 3 seconds after a step. Web previews mask common form
  controls. Screen previews use available captures.
- **Claude and Codex.** The host needs its own enabled Computer Use tools
  and permission for the target. Argus receives the host's description of
  each action and result. The host checks for pause before each action.
  Argus cannot interrupt or monitor unrelated host activity. The timeline
  shows text unless the host also supplies a local screenshot. To allow
  imports, set `ARGUS_FILE_ROOTS` on the server to a JSON array containing
  a dedicated directory, for example `["/absolute/path/to/test-captures"]`.
  Review images before sharing. Use a separate Web session for independent
  reproduction and regression checks.

- **Project tests.** During a Web or Computer Use session the host can call
  `record_test_suite` with progress and final counts. The timeline shows each
  change. The Project tests panel and report keep the latest totals per
  suite, including skips, errors and failure examples. Pause applies to the
  next Argus action or Computer Use checkpoint. External runners continue
  independently. CI should keep consuming the runner's own JUnit cases.

See the [checkpoint contract](agent-protocol.md#live-checkpoints) and
[Live privacy notes](../PRIVACY.md#argus-live).

<details>
<summary>Build a separate development plugin from source</summary>

From a checkout containing `scripts/preview_plugins.py`, build a local marketplace for
both hosts in a new directory. Keep the checkout and marketplace in place
while the plugin is installed. The preview uses `uv` and loads the current
checkout, including future edits. It is for local development only.

```bash
preview="$HOME/.local/share/argus-live"
python3 scripts/preview_plugins.py "$preview"
```

For **Codex**, install the local preview and start a new session.

```bash
codex plugin marketplace add "$preview"
codex plugin add argus-live@argus-live
```

For **Claude Code**, try `claude --plugin-dir "$preview/claude"` for one
session or install the local plugin for reuse.

```bash
claude plugin marketplace add "$preview"
claude plugin install argus-live@argus-live
```

Invoke `/argus-live:test` in Claude Code or ask Codex to use
`argus-live-test`. The plugin launches the local MCP server.

To test on another machine without copying your checkout, build a portable
marketplace from a trusted wheel. Use a fresh output directory.

```bash
uv build --wheel --out-dir dist/live
python3 scripts/preview_plugins.py ./Argus-Live --wheel dist/live/argus_testing-*.whl
```

Copy the entire generated directory, including its hidden marketplace
manifests. Set `preview` to the copied directory and use the same install
commands. Each bundle includes the Argus wheel. The host still needs `uv`
and access to download dependencies. Preview builds resolve dependencies at
startup. The published plugins use their release lockfiles.

</details>

## Checking where data persisted

`verify_persistence` observes the page after a fresh navigation in the same
browser context. Use `clear_storage=true` to rule out values stored solely in
localStorage or sessionStorage for that origin. IndexedDB, cookies and cache
can still affect the observation. For example, a preference saved only in
IndexedDB can appear after reload even when the application sent no save request
to its server.

To check account-wide persistence, inspect the read response from the
application or repeat the check in a fresh browser profile. Sign in to the same
test account if required. For a publicly reachable test URL, a disposable
[cloud browser sandbox](https://cloudbrowser.tv/browser-sandbox) also lets a
reviewer open the page with a separate profile. Use a local profile for services
that only the test runner can reach.

## Exporting regression tests

When a finding is reproduced by a fresh-load text check, `export_test` writes a
standalone Playwright test that replays the recorded journey and asserts the
opposite of the symptom. Confirm that the exported test fails on the symptom before relying on it in CI.
An export that already passes is not a useful regression check.

- **Same rules as Argus.** The file embeds Argus's verdict module and in-page
  text collector verbatim and names the verdict rules version in its docstring,
  so it decides the symptom exactly as fresh-load verification and
  `verify_persistence` do. When the fresh load cannot show the symptom either
  way (an HTTP error, a login wall or login form, a redirect to another page, a
  page that never settles, cannot be fully read or is too long to search to
  its end), `run=true` reports the
  outcome `inconclusive`; the file's last stderr line starts with
  `ARGUS_INCONCLUSIVE`, and under pytest the test fails rather than passing or
  skipping. Tests exported by earlier versions keep their old rules (and report
  such pages as errors) until you export them again.

- **Stable locators.** They are captured from the elements Argus actually
  resolved. A repeated control is scoped to its row, and iframe scope is preserved.
  Since 0.12.2, ambiguous row matches stop before that action; positional
  fallback locators require manual translation rather than selecting by index.
  Row-scoped actions match the complete recorded row text. If that text changes,
  review the locator instead of allowing a prefix to choose a different record.
  Row context at the 200-character capture limit needs a manually supplied
  locator, since it may be truncated.
- **Private values.** Since 0.12.1, exports read all application URLs, inputs, locator
  strings and assertion text from environment variables. `required_env` lists
  each name and its step/purpose without values. `run=true` supplies the session's
  values in memory. If the user explicitly wants to retain values for later runs,
  use `save_private_values=true` before closing the session and set
  `ARGUS_VALUES_FILE` to the returned `private_values_path`. That local JSON file
  is private, unencrypted and ignored by Git; never publish it. In CI, configure
  values through the runner's secret store, including the matching `ARGUS_EXPORT_ID`.
  Run each export separately with its own values configuration. A wrong values
  file or identity stops the test before browser actions. Finding prose
  is omitted from filenames and source. These protections require
  0.12.1. Earlier exports from 0.12.0 parameterize only recognized sensitive inputs.
- **Bounded diagnostics.** Generated failures and tool results withhold raw
  browser/subprocess messages. They report fixed error categories and the outcome
  of the symptom check. The [export protocol](agent-protocol.md#exporting-a-regression-test)
  describes the environment variables and return fields.
- **No pass from a broken page.** HTTP errors and login walls stop the check;
  a missing symptom on those pages does not mean the bug is fixed.
  Since 0.12.2, login pages can be tested when they were the recorded target.
  Initial text verification on login forms requires a positive observation.
  Once confirmed there, the retained login-page context lets regression checks
  recognize a fix. Missing content on an unexpected login form stays inconclusive.
  Network waits are bounded; a missing target on an unsettled page is inconclusive.
  Full predicates are retained privately, separate from report previews.
  Checks requiring `clear_storage=true` cannot be exported yet.
- **Manual steps.** Uploads, capsule restores and unsupported actions are listed
  as `TODO(argus)`. Since 0.12.1, exports stop before any browser actions until
  you translate those steps and remove the guard; `run=true` returns `incomplete`.
  PyPI 0.12.0 only adds TODO comments, so review its exports before running them.
- **Optional run.** `run=true` runs the file once to show that it fails on the
  symptom. Because this repeats the journey's writes, use it only on data you may
  change.

<details>
<summary><b>Read-only monitor from a local fixture run</b></summary>

`--monitor-port 8765` adds a local read-only dashboard of actual runtime events
(sessions, checks, findings), not model reasoning or a simulated percentage. The
run below captured a saved-name persistence failure, one reproduction receipt
and two exercised goals.

<img src="https://raw.githubusercontent.com/chriswu727/argus/main/assets/agent-monitor.png" alt="Argus read-only monitor with two exercised goals, one persistence check and one reproduced symptom" width="800">

</details>

---

## Benchmarks

Benchmarks and evaluations run from a source checkout (`argus_lab/`); they are not part of the installed package.

```
$ python -m argus_lab.bench --target all

  buggytasks    22 / 22  = 100 %   ·  mechanical bugs (console errors, fake delete, auth bypass…)
  darkshop      12 / 12  = 100 %   ·  human-eye bugs (fake scarcity, lying toasts, stale state…)
  ──────────────────────────────────────────────────────────────────────
  total         34 / 34  = 100 %   ·  reproducible from git clone in two commands
```

`34 / 34` is the **capability ceiling**: what is *findable* through the tool surface,
measured by deterministic scripts. It is deliberately separate from *how often a
given model uses the tools well*, which is noisy and reported separately.

Does installing Argus improve an agent? Measure it with the
[paired evaluation harness](evaluation.md): the same model, task, fixture,
initial state and budget, with both arms and failures retained. In the
[0.8 Codex evaluation](evaluation-0.8.md), ten matched pairs, both Argus and
the browser baseline found all 5 predeclared defects. Argus also found one
fixture defect identified after the run. Both had zero observed false positives and equal
declared-goal coverage. Argus used more time and tokens. On four repeated pilot
cases, the targeted update reduced Argus's median calls from 17 to 9. This small
synthetic sample does not establish general superiority.

The no-model [response encoding benchmark](evaluation.md#response-overhead)
compares identical synthetic evidence. Delta mode reduces aggregate result JSON
by 48.25% versus compact mode across those 24 responses, reproduced with 0.14.0.
This measures bytes, **not agent token usage or testing quality**.

<details>
<summary><b>What the fixtures seed</b></summary>

**BuggyTasks** (`:5555`): 22 mechanical bugs in a task app, including console
errors, dead links, a fake delete (the UI says "deleted!" but the data persists on
refresh), auth bypass, NaN dates, off-by-one counts and race conditions. This is
the "scripted E2E could find these" tier.

**DarkShop** (`:5556`): 12 seeded runtime and visual scenarios in a polished-looking
store. They include:
- a hardcoded "Only 3 left!" scarcity claim;
- `-50%` badges where the sale price equals the original;
- a "free shipping over $50" banner contradicted by a flat `$5` at checkout;
- inverted visual hierarchy ("Add to Cart" demoted under a prominent "Subscribe");
- cross-page state drift (a rename sticks on /account, but the navbar greeting doesn't change).

```bash
python test-site/app.py           # BuggyTasks  :5555
python human-eye-fixture/app.py   # DarkShop    :5556
python -m argus_lab.bench --target all
```

</details>

---

## Tool surface

`argus-mcp` starts with the `web` profile: one complete testing loop of exploring, acting, verifying, recording, reporting and re-checking earlier findings. The counts are also available from the installed server:

```bash
uvx --from argus-testing argus-mcp --list-tools
uvx --from argus-testing argus-mcp --tool-profile advanced --list-tools
uvx --from argus-testing argus-mcp --tool-profile screen --list-tools
```

| Profile | Public tools | Intended use |
|---------|-------------:|--------------|
| `web` | 29 | The complete browser testing loop with concise tool descriptions; the default. |
| `advanced` | 62 | Everything in web, plus network mocks, cookies and storage, tabs, dialogs, waits, coordinate input, crawling, and link and performance probes. |
| `screen` | 14 | Native macOS testing through Accessibility and screenshots; enabled separately. |
| `full` | 78 | Every web and screen tool, including screen coordinate input. |

The plugins enable `--live`, which adds `start_computer_use`, `live_checkpoint`,
`computer_use_step` and `record_test_suite` to the web profile for a total
of 33 tools. See the [Live protocol](agent-protocol.md#live-checkpoints).

Earlier profile names still start the server: `agent` and `core` load the `web` profile, so their tool sets change (19 → 29 and 30 → 29 tools).

<details>
<summary><b>Web profile — 29 tools</b></summary>

| Tools | Purpose |
|-------|---------|
| `start_session` | Start an `exploratory`, `visual`, or `regression` browser review; optionally accept `goals`, `constraints`, and `time_budget_minutes`; return the one-time protocol and initial observation. |
| `observe` | Return URL, title, description-keyed interactive elements, counts, visible feedback, ARIA tree, and viewport state. |
| `coverage_update` | Open a goal evidence window with `in_progress`, then mark it `exercised` or `blocked`; terminal states require an explanation and automatically link session evidence. |
| `click_what` | Click the element best matching a natural-language description; return candidates instead of guessing when ambiguous. |
| `type_into` · `select_into` | Resolve a field by description, then type text or select an option. |
| `hover_what` · `press_key` | Exercise hover states and keyboard interactions against description-keyed targets. |
| `resize` · `emulate_device` | Test responsive breakpoints or reopen the page under real mobile touch, UA, DPR, and viewport settings. |
| `upload_file` | Attach one or more local files to a matching file input. |
| `navigate` · `go_back` · `scroll_down` | Navigate directly, return through browser history, or reveal content below the fold. |
| `inspect_element` · `check_layout` | Inspect computed styles, ARIA and markup, or bounded overflow, clipping, small-target, and overlay signals. |
| `screenshot` · `screenshot_diff` | Capture viewport, full-page, or element evidence and produce a red-tint pixel-diff overlay. |
| `get_errors` | Drain correlated console errors and HTTP 4xx/5xx events captured since the previous read. |
| `capsule_save` · `capsule_restore` | Save and restore a named authenticated or seeded browser state, with an optional liveness check. |
| `verify_persistence` | Force a fresh load and return target presence plus the page observation. The target counts as present in the visible text of the page and its frames (open shadow roots included) or a visible field's value, as in `record_bug` verification. Active network mocks are suspended for the load; absence on an unsettled page is inconclusive. This checks persistence, not semantic correctness. |
| `test_action` · `test_form` | Perform a description-keyed action or form submission and return the resulting state diff in one round trip. |
| `regression_check` | Re-test journaled findings for the current origin without requiring another discovery pass. |
| `record_bug` · `record_observation` | Record a finding with evidence and its recheck outcome, or keep a qualitative review note separate. Inspect the receipt rather than treating recording as confirmation. |
| `export_test` | Write a standalone Playwright test from a finding verified on a fresh load: it replays the recorded journey and asserts the opposite of the symptom, verify that it fails on the symptom before adding it to CI. |
| `end_session` | Atomically apply optional final `coverage_updates`, close the active session, and emit HTML, JSON, JUnit, and SARIF reports. Invalid updates keep the session open. |

</details>

<details>
<summary><b>Screen profile — 14 tools</b></summary>

| Tools | Purpose |
|-------|---------|
| `start_screen_session` | Bind to the foreground or a named macOS app after checking Screen Recording and Accessibility permissions. |
| `screen_observe` | Return the foreground app, window title, bounded AX tree, screen coordinates, and a fresh screenshot. |
| `screen_click_what` · `screen_type_into` · `screen_press_key` | Resolve against the AX tree and act through native accessibility, falling back to `cliclick`. |
| `screen_wait_for_stable` | Wait until the target window remains visually stable within a configurable threshold. |
| `screen_launch` · `screen_quit` · `screen_is_running` | Control and inspect an app by localized name, bundle ID, or absolute path. |
| `screen_screenshot_region` | Capture a precise rectangular screen region for fine visual evidence. |
| `screen_session_status` | Report elapsed time, remaining session budget, action counts, and the abort-file path. |
| `record_bug` · `record_observation` · `end_session` | Use the shared evidence, reporting, and teardown tools in screen mode. |
| `screen_click_at` · `screen_hover_at` · `screen_drag` · `screen_keys` · `screen_type_at` | Only in `full`: absolute screen coordinates and multi-key sequences when a native app exposes no useful AX element. |

**Safety:** per-call timeout, a 30-minute session cap, a `~/.argus/abort` panic file that halts every subsequent action and blocks new screen sessions until the user removes it, input sent only while the bound app is frontmost, and a before/after screenshot trail on clicks and typing. A refused, failed or timed-out screen action is reported as an error (`permission_denied`, `backend_error`, `timeout`, or `invalid_argument` for bad arguments and descriptions that match no element or several), not as a completed call.

**Experimental.** Screen mode controls the real desktop and is not covered by CI; its backend is tested with stand-ins plus a manual check against TextEdit. A call that times out reports the timeout while the underlying action may still complete, so do not retry a timed-out click or keystroke blindly. Use it on apps and data you can afford to disturb. No new screen capabilities are planned until it has real integration coverage.

</details>

<details>
<summary><b>Advanced profile — 62 tools</b></summary>

The advanced profile includes every web tool above plus these 33 tools. Use it when a test genuinely needs low-level state, fault injection, multi-tab control, coordinates, or crawling.

| Additional tools | Purpose |
|------------------|---------|
| `paste_into` · `right_click` | Fire a real clipboard paste event or open a target's context menu. |
| `emulate_media` | Emulate dark/light color schemes and reduced-motion preferences. |
| `click_at` · `type_at` · `hover_at` · `drag_at` · `drag_what` | Exercise canvas/WebGL, hover-reveal, and drag-and-drop interfaces by coordinates or description. |
| `drop_file` | Dispatch a real file drop onto a matching dropzone. |
| `set_dialog_handler` | Queue an accept, dismiss, or prompt response for the next JavaScript dialog. |
| `eval_js` | Run arbitrary page-context JavaScript. It remains disabled unless the server also starts with `--unsafe`. |
| `network_requests` · `network_request` | Inspect the bounded request log or retrieve full detail for one matching request. |
| `network_mock` · `network_unmock` · `network_clear_mocks` · `network_clear_log` | Inject canned HTTP responses and independently reset active mocks or captured traffic. |
| `cookies_get` · `cookies_set` · `cookies_clear` | Inspect, seed, or clear browser-context cookies. |
| `storage_get` · `storage_set` · `storage_remove` · `storage_clear` | Inspect and mutate page-local `localStorage` or `sessionStorage`. |
| `tabs_list` · `tabs_switch` · `tabs_close` | Control OAuth, payment, and other popup or multi-tab journeys. |
| `wait_for_text` · `wait_for_request` | Wait for specific visible text or matching outgoing traffic with a bounded timeout. |
| `get_downloads` | Inspect files downloaded during the session, including their paths and sizes. |
| `crawl_site` | Crawl bounded internal pages and collect browser events, link results, and performance evidence. |
| `check_links` · `check_performance` | Probe current-page internal links and expose raw browser performance metrics without auto-certifying generic audit findings. |

To expose `eval_js` as an operational tool rather than a disabled safety stub:

```bash
uvx --from argus-testing argus-mcp --tool-profile advanced --unsafe
```

</details>

---

## Configuration and operations

<details>
<summary><b>Structured results and response modes</b></summary>

Tool responses keep their text and images and add a versioned `structuredContent`
envelope with an output schema. Long workflows include a phase summary in
the final result. To also send phase notifications to clients that request
progress, enable `ARGUS_PROGRESS_NOTIFICATIONS=1`. See the [agent protocol](agent-protocol.md).

For agents that read structured results, add compact responses (the monitor is optional):

```bash
uvx --from argus-testing argus-mcp --response-mode compact --monitor-port 8765
```

`--response-mode delta` is an additional opt-in for clients that can retain and
merge snapshot IDs; keep `compact` if the host cannot reliably resolve bases. Missing
bases require a full `observe`, and verification outcomes and images are never
replaced by cached verdicts. See the [snapshot contract](agent-protocol.md#incremental-observations).

Since 0.10.0, switching to another goal group freezes the previous evidence window
without completing those goals. Deferred findings can name `evidence.goal` or
`evidence.goals`, and fresh-load findings capture the checked page before returning
to the agent's page. See the [evidence contract](agent-protocol.md#finding-evidence-provenance).

</details>

<details id="regression-gates-in-ci">
<summary><b>Regression gates in CI</b></summary>

```bash
argus-regression http://localhost:3000 --output ./argus-reports
```

Exit codes: `0` no known symptom reproduced (or no journal), `1` a known symptom
still reproduces, `2` operational/storage failure, `3` inconclusive. An exit of
zero is not proof of complete application correctness. Automatic regression
uses built-in text/HTTP checks, never write-performing replay. Tests written by
`export_test` run in your own test suite instead.

Since 0.12.2, mixed receipts (such as `1/2`) and storage-reset preconditions
are inconclusive, never a passing gate. Journals from 0.12.1 and earlier lack
complete verification conditions and must be re-recorded. Preserve the old
output directory, use a new `ARGUS_OUTPUT_DIR` when recording the replacement
findings, and point `argus-regression --output` at that new directory once
the findings are confirmed (a finding is journaled when `record_bug` confirms it). An empty directory has no checks;
do not treat that as a successful migration. Older exported Python files do not
update automatically; regenerate them from the new findings.

</details>

<details>
<summary><b>Read-only runtime monitor</b></summary>

```bash
argus-mcp --monitor-port 8765
# Or choose an available port automatically:
argus-mcp --monitor-port 0
```

Open `http://127.0.0.1:8765` for session state, active operation and duration,
last progress, calls, operational failures, findings and recent events. The
selected URL is printed to **stderr**, so stdio MCP messages stay intact.
`ARGUS_MONITOR_PORT` is equivalent; monitoring is off by default.

| Route | Output |
|---|---|
| `/` | Read-only local dashboard |
| `/healthz` | HTTP process liveness |
| `/readyz` | Runtime initialized and not shutting down; 503 otherwise |
| `/api/status` | Versioned state snapshot, counts, capture drops and numeric overhead |
| `/api/events` | Server-Sent Events, `Last-Event-ID` reconnect and gap notices |
| `/metrics` | Prometheus operation, response-byte and component-timing counters |

The monitor binds only to `127.0.0.1`, rejects unrelated Host/Origin headers,
and has no action endpoints. It emits no page contents, URLs, typed values,
screenshots or tool arguments. It is **not an authenticated remote service**;
do not expose it through a public proxy. Event retention is bounded (512 by
default), with at most 32 simultaneous SSE subscribers.

</details>

<details>
<summary><b>Runtime settings, artifacts and limits</b></summary>

Explicit command-line options override environment variables, which override defaults:

| Environment variable | Default |
|---|---:|
| `ARGUS_LIVE` | off for standalone MCP. Set to `1` to enable Live |
| `ARGUS_LIVE_AUTO_OPEN` | on. Use `0` to keep the Live page closed until opened manually |
| `ARGUS_LIVE_PORT` | off. Select a port or `0` for a free port |
| `ARGUS_MONITOR_PORT` | off. Select a separate port for read-only diagnostics |
| `ARGUS_OPERATION_TIMEOUT_S` | 120 seconds |
| `ARGUS_QUEUE_TIMEOUT_S` | 5 seconds |
| `ARGUS_CLEANUP_TIMEOUT_S` | 10 seconds per backend |
| `ARGUS_EVENT_CAPACITY` | 512 events |
| `ARGUS_OUTPUT_DIR` | `./argus-reports` |
| `ARGUS_AUTO_INSTALL_BROWSER` | on; `0` reports a missing Chromium instead of downloading it |
| `ARGUS_PROGRESS_NOTIFICATIONS` | off; `1` sends MCP progress notifications. Off because a notification that reaches Claude Code together with its response makes it restart the server ([details](agent-protocol.md#progress-transport)) |

One runtime owns one active session. Actions and lifecycle changes are
serialized; an operation timeout cancels the action and closes the backend.
Side-effecting actions are never automatically retried. A separate MCP process
is the supported way to run another independently controlled session.

Each run writes its screenshots into its own directory. Reports keep original
screenshots and, by default, reference compact WebP previews under
`report-assets/`; set `ARGUS_PORTABLE_REPORT=1` for a single self-contained HTML
file. Cleanup is explicit and dry-run by default; `.argus` journals and state
capsules are never deleted:

```bash
argus-cleanup --output ./argus-reports --keep-runs 20
argus-cleanup --output ./argus-reports --keep-runs 20 --apply
```

Use `--older-than-days` and `--max-size-mb` for stricter policies. Long sessions
keep bounded event logs (`ARGUS_MAX_NETWORK_EVENTS`, `ARGUS_MAX_ERROR_EVENTS`,
`ARGUS_MAX_DOWNLOAD_EVENTS`, `ARGUS_MAX_DIALOG_EVENTS`) and only read response
bodies for inspectable API traffic (`ARGUS_MAX_RESPONSE_BODY_BYTES`,
`ARGUS_MAX_RESPONSE_READ_BYTES`, `ARGUS_CAPTURE_UNKNOWN_LENGTH_BODY=1`). When a
limit discards old evidence, Argus says so in tool output and the session summary.
Editable installs must be reinstalled after a version change so their metadata
matches the source.

</details>

---

## Local-first security and privacy

Argus runs on your machine and does not send telemetry to an Argus-operated service. Reports and screenshots stay under `./argus-reports` by default; your MCP host and its configured model provider can still receive tool results included in the conversation. Browser actions and native macOS controls can cause real side effects, so use test accounts and non-production data wherever possible.

- **Inputs:** typed, pasted and selected values are held in a session-local
  input vault, not in action traces or exported replay steps. Exported steps that
  need input are marked `requires_input`.
- **Exported tests:** sensitive inputs are read from environment variables.
- **Capsules:** they deliberately contain credentials and are saved with
  owner-only permissions.
- **Approved directories only:** local file uploads and `file://` pages require a
  directory approved in `ARGUS_FILE_ROOTS`.
- **Hidden values:** cookie and storage values are hidden unless
  `ARGUS_ALLOW_SENSITIVE_READS=1`.

Configure these in the MCP host's server environment, not through page content or tool arguments:

```json
{
  "ARGUS_FILE_ROOTS": "[\"/absolute/path/to/test-fixtures\"]",
  "ARGUS_ALLOWED_ORIGINS": "[\"http://localhost:3000\"]"
}
```

The optional origin policy restricts tool targets, not browser network egress.
Read the full [privacy disclosure](../PRIVACY.md) and [security policy](../SECURITY.md)
before using Argus against sensitive systems.

---

## Project layout

```
argus/
├── mcp_server.py      # process entry point and compatibility imports
├── entrypoints/mcp/   # public tool catalog, profiles and MCP adaptation
├── application/       # session manager and focused QA use cases (incl. test export)
├── domain/            # models, errors, states, replay and verification contracts
├── adapters/          # Live, monitoring, logs, file journal, reports, exporters and assets
├── bootstrap.py       # composition root: injected backend/repository factories
├── ports.py           # narrow lifecycle, observation, verification and storage protocols
├── settings.py        # validated, per-runtime configuration
├── browser.py         # Playwright adapter (public operations; private page ownership)
├── screen/            # macOS AX adapter, permissions, safety
├── resolver.py        # description → element (web + screen)
└── cli.py             # argus-regression and argus-cleanup commands
argus_lab/            # repository-only: not in the installed wheel
├── evaluation/        # paired schemas, isolated fixtures, opt-in host runner, adjudication
└── bench/             # deterministic capability benchmark
plugins/              # Claude and Codex plugin bundles with the test skills
test-site/            # BuggyTasks  (22 mechanical bugs)
human-eye-fixture/    # DarkShop    (12 human-eye bugs)
```

Start with [Architecture](architecture.md), [design decisions](decisions.md)
and [Contributing](../CONTRIBUTING.md) for implementation boundaries, tests and
extension points.

---

