from __future__ import annotations

import json
import struct
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

import pytest
import pyvips

from argus.access import AccessPolicy
from argus.application.computer_use import computer_use_step, start_computer_use
from argus.application.exports import export_test
from argus.application.findings import record_bug, record_observation
from argus.application.finish import end_session
from argus.application.live import live_checkpoint
from argus.application.observation import coverage_update
from argus.bootstrap import create_runtime
from argus.domain.contracts import ErrorCode, SessionState
from argus.images import read_rgb, sanitize_screenshot
from argus.settings import Settings


@pytest.fixture
async def host(tmp_path):
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    runtime = create_runtime(
        Settings(
            output_dir=tmp_path / "reports",
            access=AccessPolicy(file_roots=(uploads,), allowed_origins=("https://app.test",)),
            live_port=0,
        )
    )
    try:
        yield runtime
    finally:
        await runtime.shutdown()


async def call(runtime, tool, **kwargs):
    result = await runtime.execute(tool.__name__, tool, **kwargs)
    assert result.error is None, result.value
    return result.value.data


async def checkpoint(runtime):
    data = await call(runtime, live_checkpoint)
    assert data["allowed"] and data["checkpoint_id"]
    return data["checkpoint_id"]


@pytest.mark.parametrize("provider", ["claude", "codex"])
async def test_computer_use_is_host_reported_in_each_report(host, tmp_path, provider):
    started = await call(
        host,
        start_computer_use,
        provider=provider,
        target="https://app.test/basket?token=PRIVATE",
        goals=["Checkout"],
        constraints=["Do not purchase"],
    )
    assert started["source"] == "host_reported" and "live_checkpoint" in started["protocol"]
    assert started["coverage"]["constraints"] == ["Do not purchase"]
    assert host.session.browser is host.session.screen is None
    assert host.state == SessionState.ACTIVE and host.session.computer_use == provider
    await call(host, coverage_update, goal="Checkout", status="in_progress")
    await call(
        host,
        computer_use_step,
        checkpoint_id=await checkpoint(host),
        action="Click <Checkout>",
        outcome="Subtotal $12 for two $12 items. token=PRIVATE",
    )
    logged = await call(
        host,
        record_bug,
        title="Checkout counts only one item",
        severity="high",
        evidence={"expected": "$24", "actual": "$12", "goal": "Checkout"},
    )
    assert logged["evidence_status"] == "observed" and logged["receipt"] is None
    assert logged["source"] == "host_reported" and logged["provider"] == provider
    assert host.session.action_trace == [] and host.session.bugs[0].replay_steps == []
    first = host.live.snapshot()["steps"][0]
    host.live.feedback(
        {"run_id": host.session.run_id, "step_id": first["id"], "text": "Prior frame"}
    )
    ended = await call(
        host,
        end_session,
        coverage_updates=[{"goal": "Checkout", "status": "exercised", "evidence": "$12 shown"}],
    )
    assert not ended["warnings"]
    assert ended["summary"]["actions"] == 1 and ended["summary"]["observations"] == 1
    assert host.state == SessionState.IDLE and not host.session.active
    refs = ended["coverage"]["goals"][0]["evidence_refs"]
    assert refs["actions"] == [{"tool": "computer_use_step", "description": "Click <Checkout>"}]
    assert [f["kind"] for f in refs["findings"]] == ["bug"]
    assert not (tmp_path / "reports/.argus/journal").exists()
    file = Path(ended["report_path"])
    assert "Click &lt;Checkout&gt;" in file.read_text()
    assert "The host reported" in file.read_text()
    doc = json.loads(file.with_suffix(".json").read_text())
    assert doc["computer_use"]["provider"] == provider
    assert doc["computer_use"]["steps"][0]["outcome"].startswith("Subtotal $12")
    assert not doc["findings"][0]["verified"]
    assert "Prior frame" in doc["observations"][0]["evidence"]
    assert doc["observations"][0]["category"] == "live_feedback"
    assert doc["findings"][0]["steps_to_reproduce"][0].startswith(provider)
    junit = ET.parse(file.with_suffix(".junit.xml")).getroot()
    assert (
        junit.find("properties/property[@name='computer_use_source']").get("value")
        == "host_reported"
    )
    assert "UNVERIFIED" in junit.find("testcase").get("name")
    run = json.loads(file.with_suffix(".sarif").read_text())["runs"][0]
    assert run["properties"]["computer_use"] == ended["computer_use"]
    assert all("PRIVATE" not in p.read_text() for p in file.parent.glob("report_*.*"))


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


