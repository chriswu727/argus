from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from argus.application.operations import LIVE_OPERATIONS, OPERATIONS
from argus.bootstrap import create_runtime
from argus.domain.contracts import ErrorCode
from argus.entrypoints.mcp.compat import ToolError
from argus.entrypoints.mcp.server import create_server
from argus.settings import Settings


@pytest.fixture
async def runtime(tmp_path):
    instance = create_runtime(Settings(output_dir=tmp_path, live_port=0))
    try:
        yield instance
    finally:
        await instance.shutdown()


async def call(runtime, tool, **kwargs):
    result = await runtime.execute(tool, (LIVE_OPERATIONS | OPERATIONS)[tool], **kwargs)
    assert result.error is None, result.value
    return result.value.data


async def test_host_reports_replace_totals_and_preserve_outstanding_permission(runtime):
    await call(runtime, "start_computer_use", provider="claude", target="Basket")
    checkpoint = await call(runtime, "live_checkpoint")
    live = runtime.live
    live.control({"run_id": runtime.session.run_id, "action": "pause"})
    await call(runtime, "record_test_suite", name="Unit", status="running")
    args = dict(name="Unit", passed=9, failed=1, failures=["<test_total> token=PRIVATE"])
    first = await call(runtime, "record_test_suite", **args)
    assert first["changed"] and "PRIVATE" not in str(first)
    retry = await call(runtime, "record_test_suite", **args)
    assert not retry["changed"]
    state = live.snapshot()
    assert len(state["steps"]) == 3 and state["paused"] and state["busy"]
    assert state["test_suites"] == [first["test_suite"]]
    assert state["test_suites"][0]["failures"] == ["<test_total> token=[redacted]"]
    step = state["steps"][-1]
    assert step["status"] == "reported" and "Unit" in step["action"]
    assert "1 failed" in step["outcome"] and not step["frame"] and not step["location"]
    assert not runtime.session.computer_use_steps and not runtime.session.action_trace
    assert live.pending == checkpoint["checkpoint_id"]
    await call(
        runtime, "computer_use_step", action="Open", outcome="OK", checkpoint_id=live.pending
    )
    result = await call(runtime, "end_session")
    assert result["test_suites"] == state["test_suites"] == live.snapshot()["test_suites"]
    assert result["summary"]["actions"] == 1 and result["summary"]["findings"] == 0
    assert not result["warnings"]
    report = Path(result["report_path"])
    assert "&lt;test_total&gt;" in report.read_text() and "No bugs found." not in report.read_text()
    data = json.loads(report.with_suffix(".json").read_text())
    assert data["test_suites"] == result["test_suites"]
    run = json.loads(report.with_suffix(".sarif").read_text())["runs"][0]
    assert run["properties"]["test_suites"] == result["test_suites"]
    xml = ET.parse(report.with_suffix(".junit.xml")).getroot()
    assert xml.find("properties/property[@name='host_suite_1_failed']").get("value") == "1"
    assert not xml.findall("testcase")
    assert all("PRIVATE" not in path.read_text() for path in report.parent.glob("report_*.*"))


async def test_reporting_from_web_neither_captures_the_page_nor_uses_single_step(runtime):
    s = runtime.session
    s.mode = "web"
    s.browser = Mock(current_url="http://localhost/", has_page=True, stop=AsyncMock())
    s.browser.live_frame = AsyncMock(return_value=b"frame")
    live = runtime.live
    await live.completed("start_session", s, (0, 0), None)
    for action in ("pause", "step"):
        live.control({"run_id": s.run_id, "action": action})
    await call(runtime, "record_test_suite", name="Integration", skipped=1)
    s.browser.live_frame.assert_awaited_once()
    assert live.single and live.frame(2) is None and live.steps[2]["status"] == "reported"
    assert not s.steps and not s.coverage_action_trace and not s.bugs
    assert "Integration" not in str(runtime.snapshot())


