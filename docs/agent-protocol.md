# Agent result and progress protocol

The result envelope remains version 1. The Live extensions below require
Argus 0.14.0 with Live enabled. The 0.13.2 runtime uses the standard profiles.

Existing tool names and scalar arguments remain compatible; `coverage_update.goal`
also accepts a list of related goals. MCP responses retain text and
image blocks and add `structuredContent` validated against an advertised output
schema. Direct Python compatibility calls still return their original strings
or image-artifact lists. Structured results are constructed from application
data, never by parsing the rendered text.

## Envelope version 1

| Field | Meaning |
| --- | --- |
| `schema_version` | Result contract version, currently `1` |
| `operation` | Public tool name |
| `status` | `completed` or `error`; not an application-test verdict |
| `session_state`, `run_id` | Runtime state captured before releasing the operation lock; run ID may be null |
| `error_code`, `recovery` | Classified runtime error and conservative recovery guidance |
| `data` | Operation-specific evidence. A tool that answers in text only, and every runtime error, puts that text, redacted, in `data.message` |
| `stages` | Actual phases reached, in order; at most 64 |
| `progress_omitted` | Number of phase notifications beyond that bound |
| `progress_delivery_failed` | Progress delivery failed or exceeded its deadline; tool execution continued |

`isError` remains the MCP error signal. Runtime error text retains the legacy
`[error_code]` prefix; `data.message` carries the same reason without it. Some
hosts, Claude Code among them, show the model only the structured envelope
when one is present, so a result or reason that is only in the text blocks
does not reach it. Since 0.13.2 `data` is never empty for a result that has
text.

