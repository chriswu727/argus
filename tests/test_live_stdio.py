from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest
import pyvips
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from argus.entrypoints.mcp.compat import field


@pytest.mark.parametrize(
    ("mode", "provider", "profile"),
    [("compatible", "codex", "screen"), ("compact", "claude", "web"), ("delta", "codex", "web")],
)
async def test_host_stdio_and_live_share_one_session(tmp_path, mode, provider, profile):
    source = tmp_path / "frame.png"
    source.write_bytes(pyvips.Image.black(64, 32).new_from_image([0, 128, 0]).pngsave_buffer())
    server = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "argus.mcp_server",
            "--live-port",
            "0",
            "--response-mode",
            mode,
            "--tool-profile",
            profile,
        ],
        env={
            "ARGUS_OUTPUT_DIR": str(tmp_path / "reports"),
            "ARGUS_FILE_ROOTS": json.dumps([str(tmp_path)]),
        },
    )
    log = tmp_path / "stdio.log"
    with log.open("w") as errlog:
        async with (
            stdio_client(server, errlog=errlog) as (read, write),
            ClientSession(read, write) as client,
        ):
            initialized = await client.initialize()
            assert "live_checkpoint" in initialized.instructions
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert {
                "start_computer_use",
                "live_checkpoint",
                "computer_use_step",
                "record_test_suite",
                "record_observation",
                "coverage_update",
                "end_session",
            } <= tools.keys()
            assert "checkpoint_id" in field(tools["computer_use_step"], "inputSchema")["required"]
            endpoint = urlsplit(re.search(r"Argus Live \(private\): (\S+)", log.read_text())[1])
            assert endpoint.hostname == "127.0.0.1" and endpoint.port and endpoint.fragment
            origin = f"http://{endpoint.netloc}"
            headers = {"Authorization": f"Bearer {endpoint.fragment}", "Origin": origin}

            async def call(tool, **params):
                result = await client.call_tool(tool, params)
                assert endpoint.fragment not in str(result)
                content = field(result, "structuredContent")
                assert not field(result, "isError"), content
                return content["data"]

            started = await call(
                "start_computer_use", provider=provider, target="Notes", goals=["Save"]
            )
            assert started["source"] == "host_reported"
            await call("coverage_update", goal="Save", status="in_progress")
            checkpoint = await call("live_checkpoint")
            assert checkpoint["allowed"]
            await call(
                "computer_use_step",
                checkpoint_id=checkpoint["checkpoint_id"],
                action="Click Save",
                outcome="Saved",
                screenshot=str(source),
            )
            async with httpx.AsyncClient(base_url=origin, headers=headers, trust_env=False) as http:
                snapshot = (await http.get("/api/live")).json()
                assert snapshot["state"] == "active" and snapshot["source"] == provider
                step = snapshot["steps"][-1]
                assert step["outcome"] == "Saved" and step["frame"] and step["goals"] == ["Save"]
                image = await http.get(f"/api/frames/{step['id']}")
                assert image.headers["content-type"] == "image/png"
                run = {"run_id": snapshot["run_id"]}
                response = await http.post("/api/control", json=run | {"action": "pause"})
                assert response.status_code == 200
                note = {"step_id": step["id"], "x": 0.3, "y": 0.5, "text": "Check persistence"}
                response = await http.post("/api/feedback", json=run | note)
                assert response.status_code == 200
                paused = await call("live_checkpoint")
                assert not paused["allowed"] and paused["feedback"][0]["text"] == note["text"]
                suite = await call("record_test_suite", name="Unit", passed=9, failed=1)
                assert suite["test_suite"]["source"] == "host_reported"
                state = (await http.get("/api/live")).json()
                assert state["paused"] and state["test_suites"] == [suite["test_suite"]]
                assert state["steps"][-1]["operation"] == "record_test_suite"
                ended = await call(
                    "end_session",
                    coverage_updates=[{"goal": "Save", "status": "exercised", "evidence": "Saved"}],
                )
                assert ended["run_id"] == run["run_id"] and not ended["warnings"]
                assert ended["test_suites"] == state["test_suites"]
                assert (
                    ended["computer_use"]["step_count"] == 1
                    and ended["summary"]["observations"] == 1
                )
                html = Path(ended["report_path"]).read_text()
                assert note["text"] in html and "Click Save" in html
                assert endpoint.fragment not in html
                assert (await http.get("/api/live")).json()["state"] == "finished"
