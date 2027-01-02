from __future__ import annotations

from unittest.mock import Mock
from urllib.parse import urlsplit

import httpx
import pytest

from argus.adapters.live import LiveServer
from argus.application.live import LiveSession
from argus.application.progress import progress_scope
from argus.domain.contracts import OperationResult
from argus.entrypoints.mcp.results import to_mcp_result
from argus.entrypoints.mcp.server import create_server
from argus.security import _redact, redact_live_token, redacted_copy


def test_live_links_are_redacted_without_masking_unrelated_fragments(isolated_runtime):
    link = LiveServer(isolated_runtime, 8123).url
    token = urlsplit(link).fragment
    for value in (link, link.replace("127.0.0.1", "localhost"), token):
        assert (
            redact_live_token(f"Visit {value}.") == f"Visit {value.replace(token, '[redacted]')}."
        )
        assert token not in _redact(f"See {value}")
        assert token not in str(redacted_copy({value: [value]}))
    ordinary = "http://localhost:8123/#" + "a" * 43
    assert _redact(ordinary) == ordinary
    assert _redact("argus_live_step") == "argus_live_step"
    with progress_scope() as progress:
        result = to_mcp_result("probe", OperationResult(link), progress)
    assert token not in result.model_dump_json()


@pytest.fixture
async def live(isolated_runtime):
    session = isolated_runtime.live = Mock(spec=["snapshot", "control", "feedback", "frame"])
    session.snapshot.return_value = {"run_id": "demo", "steps": [{"id": 7}]}
    session.control.return_value = {"paused": True}
    session.feedback.return_value = {"id": 1}
    session.frame.side_effect = lambda step: (b"private frame", "image/webp") if step == 7 else None
    server = LiveServer(isolated_runtime)
    await server.start()
    try:
        url = urlsplit(server.url)
        assert (
            url.hostname == "127.0.0.1" and url.port and not url.query and len(url.fragment) >= 40
        )
        origin = f"http://{url.netloc}"
        headers = {"Authorization": f"Bearer {url.fragment}", "Origin": origin}
        async with httpx.AsyncClient(base_url=origin, trust_env=False) as client:
            yield server, client, headers
    finally:
        await server.stop()


async def test_public_assets_do_not_grant_live_access(live):
    server, client, _ = live
    secret = urlsplit(server.url).fragment
    for path, expected in [
        ("/", "text/html"),
        ("/live.js", "text/javascript"),
        ("/live.css", "text/css"),
    ]:
        response = await client.get(path)
        assert response.status_code == 200 and expected in response.headers["content-type"]
        assert response.content and secret not in response.text
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert "'unsafe-inline'" not in response.headers["content-security-policy"]
        assert response.headers["referrer-policy"] == "no-referrer"
    assert (await client.get("/dashboard.js")).status_code == 404


async def test_pasted_live_link_cannot_round_trip_as_feedback(live):
    server, client, headers = live
    output = server.runtime.settings.output_dir
    server.runtime.live = LiveSession(output)
    host = create_server(server.runtime)
    await host.call_tool("start_computer_use", {"provider": "codex", "target": "Sample app"})
    state = (await client.get("/api/live", headers=headers)).json()
    note = {
        "run_id": state["run_id"],
        "step_id": state["steps"][0]["id"],
        "text": "Check subtotal " + server.url,
    }
    response = await client.post("/api/feedback", headers=headers, json=note)
    assert response.json()["ok"]
    token = urlsplit(server.url).fragment
    snapshot = (await client.get("/api/live", headers=headers)).text
    assert "Check subtotal" in snapshot and token not in snapshot
    assert "Check subtotal" not in str(server.runtime.snapshot())
    assert (
        await client.post(
            "/api/control", headers=headers, json={"run_id": note["run_id"], "action": "pause"}
        )
    ).json()["paused"]
    checkpoint = str(await host.call_tool("live_checkpoint", {}))
    assert "Check subtotal" in checkpoint and token not in checkpoint
    await host.call_tool("end_session", {})
    reports = list(output.glob("report_*.*"))
    assert len(reports) == 4 and all(token not in path.read_text() for path in reports)


