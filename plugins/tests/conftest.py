from __future__ import annotations

import sys
from pathlib import Path

import pytest


@pytest.fixture
def live_environment(tmp_path):
    return {
        "ARGUS_OUTPUT_DIR": str(tmp_path / "reports"),
        "ARGUS_LIVE_AUTO_OPEN": "0",
        "BROWSER": f'"{sys.executable}" -c pass %s',
    }


@pytest.fixture
def exercise_live(tmp_path):
    async def run(client, host):
        async def call(name, /, **kwargs):
            result = await client.call_tool(name, kwargs)
            assert not result.isError, result.structuredContent
            return result.structuredContent["data"]

        started = await call("start_computer_use", provider=host, target="Notes fixture")
        assert started["source"] == "host_reported"
        checkpoint = await call("live_checkpoint")
        assert checkpoint["allowed"]
        await call(
            "computer_use_step",
            checkpoint_id=checkpoint["checkpoint_id"],
            action="Click Save",
            outcome="Saved",
        )
        await call("record_test_suite", name="Cart tests", passed=2, failed=1, failures=["Total"])
        ended = await call("end_session")
        assert ended["computer_use"]["provider"] == host
        assert ended["test_suites"][0]["failed"] == 1
        assert ended["test_suites"][0]["source"] == "host_reported"
        assert Path(ended["report_path"]).parent == tmp_path / "reports"
        report = Path(ended["report_path"]).read_text()
        assert "Click Save" in report and "Cart tests" in report and "Total" in report

    return run
