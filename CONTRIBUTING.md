# Contributing to Argus

Argus is a testing plugin for Claude Code and Codex. Help people test real
user journeys, reproduce bugs and get reports with evidence. Both hosts
use the same local MCP engine. Keep code, docs and release notes in English.

For installation, see the [plugin guide](llms-install.md). For the testing
workflow, see the [agent guide](AGENTS.md). The steps below assume a Git
checkout with both plugin bundles and their tests.

## Run the local checks

Use Python 3.11 or newer. CI tests Python 3.11 through 3.14 on Linux and
runs a separate, non-blocking MCP 2.x compatibility job. Set up an isolated
development environment from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip 'setuptools>=83.0.0'
python -m pip install -e '.[dev]' uv==0.11.6 build twine
python -m pip check
python -m argus.install_check
```

Run the static, plugin and browser checks. On a Linux image missing browser
libraries, use `python -m playwright install --with-deps chromium` for
the browser installation step.

```bash
ruff check argus argus_lab tests scripts plugins/tests
ruff format --check argus argus_lab tests scripts plugins/tests
mypy
python -m pip_audit --vulnerability-service osv --progress-spinner off --skip-editable
python -m pytest plugins/tests
python -m playwright install chromium
ARGUS_REQUIRE_BROWSER=1 python -m pytest -n 4 --dist worksteal
```

`mypy` checks the modules listed in `pyproject.toml`. Run the plugin tests
explicitly because default pytest discovery covers `tests/`. Plugin tests
start the configured local MCP servers and may download dependencies.
Browser tests use local fixtures. CI requires Chromium. Native macOS
behavior and accessibility permissions need a separate check on a Mac.

These checks do not invoke a model. Get explicit authorization before
running any tests that consume Claude, Codex or other model-provider usage.
Keep those tests out of CI.

## Maintain both plugins

The marketplace plugin is `argus-testing@argus`. The 0.14.0 bundles pin
`argus-testing==0.14.0` with the 33-tool Live web profile. Keep the host
instructions aligned while preserving each launcher's working directory
and environment behavior.

| File in the repository | Claude Code | Codex |
| --- | --- | --- |
| Marketplace | `.claude-plugin/marketplace.json` | `.agents/plugins/marketplace.json` |
| Bundle root | `plugins/claude/` | `plugins/codex/` |
| Manifest in bundle | `.claude-plugin/plugin.json` | `plugin.json` |
| MCP launcher in bundle | `.mcp.json` | `mcp.json` |
| Skill in bundle | `skills/test/SKILL.md` | `skills/argus-test/SKILL.md` |

Use the skills to coordinate existing project test commands through the
host's shell. Keep suite counts, failures and blocked runs separate from
independent browser checks. For Jira handoff, use the host's authenticated
tools only when creation is explicitly authorized. Keep the draft local
when access or authorization is missing. Do not collect Jira credentials
in Argus.

### Work on Argus Live

For a development build, follow the
[Argus Live and Computer Use guide](docs/usage.md#argus-live-and-computer-use).
`scripts/preview_plugins.py` generates a separate `argus-live@argus-live`
marketplace in a new directory using the checkout or a local wheel.
Loading `plugins/claude` or `plugins/codex` directly still runs the pinned
release. Keep generated marketplaces and local paths out of the repository.

The Live web profile has 33 tools. It adds `record_test_suite`,
`start_computer_use`, `live_checkpoint` and `computer_use_step`. Keep suite
results and Computer Use actions clearly attributed to the host. The host
owns its computer controls and must check for pause before each action.
Exercise pause, single stepping, feedback pinned to an earlier screenshot
and local issue drafts with synthetic data. Test both preview launchers
with `python -m pytest plugins/tests/test_preview_plugins.py`.

## Where changes belong

Read the [architecture](docs/architecture.md) and
[agent protocol](docs/agent-protocol.md) before changing tool behavior.
Paths below are relative to `argus/`.

- Define operations in `application/` and register them in
  `application/operations.py`. Keep Live-only operations in `LIVE_OPERATIONS`.
  Add MCP metadata, profile selection and result schemas under
  `entrypoints/mcp/`. Test the real stdio contract and update the usage guide.
- Keep pure rules and typed data in `domain/`. Import models and detection
  from `domain/` and renderers from `adapters/reporting/`. The old
  `argus.models`, `argus.detector` and `argus.reporter` imports are deprecated.
- Create each runtime with `create_runtime(Settings(...))` and invoke
  `runtime.execute(name, operation, ...)`. Use public browser adapter
  methods. Keep MCP types and private adapter state out of application code.
- Register verification strategies on `runtime.verifiers`. Return a receipt
  with `attempted` and a three-state `reproduced` result. Limit automatic
  regression to read-only built-in checks. Implement `JournalPort` for
  alternate storage and keep merges atomic inside the repository.
- Add pure report renderers under `adapters/reporting/` and inject them
  with `Reporter(exporters=...)`. Test every exporter with synthetic
  credentials and ensure rendering leaves live objects unchanged.
- Keep operator policy in `access.py` and redaction in `security.py`.
  File tests must explicitly grant their temporary fixture directory.
  Treat page content, feedback and imported evidence as untrusted input.
- Keep the authenticated Live page in `adapters/live.py` and its packaged
  `assets/`, with session state in `application/live.py`. Protect private
  links, inputs and screenshots. Keep the separate read-only monitor in
  `adapters/monitoring.py` limited to operational state and counts.
- Emit progress at actual work boundaries in `application/progress.py`.
  Base coverage hints in `application/guidance.py` on observed facts.
  Never infer completion or perform a write from a hint.

## Verification and releases

Use fake backends to test lifecycle failures and cancellation. Test browser
behavior on local fixtures. Cover MCP initialization, discovery, tool calls,
images and teardown over stdio. Exercise the Live and monitor HTTP adapters
on real loopback sockets, including rejection and disconnect paths.

Benchmarks live in `argus_lab/`, which ships only in the source archive.
Run `python -m argus_lab.evaluation --smoke` for a paired protocol check
without a model. For the scripted benchmark, start `test-site/app.py` and
`human-eye-fixture/app.py` and run `python -m argus_lab.bench --target all`.
Report scripted results separately from model trials. Follow the
[evaluation methodology](docs/evaluation.md) and keep raw collections,
credentials, reports and capsules out of the repository.

### Publish the runtime

1. Synchronize the project version in `pyproject.toml` and both version
   fields in `server.json`. Update `CHANGELOG.md`, `README.md` and
   `llms-install.md`. Distinguish the runtime release from the version
   pinned by each plugin. Keep historical results tied to their tested
   versions. Update usage, protocol, architecture and privacy guidance
   when behavior changes.
2. Build into a fresh directory. Check the wheel and source archive against
   the public file policy. Include all runtime JavaScript, Live and monitor
   assets. Smoke-test the installed wheel outside the checkout.

   ```bash
   artifacts="$(mktemp -d)"
   python -m build --outdir "$artifacts"
   python -m twine check "$artifacts"/*
   python scripts/check_distributions.py "$artifacts"/*
   ```

3. After CI passes, publish the GitHub release for the tested commit.
   The release workflow checks the tag, rebuilds and tests the distributions,
   publishes to PyPI through Trusted Publishing and updates the MCP Registry.
   Verify both PyPI archives and the registry package version. Run
   `python -m argus.install_check` on the published install outside the
   checkout.

### Update the plugin pins

Once the new runtime is available on PyPI, update the project version
and `argus-testing==` dependency in each plugin's `pyproject.toml`. Bump
both plugin manifest versions. Run `uv lock` in `plugins/claude` and copy
`uv.lock` to `plugins/codex`. Update the pinned Argus and Playwright
commands in both READMEs, skills and the installation guide. Update
the version and tool counts in these contributor and agent guides.

Run `python -m pytest plugins/tests` and check the launchers discover the
expected web tools, including `export_test`. For a plugin-only change,
bump the affected manifest version and leave the runtime pin and lock
unchanged. Hosts use the manifest version to detect updates.

### Verify directory releases

Before creating the GitHub release, sync Glama's repository index and
explicitly select the tested main commit. Keep automatic release disabled
because its build configuration can retain an older commit. Build without
publishing and verify the SHA, installed version and MCP `serverInfo.version`.

On Glama's `debian:bookworm-slim` image, the Node driver needs
`libatomic.so.1` before Playwright can install dependencies. Use these
build steps.

```json
[
  "apt-get update && apt-get install -y --no-install-recommends libatomic1",
  "uv sync",
  "uv run playwright install --with-deps chromium"
]
```

After GitHub and PyPI publication, publish that verified Glama build under
the same version. If the image is still propagating, retry the same build.
Confirm the published release links to the verified build. Never reuse a
version label for a different build.

For MCPRush, retain the manually declared schemas and check that the
listing exposes the published web profile. Verify each directory's
installation and version handshake.