async def test_bearer_is_only_accepted_in_one_header(live):
    server, client, headers = live
    for path in ("/api/live", "/api/frames/7"):
        response = await client.get(path, params={"token": urlsplit(server.url).fragment})
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"
        assert "private frame" not in response.text and "demo" not in response.text
    for path in ("/api/control", "/api/feedback"):
        for auth in ([], ["Bearer wrong"], [headers["Authorization"], "Bearer wrong"]):
            response = await client.post(
                path,
                headers=[
                    ("Origin", headers["Origin"]),
                    *(("Authorization", value) for value in auth),
                ],
                json={},
            )
            assert response.status_code == 401
    server.runtime.live.control.assert_not_called()
    server.runtime.live.feedback.assert_not_called()
    server.runtime.live.frame.assert_not_called()
    server.runtime.live.snapshot.assert_not_called()


async def test_live_rejects_other_origins_even_with_token(live):
    server, client, headers = live
    for override in [
        {"Host": "other.test"},
        {"Origin": "null"},
        {"Origin": "http://["},
        {"Origin": f"http://localhost:{server.port}"},
        {"Origin": f"http://127.0.0.1:{server.port + 1}"},
        {"Sec-Fetch-Site": "same-site"},
        {"Sec-Fetch-Site": "cross-site"},
    ]:
        for path in ["/", "/api/live", "/api/frames/7"]:
            response = await client.get(path, headers=headers | override)
            assert response.status_code == 403
            assert "access-control-allow-origin" not in response.headers
        response = await client.post("/api/control", headers=headers | override, json={})
        assert response.status_code == 403
    auth = {"Authorization": headers["Authorization"]}
    assert (await client.post("/api/control", headers=auth, json={})).status_code == 403
    assert (await client.get("/api/control", headers=headers)).status_code == 404
    server.runtime.live.control.assert_not_called()


async def test_live_accepts_only_bounded_json_objects(live):
    server, client, headers = live
    response = await client.post("/api/feedback", headers=headers, content="{}")
    assert response.status_code == 415
    headers["Content-Type"] = "application/json"
    for content in (
        b"{",
        b"[]",
        b"null",
        b"\xff",
        b'{"n":1,"n":2}',
        b'{"n":1e999}',
        rb'{"s":"\ud800"}',
    ):
        response = await client.post("/api/feedback", headers=headers, content=content)
        assert response.status_code == 400, content

    async def chunks():
        for _ in range(17):
            yield b" " * 1024
        yield b"{}"

    response = await client.post("/api/feedback", headers=headers, content=chunks())
    assert response.status_code == 413
    server.runtime.live.feedback.assert_not_called()


async def test_live_routes_dispatch_to_session_without_exposing_paths(live):
    server, client, headers = live
    live_session = server.runtime.live
    state = await client.get("/api/live", headers={"Authorization": headers["Authorization"]})
    assert state.json() == live_session.snapshot.return_value
    frame = await client.get("/api/frames/7", headers=headers)
    assert frame.content == b"private frame" and frame.headers["content-type"] == "image/webp"
    assert frame.headers["cache-control"] == "no-store"
    for path in ("/api/frames/8", "/api/frames/-1", "/api/frames/report.txt", "/api/status"):
        assert (await client.get(path, headers=headers)).status_code == 404
    for name, payload in [
        ("control", {"run_id": "demo", "action": "pause"}),
        ("feedback", {"run_id": "demo", "step_id": 7, "text": "Check the total."}),
    ]:
        response = await client.post(f"/api/{name}", headers=headers, json=payload)
        operation = getattr(live_session, name)
        operation.assert_called_once_with(payload)
        assert response.json() == operation.return_value
    live_session.feedback.side_effect = ValueError("Stale step.")
    response = await client.post("/api/feedback", headers=headers, json={})
    assert response.status_code == 409 and response.json() == {"error": "Stale step."}
    live_session.snapshot.side_effect = RuntimeError("private exception details")
    response = await client.get("/api/live", headers=headers)
    assert response.status_code == 500 and "private" not in response.text


async def test_live_requires_opt_in_and_fails_cleanly_on_port_conflict(live):
    server, client, headers = live
    other = LiveServer(server.runtime, server.port)
    assert urlsplit(other.url).fragment != urlsplit(server.url).fragment
    with pytest.raises(OSError):
        await other.start()
    assert (await client.get("/api/live", headers=headers)).status_code == 200
    server.runtime.live = None
    with pytest.raises(RuntimeError, match="Enable Live"):
        await other.start()
