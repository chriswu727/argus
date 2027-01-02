from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from argus.application.computer_use import computer_use_step, start_computer_use
from argus.application.finish import end_session
from argus.application.live import live_checkpoint
from argus.application.observation import coverage_update
from argus.bootstrap import create_runtime
from argus.domain.contracts import ErrorCode, OperationError, Rejection, ToolText
from argus.entrypoints.mcp.server import tool_names
from argus.mcp_server import _open_live
from argus.settings import Settings


@pytest.fixture
async def runtime(tmp_path):
    instance = create_runtime(Settings(output_dir=tmp_path, live_port=0))
    try:
        yield instance
    finally:
        await instance.shutdown()


async def call(runtime, operation, *args, **kwargs):
    result = await runtime.execute(operation.__name__, operation, *args, **kwargs)
    assert result.error is None, result.value
    return result.value.data


def test_live_settings_and_discovery_are_opt_in():
    assert Settings.from_env({}).live_port is None
    assert Settings.from_env({"ARGUS_LIVE": "1"}).live_port == 0
    assert not Settings.from_env({"ARGUS_LIVE_PORT": "0"}).live_open
    headless = Settings.from_env({"ARGUS_LIVE_AUTO_OPEN": "0"}, live_open=True)
    assert headless.live_port == 0 and not headless.live_open
    assert Settings.from_env({"ARGUS_LIVE_AUTO_OPEN": "0"}).live_port is None
    custom = Settings.from_env(
        {"ARGUS_LIVE": "1", "ARGUS_LIVE_AUTO_OPEN": "off", "ARGUS_LIVE_PORT": "9090"}
    )
    assert custom.live_port == 9090 and not custom.live_open
    with pytest.raises(ValueError):
        Settings(live_port=65536)
    with pytest.raises(ValueError):
        Settings(live_port=8333, monitor_port=8333)
    assert len(tool_names("web")) == 29
    assert tool_names("web", live=True) - tool_names("web") == {
        "start_computer_use",
        "live_checkpoint",
        "computer_use_step",
        "record_test_suite",
    }


async def test_opens_only_after_first_successful_start(runtime, monkeypatch):
    opened = Mock(return_value=True)
    monkeypatch.setattr("webbrowser.open", opened)
    task = asyncio.create_task(_open_live(runtime.live.started, "private-link"))
    invalid = await runtime.execute("start_computer_use", start_computer_use, "other", "App")
    assert invalid.error and not task.done()
    opened.assert_not_called()
    await call(runtime, start_computer_use, "claude", "Notes")
    await asyncio.wait_for(task, 2)
    await call(runtime, start_computer_use, "codex", "Calculator")
    opened.assert_called_once_with("private-link", new=2, autoraise=False)


async def test_wait_for_feedback_and_one_action_without_holding_the_lock(runtime):
    await call(runtime, start_computer_use, "codex", "Notes")
    live = runtime.live
    run = {"run_id": runtime.session.run_id}
    live.control(run | {"action": "pause"})
    waiting = asyncio.create_task(call(runtime, live_checkpoint, wait_seconds=20))
    await asyncio.sleep(0)
    assert not waiting.done() and not runtime.lock.locked()
    live.feedback(run | {"step_id": 1, "text": "Review the title"})
    note = await asyncio.wait_for(waiting, 2)
    assert not note["allowed"] and note["feedback"][0]["text"] == "Review the title"
    waiting = asyncio.create_task(call(runtime, live_checkpoint, 20))
    await asyncio.sleep(0)
    live.control(run | {"action": "step"})
    issued = await asyncio.wait_for(waiting, 2)
    assert issued["allowed"] and not issued["feedback"]
    repeated = await call(runtime, live_checkpoint)
    ticket = issued["checkpoint_id"]
    assert not repeated["allowed"] and repeated["outstanding_checkpoint_id"] == ticket
    with pytest.raises(ValueError):
        live.control(run | {"action": "step"})
    await call(runtime, computer_use_step, "Open", "Opened", ticket)
    assert not (await call(runtime, live_checkpoint))["allowed"]
    stale = await runtime.execute("computer_use_step", computer_use_step, "Open", "Again", ticket)
    assert stale.error and len(runtime.session.computer_use_steps) == 1
    live.control(run | {"action": "step"})
    switch = await runtime.execute("start_computer_use", start_computer_use, "claude", "Other")
    assert switch.error == ErrorCode.LIVE_HOLD and live.paused and live.single