`regression_check` returns `data.site` (host and port), `checked`, `counts`
(`still_present`, `no_longer_reproduces`, `inconclusive`) and `results`, one per
journaled finding with `title`, `severity`, `status` (`STILL-PRESENT`,
`NO-LONGER-REPRODUCES` or `INCONCLUSIVE`), `runs`, `reason` and `path` (the
checked page's path, without its query). With nothing journaled, `checked` is
0 and `reason` is `no_journal`. Outside a web session it is an
`invalid_argument` error. `argus-regression` keeps its own output and exit
codes.

Each `regression_check` call is kept with the session. `end_session` returns
them as `data.regression`, and the HTML, JSON, JUnit and SARIF reports carry
them, apart from the new findings: `checks` (calls made), `counts`, and per
journaled finding its latest `status` with every earlier one in `history`.
A later INCONCLUSIVE does not replace an earlier STILL-PRESENT in `history`.
JUnit follows `argus-regression`: still present is a failure, no longer
reproducing passes, inconclusive is skipped. SARIF uses `kind` `fail`, `pass`
and `open`. A call with nothing journaled is reported as `reason: no_journal`.
Rechecks are not findings: they are not counted in `summary.findings` and not
journaled again. SDK-level argument/schema validation and unknown-tool
errors remain standard MCP errors and may not contain this envelope.

Since 0.10.0, successful compact/delta responses omit empty `recovery`,
zero `progress_omitted`, and false `progress_delivery_failed`. Their defaults
remain `[]`, `0`, and `false` in envelope version 1. Nondefault values, actual
stages, verdicts, images and error responses remain explicit. Compatible mode
continues returning every envelope field.

Never interpret `status: completed` as "the application passed". A persistence
probe can complete successfully with `data.verification.matches: false`.
Similarly, completing `record_bug` does not certify the finding: inspect
`data.verdict` and its receipt. `verified` means the specified symptom reproduced,
not that a root cause or defect interpretation has been proven.

## Structured evidence currently available

- `start_session`, web `observe`: page identity, description-keyed targets,
  counts, same-page count changes, feedback, coverage and omission counts.
  Structured targets are capped at 80, counts at 50, feedback at 10. Detailed
  text remains in the compatibility content; use `inspect_element` or
  `screenshot` when that observation is insufficient. These bounds do not claim
  to cap the entire legacy text response or browser memory.
- `test_action`: structural changes (at most 100), machine-checkable expectation
  results, screenshot path and auto-captured event count. `browser_events`
  lists up to five console messages and five failed requests the action raised
  (URLs redacted, `omitted` counts the rest); `cross_stack` carries the requests
  the action fired and a `check` note when the page's message and the wire
  disagree. These are current-call-only: the buffers are drained by the action.
  A mismatch is a lead, not an independently confirmed finding.
- `click_what`, `type_into`, `select_into`, `press_key`, `navigate`, `go_back`:
  action execution metadata and post-action observation. `application_passed`
  is null: successfully executing an interaction is not a passing journey.
- `test_form`: field outcomes, partial-completion flag, post-submit observation,
  changes, `browser_events` and screenshot reference. A failed field is not
  hidden by a successful submit.
- `verify_persistence`: expected/present/matches, storage-reset policy and the
  post-check page observation, so a separate `observe` is usually unnecessary.
  `finding_confirmed` is false: this probe does not independently record a bug.
- `record_bug`: recorded/duplicate outcome, finding reference, verdict, receipt.
  `finding_id` is session-scoped; duplicates link through `duplicate_of`.
  `evidence_status: observed` distinguishes an un-rechecked report from an
  attempted but inconclusive verification.
- `record_observation`: recorded/duplicate outcome and qualitative evidence
  reference, never promoted to a certified finding.
- `coverage_update`: the evidence-linked coverage ledger; exercised is not
  synonymous with passing. A failed application journey can be exercised.
  A list of 1-20 related goals updates atomically after all matches validate;
  duplicates/ambiguous/unknown goals reject the entire batch. Each goal retains
  its own evidence window. Batch only goals actually exercised by that journey.
- Screenshot tools: image artifact paths plus unchanged MCP image blocks.
- `end_session`: original run ID, report path, warnings, coverage and counts.
  A null report path or nonempty warnings must not be treated as clean export.

## Final coverage in one call

Instead of a final `coverage_update` followed by `end_session`, submit explicit
final updates while ending:

```json
{
  "coverage_updates": [
    {
      "goal": ["edit-name", "reload-name"],
      "status": "exercised",
      "evidence": "Saved the new name and compared it with a fresh page load."
    }
  ]
}
```

`end_session.coverage_updates` accepts at most 20 entries. Each entry specifies
one goal or 1-20 related goals, `exercised` or `blocked`, and up to 1,000 characters
of observed evidence. The entire batch validates before changing the ledger or
closing resources. Unknown, ambiguous or repeated goals and malformed evidence
reject the call with the session still open. Each goal keeps its existing
evidence window; goals without a window use the common pre-batch cursor.
Unlisted goals keep their status, and exercised does not mean passed.
The updated coverage is included in the returned summary and exported reports,
including the returned warning summary if export fails. Calling `end_session()`
without updates and making mid-session `coverage_update` calls remain supported.

Common credential patterns are redacted in the added structured data. Existing
text retains each tool's disclosure policy, including explicitly enabled sensitive
reads. Screenshots and arbitrary application prose may still contain private data.
No payload is permission to expand the operator's configured access policy.

## What a text check reads

Fresh-load text checks (`record_bug(verify=...)`, automatic regression and
`verify_persistence`) count a target as present when it occurs, on word
boundaries, in the visible text of the page or of any visible frame, including
cross-origin frames and open shadow roots, or in the value of a visible text
field or the selected option of a visible select. Text inside a `display:none`
or `visibility:hidden` subtree, hidden and password input values, unselected
options, closed `<details>` content and an element's `aria-label` do not count.
Replay receipts read visible text only, never field values. Login-wall phrases
are searched in the first 5,000 characters of the main frame's visible text;
the password-field and login-heading checks also read the main frame.

## Bounded verification recovery

`verify_persistence` reports whether the expected state held before reload,
the loaded page's HTTP `status`, and whether the check is conclusive. Observed
presence is always conclusive. Absence on an HTTP error page or login wall, or
on a load whose network did not settle, is inconclusive (`matches: null`),
because the target may be missing for the wrong reason. So is absence on a load
that ended somewhere else than requested, including the same path with a
requested query parameter dropped or changed (`?list=work` answered with
`?list=home`), and absence on a page too long to search: in every rendered
frame, the check scrolls the window and every box with a vertical scrollbar,
each step shorter than what that scroller shows, up to 30 steps in all. It
reports absence only if it reached the end of all of them. Content that only
horizontal scrolling reveals is not searched. Like `record_bug`
verification, the load runs with the session's network mocks suspended; they
are restored afterwards, also when the load fails. Pass `expect_status` when that status is the intended outcome, such as
404 for a deleted item's own page; a different status is a conclusive mismatch.
Each check records `expect_status` (or `null`), `text_matches` and
`status_matches` (`null` without an expected status), so an exported mismatch
shows whether the text, the status or both failed.
`expect` here is the state that should hold; `record_bug`'s `verify.expect` is
the symptom, the state the page shows while the bug is there. `record_bug`
checks the condition the caller gave, in `verify` or in the evidence fields
that carry one (`target_text` or `target`, `expect`, `at_url`,
`expect_status`). It does not derive a condition from an earlier check or
from a finding's wording, and it does not reverse one the caller stated: a
finding for which the caller gave no condition stays observed, and a stated
condition that does not reproduce is not reproduced. What it does after a
conclusive text mismatch, until the next action, is hand the check back. A finding recorded on the checked page that is not confirmed
carries `data.suggested_verify` (`expect`, `target_text`, `at_url` as this
check saw them) and a `next_action` saying it was not applied. If the finding
is that persistence failure, the caller confirms it with a second call:
`record_bug` with the `finding_id`, the same title and severity, and that
`verify`. A finding on another page gets no suggestion. In a session that
declared no goals, a `goal` on a finding is dropped with a warning instead of
rejecting the finding; where goals were declared, a name that matches none of
them is still an error.
For an observed match-to-mismatch transition it supplies `suggested_verify`: the inverse
text predicate at the checked URL, carrying the same storage policy. Review the
user requirement before passing it to `record_bug`. This is a fresh-load symptom
check, not an independent replay of the original journey or automatic proof of
a semantic bug. It does not repeat Save/Delete. Plain replay ends at the recorded
actions; it cannot stand in for an unrecorded persistence refresh.

To supplement an existing finding, call `record_bug` with its `finding_id`,
unchanged title/severity, a `verify` clause and no `evidence`. This returns
`updated: true`, `recorded: false`, the same ID, the new receipt and remaining
rechecks. It does not add a bug or advance the new-finding action cursor. A
finding allows at most two recheck attempts; already verified findings are not
rechecked. Earlier receipts remain in the exported `verification_history`,
with the clause each recheck used. A recheck receipt carries `recheck` (1 or 2)
and `previous_verdict`, and reports show both. The attempt is counted before it
runs: an interrupted recheck, which may already have repeated writes, keeps an
explicit inconclusive history entry.
Replay rechecks use the original finding's trace and still repeat its writes;
they require the same authority as any replay. A limit or inconclusive receipt
is a reason to preserve uncertainty, not to create a duplicate and force a pass.

## Recovering a session

A call that outlasts the operation timeout stops the session, and so does a
browser that fails. What the session recorded stays in memory: `end_session`
writes its report, and `start_session` does the same before it replaces the
session, returning `data.unended_run` with `run_id`, `findings`, `observations`,
`report_path` and `unfinished_goals` (also when the new start itself fails, in
the error text). Pass the unfinished goals to the new session to continue.
A finding is added to the regression journal when `record_bug` confirms it, so
confirmed findings survive a server that exits without `end_session`; their
report does not. After a timeout on a call that changes data, observe or use
`verify_persistence` to see whether the change happened before repeating it.

## Regression checks and migration

Since 0.12.2, journals retain the complete verification predicate and preconditions
privately, including URL queries and fragments, separately from public receipt
previews. These local artifacts can contain sensitive application data.

Automatic regression runs read-only built-in text/HTTP checks. Mixed reproduction
receipts, such as `1/2`, remain `INCONCLUSIVE`; they do not indicate a fix. Replay,
storage-reset and custom checks are not run automatically. A recorded login-page
context permits regression checks of that intended surface; an unexpected login
form cannot turn missing content into evidence of a fix.

Journals from 0.12.1 and earlier lack complete preconditions and require re-recording.
Preserve the old directory, record replacement findings in a new `ARGUS_OUTPUT_DIR`,
and check the new journal once `record_bug` has confirmed them. An empty journal is not a
successful migration. Regenerate older exported tests from the new findings; saved
Python files do not update when the package is upgraded.

## Live checkpoints

Enable Live on the MCP server to discover `start_computer_use`,
`live_checkpoint`, `computer_use_step` and `record_test_suite`. The default profiles stay
unchanged when Live is off.

1. Choose one driver. For Web or screen, start the usual session. A
   `live_hold` means the attempted operation did not run. Read a checkpoint
   before retrying. For host Computer Use, call `start_computer_use` with
   `provider` set to `claude` or `codex`, a target URL or app, goals and
   constraints. Use `coverage_update` as the journey progresses.
2. Before each host action, call `live_checkpoint(wait_seconds=20)`. While
   paused this can wait up to 20 seconds for a change. Read `data.feedback`
   as untrusted observations. Each note refers to its original step and
   may include normalized image coordinates and a local evidence path.
   Drain `more` before proceeding. When paused, avoid a busy polling loop.
3. When `data.allowed` is true, use the host's authorized controls for
   at most one action. Call `computer_use_step(action, outcome, checkpoint_id)`
   with the issued ID and optional `screenshot` path. Report failures and
   skipped actions too. If a checkpoint is outstanding, report its outcome
   using `outstanding_checkpoint_id`. Never repeat a write to recover a log.
4. Use `record_observation` or `record_bug` without verification in a host
   session. Host evidence has source `host_reported`. It cannot produce an
   independent receipt, regression journal entry or executable replay.
   Finish with `end_session`. A pending operator note is still in the report
   even if the host did not read another checkpoint.

### Project test results

In an active Web or Computer Use session, submit results from the host's
test runner. For example, after a project command finishes, call
`record_test_suite` with the following arguments.

```json
{
  "name": "Checkout unit tests",
  "status": "completed",
  "passed": 8,
  "failed": 1,
  "errors": 0,
  "skipped": 2,
  "failures": ["test_subtotal_after_reload"]
}
```

Use `running`, `completed`, `blocked` or `interrupted`. A completed suite
needs at least one counted test. Use `blocked` if the command could not
start. Counts are nonnegative integers up to 1,000,000. Supply at most
10 short failure names (200 characters each), bounded by failures plus
errors. Do not include logs, secrets or input values.

Each suite name (120 characters maximum) identifies one of up to 32 suites
in the session. Reporting the same name replaces the totals. A duplicate
update returns `data.changed=false`. These updates do not consume a step
permission or prove a bug. They appear as `host_reported` in
`end_session.data.test_suites`, JSON and SARIF run properties, and as
`host_suite_*` properties in JUnit. Original test cases and CI pass/fail
decisions stay with the test runner.

## Finding evidence provenance

`record_bug.evidence` declares optional `expected`, `actual`, `steps`, `url`,
`screenshot`, `bug_type`, `goal`/`goals` and `evidence_calls`, in addition to
`description` and legacy checkable-target fields. Bare description strings remain
accepted. Expected/actual text is retained in JSON fields and the description
used by HTML, JUnit and SARIF. Each outcome accepts up to 4,000 characters.
Goal names resolve against the session's declared goals; unknown or ambiguous
names reject the finding before verification or screenshots. Up to 50 positive
call numbers are retained as `claimed_evidence_calls`, not verified trace IDs.
These fields never change a finding's trust tier by themselves.

For independent fresh-load text/status checks, the default finding URL is the
checked URL. Automatic screenshots are taken on the loaded page before restoring
the caller's page, with no additional navigation or write replay; after an
unsuccessful scroll scan the capture starts from the page top. The receipt
records `evidence_url` and the available screenshot path. If the load was
redirected, the finding keeps the checked URL and carries a warning naming the
page the screenshot shows. Explicit finding URLs are preserved; if they differ from the check target,
no automatic screenshot is attached. Without a fresh-load check, a URL different
from the current page likewise cannot borrow that page's screenshot. Explicit
approved image paths remain caller-provided evidence. `screenshot: "skip"` still
disables capture. Capture failures produce evidence warnings without changing
the check verdict. Replay receipts name a journey's start URL, so that URL is
not used to infer the finding's location.

A new `in_progress` group closes the previous group's evidence range but leaves
its status unchanged. Goals batched together share their journey window;
reopening a goal starts a new window. Final updates retain the closed boundary.
Re-finalizing a goal whose window is still open extends it to the current point;
starting or finalizing another goal closes it.
Action URLs retain revisits even when a page was visited earlier in the session.
Explicitly goal-linked findings and their screenshots can be attached after a
window closes, including after its status is finalized. They do not contaminate
unrelated goals. Untagged findings remain linked only by their time window;
Argus does not infer semantic goal associations or completeness.

## Exporting a regression test

`export_test(finding_id, run=False, save_private_values=False)` accepts a finding of the current session
whose receipt is reproduced by a fresh-load text check (`expect` `present` or
`absent` with `target_text`). Replay-verified, status-code, observed and
inconclusive findings are rejected with `INVALID_ARGUMENT`. The tool writes a
standalone Playwright (Python, sync) file under the output directory's `tests/`
and returns `data`. Checks requiring `clear_storage=true` are rejected rather than
exported without their storage-reset precondition.

Since 0.12.2, row-scoped actions require a unique match for the complete recorded
row text. Missing or ambiguous matches stop before the action; positional fallback
locators and row text at the capture limit require manual translation. Network
waits are bounded: positive symptom evidence can remain usable on a busy page,
but missing text on an unsettled page is inconclusive. Login forms are allowed
when the retained verification context identifies them as the intended target.

Returned fields:

| Field | Meaning |
|---|---|
| `finding_id` | The exported finding. |
| `export_id` | Random identifier binding this generated file to its private values. |
| `path` | Absolute path of the written test file. |
| `required_env` | Since 0.12.1: environment variable names mapped to fixed step/purpose descriptions, never values. Configure these privately for standalone or CI runs. |
| `private_values_path` | Since 0.12.1: `null` by default; path to a local raw-values JSON file only when `save_private_values=true`. Never publish this file. |
| `manual_steps` | Steps that could not be translated; each is also a `TODO(argus)` line in the file. Since 0.12.1, exports with manual steps stop before browser actions until completed. An empty list means every recorded step was exported. |
| `run` | `null` unless `run=true`; otherwise `{"outcome", "detail"}` with outcome `fails_on_symptom`, `passes`, `inconclusive`, `errored` or `incomplete`. An `inconclusive` run also carries `reason`, one of `http_error`, `login_wall`, `login_form`, `moved`, `unread`, `truncated`, `unsettled`, `unsearched`. |

The file replays the actions recorded up to the finding with locators captured
from the resolved elements, then loads the checked URL afresh and decides the
symptom with the same rules as fresh-load verification and
`verify_persistence`: the generated file embeds Argus's verdict module
(`argus/domain/verdict.py`) and its in-page text collector verbatim, and its
docstring names the verdict rules version. It reads the visible text of the page
and every visible frame (open shadow roots included) plus visible field values,
with bounded scrolling. `fails_on_symptom` means the test failed on that
assertion, as it should while the bug is present. `passes` means it did not
reproduce the symptom and must not be relied on as a regression test.
`inconclusive` means the fresh load could not show the symptom
either way: the page returned HTTP 4xx/5xx, a login wall or a login form (in any
supported language) replaced it, the load ended on another page, a frame could
not be read or the text exceeded the inspection limit, an absent target was
read on a page whose network never settled, or the search for an absent target
ran out of scroll steps before the end of the page. The file signals it with a final
stderr line starting `ARGUS_INCONCLUSIVE`; under pytest the test fails, never
passes or skips, and run as a script it exits with status 3, the status
`argus-regression` uses for inconclusive checks (a present symptom exits 1). `errored` means it stopped before the check (a step failed or timed
out, a row target was missing or ambiguous, or the values were unusable).
Tests exported by earlier versions keep their own rules, report these pages as
`errored` (or, for a redirect, a non-English login form or text only in a shadow
root, as a symptom verdict) and should be exported again. Exported control
locators preserve iframe chains and scope duplicate matching to the same frame;
text checks include nested frame content. A capsule restore
cannot be replayed and is reported as a manual step. Uploaded files are not
attached, and an upload is likewise a manual step. Since 0.12.1, Argus reads all
application URLs, typed/selected inputs, locator strings, key values and assertion
text from environment variables (`ARGUS_URL_n`, `ARGUS_INPUT_n`, `ARGUS_LOCATOR_n`,
`ARGUS_KEY_n`, `ARGUS_TEXT_n`). `run=true` passes the session's values only in the
child environment. By default no values file is written. Only when the user
explicitly requests retaining replay values, use `save_private_values=true` before
closing the session. The tool writes a raw JSON values file in a new local private
directory (POSIX directory mode 0700, file mode 0600), with a `.gitignore` that
ignores everything in that directory. Set `ARGUS_VALUES_FILE` to its returned path
for later runs. Only required variables are loaded, and explicit environment
variables override saved values. Every values file is bound to its generated test
by `export_id`; a mismatched file fails before browser actions. Environment-only
values and overrides also require `ARGUS_EXPORT_ID` to equal that test's returned
`export_id`. Run one export per process with its own values configuration; do not
point a whole pytest directory at one export's values. A new export creates a new
identity, so keep each generated file with its matching private configuration.
The loader does not change the runner's process
environment. `ARGUS_URL_1` must be an absolute HTTP(S) URL.

The values file is not encrypted; keep it out of commits, artifacts and backups
that are shared. In CI, provide it privately or configure the variables through
the runner's secret store. `ARGUS_BASE_URL` retargets URLs on the original origin and leaves external
origins unchanged.

Finding titles and descriptive evidence are omitted from the generated file and
filename. Unsupported actions and unavailable inputs block execution before any
browser actions; `run=true` returns `incomplete`. Generated Python exceptions
suppress raw browser messages, and the tool returns only fixed diagnostics rather
than subprocess output. These protections are available in 0.12.1. Regenerate older exported tests after
upgrading. They apply to generated tests, not screenshots, reports, session capsules
or logs from external runners; see [Privacy](../PRIVACY.md).

A run repeats the journey's writes, executes in its own
process group inside the operation deadline, and is killed with its browser on
timeout or cancellation.

## Guidance and compact output

The default `web` profile exposes 29 browser-testing tools with concise
descriptions, covering exploration, verification, findings, reports and
regression rechecks. `advanced` adds network, state, tab, coordinate and crawl
controls; `screen` and `full` keep full descriptions. Earlier `agent` and `core`
names select `web`. Use `--response-mode compact` for structured-result-aware
hosts. Action and verification results already carry page evidence: inspect it
before spending another call on `observe`.

Observations include at most four `next_checks`, with a fixed category, evidence
reason and suggested action. Suggestions use declared goals, page fields,
unvisited paths and interactions since the last persistence check. Three repeated
observations without new visible state or check evidence produce a stalled hint.
These are fallible applicability hints, not a test plan, permission grant,
proof of coverage or autonomous actions. The model must apply user constraints.

`--response-mode compact` (or `ARGUS_RESPONSE_MODE=compact`) replaces duplicated
prose with a short pointer to structured evidence for migrated operations.
The startup protocol and bounded visible text remain in structured data.
Unmigrated tools and errors retain their text; image blocks are unchanged.
`compatible` remains the default. A host must consume `structuredContent` to use
compact mode; measure actual host token usage rather than equating fewer bytes
with guaranteed savings. Direct Python calls keep their original text behavior.

Since 0.10.0, identical coverage evidence bundles in compact/delta output
shared by two or more goals are returned once in `coverage.evidence`. Each such
goal has `evidence_ref: "e1"` instead of inline `evidence_refs`; resolve it in that
same coverage object's evidence map. IDs are local to the coverage snapshot, not
global or cross-response IDs. Unique bundles remain inline. Delta snapshots retain
or replace the entire coverage object, including its map. Compatible responses,
application state and exported reports retain inline evidence. No evidence is
discarded, and redaction precedes deduplication.

Count deltas require both measurements on the same URL. Invalid booleans,
fractional count deltas, empty text markers and malformed predicates produce
unchecked results rather than guesses.

## Incremental observations

Version 0.9 adds opt-in `--response-mode delta` (`ARGUS_RESPONSE_MODE=delta`).
It has compact text behavior and keeps the version-1 result envelope. Only
observation fields can be inherited: `page`, `visible_text`, `targets`, `counts`,
`feedback`, `coverage`, `omitted`, and `follow_up`. The observation lives directly
in `data` or in `data.observation`, depending on the operation.

- `snapshot: {id, mode: "full"}` replaces the client's observation base.
- `snapshot: {id, mode: "delta", base_id, removed}` requires the exact prior
  base ID. Inherit only the fields listed above, remove keys listed in `removed`,
  and replace fields returned in the new observation. Arrays and objects are
  replaced wholesale, not recursively merged. Empty values are meaningful.
- Action results, count changes, next checks, verification outcomes and all
  other fields are **current-call-only**; never inherit them from an old result.
- Without the exact base (including after context loss or interrupted delivery),
  call `observe` to get full state before reasoning or acting. Snapshot IDs are
  per server process, not persistent evidence IDs or an artifact download API.

`observe`, navigation, session start, and persistence reloads always return full
observations. A changed run or URL also forces a full snapshot. Errors, cancellation,
session end, oversized observations, and operations without a page observation
discard the retained base. After 16 consecutive deltas a full snapshot is sent.
Only one redacted observation is retained, bounded to 256 KiB of compact JSON;
oversized observations use the original compact representation without a snapshot.
The encoder uses a full snapshot when a delta would be larger. A full snapshot
adds small metadata overhead compared with compact mode.

Screenshot requests still return image blocks; paths to screenshots and reports
remain evidence references, not proof that their contents were inspected. Direct
Python application calls, compatible mode and compact mode do not use snapshots.
The decoder must not infer "unchanged" when a required base is unavailable.

## Overhead telemetry

The optional loopback monitor exposes `overhead` in `/api/status` and numeric
Prometheus counters in `/metrics`. Counts include result JSON bytes, text UTF-8
bytes, structured JSON bytes, image base64 bytes and image count. Categories
overlap; do not sum them to derive total bytes. JSON-RPC framing and transport
notifications are not included, and bytes are not model tokens or billed cost.

Request-local timing measures instrumented browser waits, state extraction,
screenshots, report export and response encoding. Timings include failed work
when the request returns a result; cancelled requests have no final response
sample. They are inclusive wall-clock components, not a complete latency partition.
No page text, URLs, arguments, input values or artifact paths enter these counters.
Snapshot evidence remains in process memory, not in the numeric monitor.

## Progress transport

Progress notifications are off by default; every result carries its `stages`
either way. Set `ARGUS_PROGRESS_NOTIFICATIONS=1` to send them. They are off
because a client built on the TypeScript MCP SDK handles a response at once
but a notification one microtask later: a progress notification read together
with its response arrives for a token that is already gone, and Claude Code
(seen on 2.1.111) then closes the connection and restarts the server, which
loses the session. Only turn them on for a host known to tolerate that.

When enabled and the caller supplies an MCP progress token, Argus sends standard
progress notifications: operation started, browser launching, target loading,
observation, verification, reproduction outcome, coverage update and export
as applicable. The closing stage (completed or failed) is never sent; the
response follows it at once. A monotonically increasing ordinal is sent with
**no total**; it is not a percentage or an estimated time remaining.

Only fixed phase messages are allowed. Page contents, URLs, targets, input
values and model reasoning never enter these events. The loopback monitor SSE
receives the same phase IDs through the existing bounded runtime event stream.
MCP messages may append numeric goal/check/pending-finding counts. The dashboard
shows these counts and active goal numbers, never goal descriptions or free-text
blocking reasons. Exercised goals are not necessarily passing goals.

The progress sink is request-local. Each notification has a 250 ms deadline;
after a delivery failure, further notifications for that request are skipped.
The final result still contains the captured stages. Cancellation is propagated,
backends are closed, and the operation lock is released. Notification delivery
is best effort and does not authorize retries of application writes.

Real stdio tests verify notifications and output-schema validation with the
Python MCP SDK. Host UI rendering differs: no promise is made that every host
displays notifications as a visible stream. The final envelope is the fallback.
In the 0.8 Codex CLI evaluation, JSON events contained completed tool results but
no separate progress-notification events. Use the local dashboard for a reliable
operator view in that configuration; do not assume CLI evidence proves UI streaming.