@pytest.mark.parametrize("color", [[0, 255, 0, 0], [0, 0]])
async def test_screenshots_are_normalized_and_bound_to_the_reported_step(host, tmp_path, color):
    await call(host, start_computer_use, provider="codex", target="Notes")
    source = tmp_path / "uploads/frame.png"
    image = pyvips.Image.black(3000, 150).new_from_image(color)
    raw = image.pngsave_buffer(keep="none")
    source.write_bytes(raw[:33] + _png_chunk(b"tEXt", b"comment\x00PRIVATE") + raw[33:])
    assert b"PRIVATE" in source.read_bytes()
    step = await call(
        host,
        computer_use_step,
        checkpoint_id=await checkpoint(host),
        action="Click Save",
        outcome="Saved",
        screenshot=str(source),
    )
    copy = Path(step["screenshot"])
    assert copy.is_relative_to(host.settings.output_dir)
    assert b"PRIVATE" not in copy.read_bytes()
    saved = pyvips.Image.pngload_buffer(copy.read_bytes())
    assert saved.width == 2048 and saved.bands == 3
    assert saved(0, 0) == [255, 255, 255]
    latest = host.live.snapshot()["steps"][-1]
    assert latest["status"] == "reported"
    assert host.live.frame(latest["id"]) == (copy.read_bytes(), "image/png")
    source.unlink()
    observed = await call(host, record_observation, title="Delay", evidence="Saved after 3s")
    assert observed["screenshot"] == str(copy)
    await call(
        host,
        computer_use_step,
        checkpoint_id=await checkpoint(host),
        action="Reopen",
        outcome="Missing",
    )
    bug = await call(host, record_bug, title="Note disappeared", severity="high")
    assert bug["finding"]["screenshot"] is None
    ended = await call(host, end_session)
    assert not ended["warnings"] and "Testing Timeline" in Path(ended["report_path"]).read_text()


@pytest.mark.parametrize("format_name", ["png", "jpeg", "webp"])
async def test_host_formats_are_reencoded_as_static_rgb_png(host, tmp_path, format_name):
    await call(host, start_computer_use, provider="codex", target="Editor")
    source = tmp_path / "uploads" / "screenshot.bin"
    image = pyvips.Image.black(16, 8).new_from_image([18, 96, 171]).copy(interpretation="srgb")
    source.write_bytes(getattr(image, f"{format_name}save_buffer")())
    step = await call(
        host,
        computer_use_step,
        checkpoint_id=await checkpoint(host),
        action="Open",
        outcome="Ready",
        screenshot=str(source),
    )
    raw = Path(step["screenshot"]).read_bytes()
    assert raw.startswith(b"\x89PNG\r\n\x1a\n") and b"eXIf" not in raw
    image = pyvips.Image.pngload_buffer(raw)
    assert (image.width, image.height, image.bands, image.format) == (16, 8, 3, "uchar")
    assert image(0, 0) == pytest.approx([18, 96, 171], abs=5)


def _animated_png() -> bytes:
    control = struct.pack(">IIIIHHBB", 1, 1, 0, 0, 1, 10, 0, 0)
    return b"".join(
        [
            b"\x89PNG\r\n\x1a\n",
            _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)),
            _png_chunk(b"acTL", struct.pack(">II", 2, 0)),
            _png_chunk(b"fcTL", struct.pack(">I", 0) + control),
            _png_chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")),
            _png_chunk(b"fcTL", struct.pack(">I", 1) + control),
            _png_chunk(b"fdAT", struct.pack(">I", 2) + zlib.compress(b"\x00\x00\xff\x00")),
            _png_chunk(b"IEND", b""),
        ]
    )


def test_host_rejects_animation_oversize_gif_and_arbitrary_loaders(tmp_path):
    frames = pyvips.Image.black(8, 16, bands=3).copy(interpretation="srgb")
    frames = frames.draw_rect([255, 0, 0], 0, 0, 8, 8, fill=True)
    animated = frames.webpsave_buffer(page_height=8, lossless=True)
    assert pyvips.Image.webpload_buffer(animated).get("n-pages") == 2
    for raw in (_animated_png(), animated, frames.gifsave_buffer(page_height=8)):
        with pytest.raises(ValueError):
            sanitize_screenshot(raw, 5 * 1024 * 1024)
        source = tmp_path / "animated"
        source.write_bytes(raw)
        assert read_rgb(source)(0, 0) == [255, 0, 0]
    oversized = pyvips.Image.black(4001, 4000).pngsave_buffer()
    with pytest.raises(ValueError, match="dimensions"):
        sanitize_screenshot(oversized, 5 * 1024 * 1024)
    source = tmp_path / "disguised.png"
    source.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2"/>')
    with pytest.raises(ValueError, match="Unsupported"):
        read_rgb(source)
    with pytest.raises(ValueError, match="Unsupported"):
        sanitize_screenshot(source.read_bytes(), 5 * 1024 * 1024)


