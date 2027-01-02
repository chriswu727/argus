# Privacy

Argus is a testing plugin for Claude Code and Codex. The project does not operate an Argus
cloud service, user account system, analytics endpoint, or telemetry collector.

## Data Argus handles

During a test, Argus may process page text, accessibility data, URLs, browser
console and network events, testing goals and constraints, verification targets,
cookies or storage when the corresponding tools are called, screenshots,
downloaded-file metadata, and native macOS accessibility information in screen
mode. Coverage reports omit typed and pasted input values from action references,
but goals, constraints, verification targets, finding titles, expected/actual
outcomes, caller-supplied evidence references, and screenshots are
evidence and may contain application data; do not put secrets in those fields.

Reports, screenshots, reproduction receipts, state capsules, and regression
journals are written locally under `./argus-reports` by default. Set
`ARGUS_OUTPUT_DIR` to choose another location. `argus-cleanup` can plan and
remove complete old report runs while leaving journals and state capsules
untouched; it is a dry run unless `--apply` is passed.

Captured request headers, response headers, request bodies, and inspectable API
response bodies are redacted for common credential-bearing keys before they are
retained. Response bodies are bounded, and binary or oversized bodies are not
loaded for inspection. These safeguards reduce common exposure paths but cannot
recognize every application-specific secret format.

JSON bodies are parsed and recursively redacted; multipart bodies are omitted
from inspection rather than retaining uploaded fields or file bytes. Known
credential-bearing URL parameters and headers are redacted in captured requests.
All built-in report formats use a common redacted copy of the report data,
including visited URLs and nested reproduction evidence. This does not modify
the live session or the journal's executable verification conditions. Journals
remain private local artifacts and may retain sensitive verification URLs,
full assertion text and verification preconditions. The complete execution
predicate stays separate from the public receipt's text preview; a preview
is not a substitute for reviewing artifacts before sharing them.
Screenshots and unlabeled application-specific secrets still require manual review.

Cookie and storage inspection hides values unless the operator enables
`ARGUS_ALLOW_SENSITIVE_READS=1` before startup. This is separate from capsule
capture/restore, which intentionally preserves raw browser state. Local file
inputs require approved directories in `ARGUS_FILE_ROOTS`; see [Security](SECURITY.md).

Since 0.12.1, Argus keeps application URLs, typed/selected values, locator strings and
assertion text out of generated regression test source. Finding descriptions are
omitted, and filenames use the run ID and finding index. All application strings
are supplied through environment variables. The tool returns variable names with
fixed step/purpose labels, not values; an immediate run passes the values in the
child environment without writing a values file by default. Only explicit
`save_private_values=true` retains a raw JSON file in a new local directory;
POSIX permissions are 0700 for the directory and 0600 for the file. A `.gitignore`
ignores the directory's contents. This is not encryption and does not protect
against forced Git adds, archive uploads, backups or access by the local account.
The file persists until the user deletes it. Never publish it. `ARGUS_VALUES_FILE`
lets its matching generated test load it without changing the runner's process
environment. File and environment values require a matching export identity to
prevent accidentally replaying another test's values.
Generated exceptions suppress raw
browser errors; tool results never forward raw subprocess output. These safeguards
are available in 0.12.1. Earlier 0.12.0 exports parameterize only recognized
sensitive inputs; regenerate old tests after upgrading.

Environment variables are not encrypted or isolated from the local account, child
processes, debuggers, process dumps or CI administrators. Do not enable runner
options that dump environments/locals or publish CI secrets, reports or screenshots.
Review any manual edits to generated tests before sharing them. Export protection
does not sanitize the separate application evidence described above.

## Where data can go

- The host may run project test commands under its own permissions. These
  commands can use configured external services. Review them before running.
- An authorized Jira request uses the host's connected tools. Searches send
  queries to Jira. Creating an issue shares the approved details with people
  who can access that project. Argus does not store Jira credentials.
- The MCP host and its configured model provider receive the Argus tool inputs
  and outputs that the host includes in a conversation. Their privacy terms
  apply independently of Argus.
- Browser tests connect to the URLs the user or agent chooses to test, along
  with resources those pages load.
- Argus does not call a model itself and does not require an Argus API key or
  an Argus-operated model service.
- Installing or upgrading through PyPI, `pip`, or `uvx` contacts those package
  distribution services under their own policies.
- When the Chromium build Argus needs is missing, the first session downloads it
  from Playwright's distribution hosts. Nothing about the tested app is sent.
  `ARGUS_AUTO_INSTALL_BROWSER=0` turns this off.
- The optional `argus_lab.evaluation.codex_runner` sends synthetic testing prompts
  and tool evidence to the operator's ChatGPT-backed Codex session only after
  explicit subscription-usage opt-in. It stores local answers, usage, tool traces
  and fixture oracle logs, not model reasoning. Raw traces can contain local
  paths and should remain private. Normal MCP operation never starts this runner.

Argus does not intentionally transmit test artifacts to the project maintainer.
Review reports and screenshots before sharing them because they can contain
sensitive application data.

## Replay inputs and state capsules

Typed, pasted and selected values are stored in a per-session in-memory vault.
Action traces retain opaque references; exports omit those references and mark
input-dependent steps `requires_input`. Closing, replacing, cancelling or timing
out a session clears its vault. This is reference removal, not a guarantee of
cryptographic erasure from Python memory, swap or process dumps. The host already
knows the inputs it supplied. Page content, human-authored evidence, prompts,
console messages and screenshots may independently reveal the same information.

State capsules intentionally contain raw cookies and browser storage. They use
atomic writes, schema validation, owner-only files on POSIX, and a defensive
`.gitignore`. They are not encrypted. They persist until explicitly deleted by
the user; ordinary report cleanup does not remove them. Do not share them.

## Argus Live

The 0.14.0 plugins enable Live by default. Standalone MCP users opt in with
`--live`. Anyone with the private link and local access can see
session evidence, pause or pace a run and submit feedback. The page removes
the token from the address bar and keeps it in tab session storage. The
manual link or a fallback link can appear in host stderr logs. Keep the
link out of chats and reports. Stop the MCP server to invalidate it.

Live shows goals, findings, steps, feedback and available images. Suite
names, counts and short failure examples from the host also appear in
Live and the reports. Keep private data out of test names. The timeline
retains up to 60 steps and 24 MiB of frames in memory until the next run
or shutdown. A submitted note and its selected frame become local report
evidence. The host receives the note and any local evidence path at a
checkpoint. Depending on the host, this may share information with a model.
Common web inputs are masked in Live previews. Other page content, custom
fields, native screen captures and host images can still contain secrets.
Use test accounts and omit typed values from action descriptions.

Host image imports require an approved directory in `ARGUS_FILE_ROOTS`.
Argus saves a normalized PNG under the run's screenshots directory.
Drafting an issue in Live does not send it to Jira. Clipboard contents
and downloads remain outside Argus report cleanup.

## Optional local monitor and diagnostic logs

`--monitor-port` enables a read-only HTTP dashboard on `127.0.0.1` only. Status,
SSE events and metrics contain operation names, timestamps, state, error codes,
run IDs and counts, not tool arguments, page URLs, page text, input values or
images. The event ring is bounded and process-local, not durable audit storage.
Host/Origin validation reduces cross-site access; there is no authentication
against other local processes. Do not expose the port publicly.

Structured Argus diagnostics go to stderr, never the MCP stdout channel.
Operation diagnostics use allowlisted metadata rather than raw arguments or
exception tracebacks. Dependency diagnostics and explicit tool outputs have
their own formats. Review host logs before sharing them.