async def test_no_suite_recording_without_live_and_supported_session(runtime, isolated_runtime):
    suite = LIVE_OPERATIONS["record_test_suite"]
    absent = await runtime.execute("record_test_suite", suite, "Unit", passed=1)
    assert absent.error == ErrorCode.NO_SESSION
    isolated_runtime.session.browser = Mock(current_url="")
    isolated_runtime.session.mode = "web"
    disabled = await isolated_runtime.execute("record_test_suite", suite, "Unit", passed=1)
    assert disabled.error == ErrorCode.PERMISSION
    runtime.session.mode = "screen"
    runtime.session.screen = Mock(stop=AsyncMock())
    screen = await runtime.execute("record_test_suite", suite, "Unit", passed=1)
    assert screen.error == ErrorCode.INVALID_ARGUMENT and not runtime.session.test_suites


async def test_rejects_invalid_totals_and_labels_before_mutating_evidence(runtime):
    await call(runtime, "start_computer_use", provider="codex", target="Tasks")
    server = create_server(runtime)
    with pytest.raises(ToolError):
        await server.call_tool("record_test_suite", {"name": "Unit", "passed": True})
    for invalid in [
        {},
        {"status": "passed"},
        {"passed": True},
        {"failed": -1},
        {"errors": 1_000_001},
        {"name": " ", "passed": 1},
        {"name": "x" * 121, "passed": 1},
        {"passed": 1, "failures": ["test_bug"]},
        {"failed": 1, "failures": ["log\ntrace"]},
        {"failed": 1, "failures": ["x" * 201]},
        {"failed": 11, "failures": ["test"] * 11},
    ]:
        result = await runtime.execute(
            "record_test_suite",
            LIVE_OPERATIONS["record_test_suite"],
            **({"name": "Unit"} | invalid),
        )
        assert result.error == ErrorCode.INVALID_ARGUMENT, invalid
    assert not runtime.session.test_suites and len(runtime.live.steps) == 1


async def test_suite_limit_allows_updates_and_abandoned_session_preserves_results(runtime):
    await call(runtime, "start_computer_use", provider="codex", target="Tasks")
    for i in range(32):
        await call(runtime, "record_test_suite", name=f"Suite {i}", status="blocked")
    overflow = await runtime.execute(
        "record_test_suite", LIVE_OPERATIONS["record_test_suite"], "Other", passed=1
    )
    assert overflow.error == ErrorCode.INVALID_ARGUMENT
    await call(runtime, "record_test_suite", name="Suite 0", status="interrupted", passed=1)
    data = await call(runtime, "start_computer_use", provider="codex", target="Other")
    saved = Path(data["unended_run"]["report_path"])
    suites = json.loads(saved.with_suffix(".json").read_text())["test_suites"]
    assert len(suites) == 32 and suites[0]["status"] == "interrupted"
    assert not runtime.session.test_suites and not runtime.live.snapshot()["test_suites"]


async def test_live_finding_draft_has_bounded_reproduction_details_without_private_urls(runtime):
    await call(runtime, "start_computer_use", provider="codex", target="Tasks")
    await call(
        runtime,
        "record_bug",
        title="Reset form",
        severity="high",
        evidence={
            "url": "https://user:PRIVATE@example.test/edit?secret=PRIVATE#PRIVATE",
            "description": "token=PRIVATE " + "x" * 1500,
            "steps": ["Navigate to https://example.test/edit?anything=PRIVATE"] + ["y" * 400] * 15,
        },
    )
    runtime.session.bugs[0].screenshot_path = "/PRIVATE/screenshot.png"
    (finding,) = runtime.live.snapshot()["findings"]
    assert finding["url"] == "https://example.test/edit" and "PRIVATE" not in str(finding)
    assert finding["steps"][0] == "Navigate to https://example.test/edit"
    assert len(finding["steps"]) == 12 and len(finding["steps"][-1]) == 300
    assert len(finding["description"]) == 1200 and finding["status"] == "observed"