async def test_invalid_evidence_does_not_consume_a_step_or_allow_import_bypass(host, tmp_path):
    await call(host, start_computer_use, provider="claude", target="Notes")
    ticket = await checkpoint(host)
    outside = tmp_path / "unapproved.png"
    outside.write_bytes(pyvips.Image.black(5, 5, bands=3).pngsave_buffer())
    symlink = tmp_path / "uploads/link.png"
    symlink.symlink_to(outside)
    malformed = tmp_path / "uploads/fake.png"
    malformed.write_bytes(b"not an image")
    oversized = tmp_path / "uploads/huge.png"
    with oversized.open("wb") as f:
        f.truncate(10 * 1024 * 1024 + 1)
    for path, expected in (
        (outside, ErrorCode.PERMISSION),
        (symlink, ErrorCode.PERMISSION),
        (malformed, ErrorCode.INVALID_ARGUMENT),
        (oversized, ErrorCode.INVALID_ARGUMENT),
    ):
        result = await host.execute(
            "computer_use_step", computer_use_step, "Click", "No response", ticket, str(path)
        )
        assert result.error == expected
    assert (
        await host.execute("record_bug", record_bug, "Bad", "high", {"screenshot": str(outside)})
    ).error
    assert (
        await host.execute(
            "record_observation", record_observation, "Bad", "Invalid", screenshot=str(malformed)
        )
    ).error
    assert not host.session.computer_use_steps and not host.session.screenshots
    await call(host, computer_use_step, checkpoint_id=ticket, action="Click", outcome="No response")
    duplicate = await host.execute(
        "computer_use_step", computer_use_step, "Click", "No response", ticket
    )
    assert duplicate.error and len(host.session.computer_use_steps) == 1


async def test_host_reports_cannot_obtain_verification_receipts(host):
    await call(host, start_computer_use, provider="codex", target="Notes")
    for kwargs in [
        {"verify": {"expect": "present", "target_text": "Missing"}},
        {"verify": {"replay": True}},
        {"evidence": {"target_text": "Missing"}},
        {"evidence": {"expect_status": 404}},
        {"finding_id": f"{host.session.run_id}:1"},
    ]:
        result = await host.execute("record_bug", record_bug, "Broken", "high", **kwargs)
        assert result.error and "host-reported" in result.value
    assert not host.session.bugs
    logged = await call(host, record_bug, title="Problem", severity="high")
    exported = await host.execute("export_test", export_test, logged["finding_id"], run=True)
    assert exported.error == ErrorCode.INVALID_ARGUMENT
    assert not (host.settings.output_dir / "tests").exists()


async def test_host_recording_requires_live_and_a_valid_pre_action_checkpoint(
    host, isolated_runtime
):
    disabled = await isolated_runtime.execute(
        "start_computer_use", start_computer_use, "codex", "Notes"
    )
    assert disabled.error == ErrorCode.PERMISSION and not isolated_runtime.session.active
    await call(host, start_computer_use, provider="codex", target="Notes")
    before = await host.execute("computer_use_step", computer_use_step, "Click", "Saved", "")
    assert before.error and not host.session.computer_use_steps
    issued = await checkpoint(host)
    host.live.control({"run_id": host.session.run_id, "action": "pause"})
    await call(host, computer_use_step, action="Click", outcome="Saved", checkpoint_id=issued)
    assert not (await call(host, live_checkpoint))["allowed"]
    assert len(host.session.computer_use_steps) == 1


async def test_invalid_start_preserves_session_and_replacement_saves_steps(host):
    await call(host, start_computer_use, provider="claude", target="Notes")
    original = host.session
    await call(
        host,
        computer_use_step,
        action="Click Save",
        outcome="Saved",
        checkpoint_id=await checkpoint(host),
    )
    for params in [
        {"provider": "other"},
        {"target": ""},
        {"target": "https://other.test/app"},
        {"target": "file:///tmp/note"},
        {"goals": [""]},
    ]:
        result = await host.execute(
            "start_computer_use",
            start_computer_use,
            **({"provider": "codex", "target": "Notes"} | params),
        )
        assert result.error and host.session is original and original.active
    started = await call(host, start_computer_use, provider="codex", target="Calculator")
    assert not original.active and not host.session.computer_use_steps
    assert "Click Save" in Path(started["unended_run"]["report_path"]).read_text()