@pytest.mark.parametrize("closing", [False, True])
async def test_wait_exits_promptly_on_end_or_shutdown(runtime, closing):
    await call(runtime, start_computer_use, "claude", "Notes")
    live = runtime.live
    run = {"run_id": runtime.session.run_id}
    live.control(run | {"action": "pause"})
    waiting = asyncio.create_task(runtime.execute("live_checkpoint", live_checkpoint, 20))
    await asyncio.sleep(0)
    assert not waiting.done()
    if closing:
        await runtime.shutdown()
    else:
        await call(runtime, end_session)
    result = await asyncio.wait_for(waiting, 2)
    assert result.error == (ErrorCode.BUSY if closing else ErrorCode.NO_SESSION)
    assert live.state == "finished"
    with pytest.raises(ValueError):
        live.control(run | {"action": "resume"})


async def test_old_run_and_expired_frames_cannot_receive_new_notes(runtime):
    await call(runtime, start_computer_use, "claude", "App")
    live = runtime.live
    run = {"run_id": runtime.session.run_id}
    for i in range(9):
        live.feedback(run | {"step_id": 1, "text": f"Note {i}"})
    first = await call(runtime, live_checkpoint)
    assert not first["allowed"] and first["more"] and len(first["feedback"]) == 8
    second = await call(runtime, live_checkpoint)
    assert second["allowed"] and not second["more"] and len(second["feedback"]) == 1
    ticket = second["checkpoint_id"]
    for i in range(61):
        if i:
            ticket = (await call(runtime, live_checkpoint))["checkpoint_id"]
        await call(runtime, computer_use_step, f"Scroll {i}", "Next page", ticket)
    assert live.dropped == 2 and len(live.steps) == 60
    with pytest.raises(ValueError):
        live.feedback(run | {"step_id": 1, "text": "Expired"})
    await call(runtime, start_computer_use, "codex", "App")
    assert list(live.steps) == [63] and not live.notes
    with pytest.raises(ValueError):
        live.feedback(run | {"step_id": 63, "text": "Old run"})


async def test_current_goal_and_live_step_id_survive_into_the_report(runtime):
    await call(runtime, start_computer_use, "codex", "Editor", goals=["Save", "Close"])
    for goal in ("Save", "Close"):
        await call(runtime, coverage_update, goal, "in_progress")
        ticket = (await call(runtime, live_checkpoint))["checkpoint_id"]
        step = await call(runtime, computer_use_step, goal, "Done", ticket)
        latest = runtime.live.snapshot()["steps"][-1]
        assert latest["goals"] == [goal] and latest["id"] == step["live_step_id"]
    runtime.live.feedback({"run_id": runtime.session.run_id, "step_id": 3, "text": "Check close"})
    report = Path((await call(runtime, end_session))["report_path"])
    doc = json.loads(report.with_suffix(".json").read_text())
    assert doc["computer_use"]["steps"][1]["live_step_id"] == 3
    assert "<td>2</td><td>3</td><td>Close</td>" in report.read_text()
    assert "Live feedback · step 3" in report.read_text()


async def test_pacing_pause_and_redacted_errors_in_web_mode(runtime, monkeypatch):
    live = runtime.live
    s = runtime.session
    s.mode = "web"
    s.browser = Mock(has_page=False, current_url="", stop=AsyncMock())
    await live.completed("start_session", s, (0, 0), None)
    run = {"run_id": s.run_id}
    for bad in (True, 2, 4000):
        with pytest.raises(ValueError):
            live.control(run | {"action": "pace", "pace_ms": bad})
    live.control(run | {"action": "pace", "pace_ms": 3000})
    live.last_step = time.monotonic()
    sleep = AsyncMock(side_effect=lambda _: live.control(run | {"action": "pause"}))
    with monkeypatch.context() as scoped:
        scoped.setattr("asyncio.sleep", sleep)
        with pytest.raises(OperationError, match="Live paused"):
            await live.before("click_what")
    assert 0 < sleep.await_args.args[0] <= 3
    live.control(run | {"action": "pace", "pace_ms": 0})
    live.control(run | {"action": "resume"})
    rejected = AsyncMock(return_value=Rejection("PRIVATE"))
    await runtime.execute("click_what", rejected)
    assert live.steps[2]["status"] == "error" and "PRIVATE" not in str(live.snapshot())
    duplicate = ToolText("Duplicate", {"recorded": False, "duplicate_of": "first"})
    await runtime.execute("record_bug", AsyncMock(return_value=duplicate))
    assert "Duplicate" in live.steps[3]["outcome"]
