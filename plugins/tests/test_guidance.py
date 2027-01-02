from __future__ import annotations

from inspect import signature
from pathlib import Path

import pytest

from argus.application.operations import LIVE_OPERATIONS, OPERATIONS

PLUGINS = Path(__file__).resolve().parents[1]


@pytest.fixture(params=["claude", "codex"])
def guidance(request):
    bundle = PLUGINS / request.param
    skill = "test" if request.param == "claude" else "argus-test"
    text = (bundle / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    return " ".join(text.split()), " ".join((bundle / "README.md").read_text().split())


def test_suites_use_local_commands_and_only_report_totals_when_live_is_available(guidance):
    skill, readme = guidance
    suites = skill.split("### Existing tests")[1].split("### User journeys")[0]
    assert "CI workflows" in suites and "host terminal" in suites
    assert "paid runs without explicit approval" in suites
    assert "exit status" in suites and "Never infer a pass" in suites
    assert "record_test_suite" not in OPERATIONS
    assert "If `record_test_suite` is available in an active Web or Computer Use session" in suites
    tool = LIVE_OPERATIONS["record_test_suite"]
    for field in signature(tool).parameters:
        assert f"`{field}`" in suites
    for status in ("running", "completed", "blocked", "interrupted"):
        assert f"`{status}`" in suites
    assert "replace totals" in suites and "Omit logs, commands, secrets and test data" in suites
    assert readme.index("## Argus Live") < readme.index("`record_test_suite`")
    assert "33 tools" in readme and "ARGUS_LIVE_AUTO_OPEN=0" in readme
    assert "preview" not in (readme + skill).lower()


def test_combined_summary_preserves_test_failures_and_coverage_gaps(guidance):
    skill, readme = guidance
    summary = skill.split("### One prioritized summary")[1].split("## 5.")[0]
    assert "suite failures, Web and Computer Use" in summary
    assert "user impact" in summary and "without counting them twice" in summary
    assert "command failures" in summary and "skipped, blocked or untested" in summary
    assert "A failing test alone cannot verify a Web bug" in summary
    assert "one summary ordered by impact" in readme


def test_jira_filing_requires_approval_deduplication_and_key_verification(guidance):
    skill, readme = guidance
    jira = skill.split("### Jira")[1].split("### One prioritized summary")[0]
    assert "explicit user authorization for the Jira site, project and scope" in jira
    assert "connected Jira tools" in jira and "connected Jira tools" in readme
    search = jira.index("Search the approved project")
    create = jira.index("Create one issue per distinct")
    verify = jira.index("Verify each returned issue key")
    assert search < create < verify
    assert "Link existing matches" in jira and "local Markdown drafts" in jira
    assert "Share evidence only with permission" in jira
    assert "private Live links, local paths and raw logs" in jira
    assert "never retry creation" in jira[verify:] and "unconfirmed" in jira[verify:]
