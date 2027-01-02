from __future__ import annotations

import json
from pathlib import Path

import pytest
import pyvips
from playwright.async_api import async_playwright, expect

from argus.access import AccessPolicy
from argus.adapters.live import LiveServer
from argus.application.operations import LIVE_OPERATIONS, OPERATIONS
from argus.bootstrap import create_runtime
from argus.browser import BrowserDriver
from argus.domain.contracts import ErrorCode
from argus.settings import Settings
from argus_lab.evaluation.agent_fixture import agent_fixture


@pytest.fixture
async def live_page(tmp_path):
    runtime = create_runtime(
        Settings(
            output_dir=tmp_path / "reports",
            live_port=0,
            access=AccessPolicy(file_roots=(tmp_path,)),
        )
    )
    server = LiveServer(runtime)
    errors = []

    async def call(tool, **params):
        result = await runtime.execute(tool, (OPERATIONS | LIVE_OPERATIONS)[tool], **params)
        assert result.error is None, result.value
        return result.value

    await server.start()
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch()
            try:
                page = await browser.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                await page.goto(server.url.partition("#")[0])
                await expect(page.locator("#connection")).to_have_text("Access required")
                await page.goto(server.url)
                await expect(page.locator("#connection")).to_have_text("Connected")
                assert "#" not in page.url
                yield runtime, page, call
                assert not errors
            finally:
                await browser.close()
    finally:
        await server.stop()
        await runtime.shutdown()


async def test_web_preview_masks_fields_including_iframes(live_page):
    _, page, _ = live_page
    driver = BrowserDriver()
    driver._page = page
    await page.goto("about:blank")
    await page.set_content(
        "<input value='private'><div contenteditable>secret</div>"
        "<iframe srcdoc='<textarea>private</textarea>'></iframe>"
    )
    shot = pyvips.Image.jpegload_buffer(await driver.live_frame())
    for field in (
        page.locator("input"),
        page.locator("[contenteditable]"),
        page.frame_locator("iframe").locator("textarea"),
    ):
        box = await field.bounding_box()
        point = (int(box["x"] + box["width"] / 2), int(box["y"] + box["height"] / 2))
        assert shot(*point) == pytest.approx((85, 89, 96), abs=5)


async def test_live_pin_survives_navigation_and_reaches_the_report(live_page):
    runtime, page, call = live_page
    goal = "Compare basket and checkout"
    with agent_fixture("cart-buggy") as (origin, events):
        await call("start_session", url=origin, goals=[goal])
        await call("coverage_update", goal=goal, status="in_progress")
        await expect(page.locator("#source")).to_have_text("Argus Web")
        await expect(page.locator("#goals")).to_contain_text(goal)
        await page.locator("#pause").click()
        await expect(page.locator("#single-step")).to_be_enabled()
        held = await runtime.execute("click_what", OPERATIONS["click_what"], description="Checkout")
        assert held.error == ErrorCode.LIVE_HOLD
        assert not any(e["path"] == "/checkout" for e in events)
        await page.locator("#single-step").click()
        await expect(page.locator("#session-state")).to_have_text("One step ready")
        await call("click_what", description="Checkout")
        assert any(e["path"] == "/checkout" for e in events)
        checkout = runtime.live.snapshot()["steps"][-1]["id"]
        image = runtime.live.frame(checkout)[0]
        await expect(page.locator("#step-number")).to_have_text(f"Step {checkout}")
        await expect(page.locator("#timeline .thumb img")).to_have_count(2)
        await page.locator("#expand").click()
        await expect(page.locator("#expand")).to_have_attribute("aria-pressed", "true")
        await page.keyboard.press("Escape")
        await expect(page.locator("#expand")).to_have_attribute("aria-pressed", "false")
        await expect(page.locator("#session-state")).to_have_text("Paused")
        await page.locator("#pause").click()
        await expect(page.locator("#pause")).to_have_text("Pause")
        await page.locator("#frame").click()
        text = "Why did the subtotal change? <img src=x>"
        await page.locator("#note").fill(text)
        await call("click_what", description="Back to basket")
        latest = runtime.live.snapshot()["steps"][-1]["id"]
        assert runtime.live.frame(latest)[0] != image
        await expect(page.locator(f'#timeline [data-step="{latest}"]')).to_be_visible()
        await expect(page.locator("#anchor")).to_have_text(f"Step {checkout}")
        await page.locator("#send").click()
        await expect(page.locator("#feedback")).to_contain_text("Pending")
        assert not await page.locator("#feedback img").count()
        checkpoint = (await call("live_checkpoint")).data
        [note] = checkpoint["feedback"]
        assert note["step_id"] == checkout and note["goals"] == [goal] and note["text"] == text
        assert note["x"] == pytest.approx(0.5, abs=0.01)
        assert note["y"] == pytest.approx(0.5, abs=0.01)
        await expect(page.locator("#feedback")).to_contain_text("Delivered")
        await page.locator("#follow").click()
        await expect(page.locator("#step-number")).to_have_text(f"Step {latest}")
        await page.locator(f'#timeline [data-step="{latest}"]').press("ArrowLeft")
        await expect(page.locator("#step-number")).to_have_text(f"Step {checkout}")
        await expect(page.locator("#marker text")).to_have_text("1")
        await expect(page.locator("#timeline .annotated")).to_have_count(1)
        await page.locator("#draft").click()
        draft = await page.locator("#issue-body").input_value()
        assert text in draft and goal in draft and f"Step: {checkout}" in draft
        draft = draft.replace("## Expected behavior", "## Expected behavior\n\nSubtotal is $24.")
        await page.locator("#issue-body").fill(draft)
        await page.locator("#close").click()
        await page.locator("#draft").click()
        async with page.expect_download() as download:
            await page.locator("#download").click()
        saved = await (await download.value).path()
        assert saved.read_text() == draft
        await page.locator("#close").click()
        report = (await call("end_session")).data["report_path"]
        [observation] = json.loads(Path(report).with_suffix(".json").read_text())["observations"]
        assert text in observation["evidence"] and goal in observation["evidence"]
        assert observation["url"].endswith("/checkout")
        assert Path(observation["screenshot_path"]).read_bytes() == image
        await expect(page.locator("#session-state")).to_have_text("Session finished")
        await expect(page.locator("#pause")).to_be_disabled()


async def test_suite_progress_and_reviewable_jira_draft(live_page):
    _, page, call = live_page
    await call("start_computer_use", provider="codex", target="Checkout")
    await call("record_test_suite", name="Cart", status="running")
    await expect(page.locator("#suites")).to_contain_text("Running")
    await call(
        "record_test_suite", name="Cart", passed=7, failed=1, skipped=2, failures=["<b>Totals</b>"]
    )
    await expect(page.locator("#suites li")).to_have_count(1)
    await expect(page.locator("#suites")).to_contain_text("1 failed")
    await expect(page.locator("#text-origin")).to_contain_text("Project tests")
    await page.locator("#suites summary").click()
    await expect(page.locator("#suites code")).to_have_text("<b>Totals</b>")
    assert not await page.locator("#suites b").count()
    await call(
        "record_bug",
        title="Checkout loses quantity",
        severity="high",
        evidence={
            "steps": ["Add two items", "Open checkout"],
            "expected": "Total $24",
            "actual": "Total $12",
            "url": "https://example.org/cart?private=query",
        },
    )
    await call("end_session")
    await expect(page.locator("#session-state")).to_have_text("Session finished")
    await page.get_by_role("button", name="Draft Jira issue").click()
    draft = await page.locator("#issue-body").input_value()
    assert "Summary: Checkout loses quantity" in draft and "Verification: Observed" in draft
    assert "2. Open checkout" in draft and "Total $24" in draft and "Total $12" in draft
    assert "host-reported" in draft and "private=query" not in draft
    await page.locator("#issue-body").fill("Reviewed subtotal")
    await page.locator("#close").click()
    await page.locator("#draft").click()
    assert "Reviewed subtotal" not in await page.locator("#issue-body").input_value()
    await page.locator("#close").click()
    await page.get_by_role("button", name="Draft Jira issue").click()
    await expect(page.locator("#issue-body")).to_have_value("Reviewed subtotal")
    await page.locator("#close").click()
    await page.set_viewport_size({"width": 360, "height": 780})
    assert await page.evaluate("document.body.scrollWidth <= window.innerWidth")
    await call("start_computer_use", provider="codex", target="Catalog")
    await expect(page.locator("#project-tests")).to_be_hidden()
    await expect(page.locator("#findings li")).to_have_count(0)


async def test_live_computer_use_text_and_image_on_narrow_screen(live_page, tmp_path):
    runtime, page, call = live_page
    await page.set_viewport_size({"width": 360, "height": 780})
    await call("start_computer_use", provider="claude", target="Notes")
    await page.reload()
    await expect(page.locator("#source")).to_have_text("Claude · Computer Use")
    await expect(page.locator("#hint")).to_contain_text("checkpoint")
    checkpoint = (await call("live_checkpoint")).data
    await call(
        "computer_use_step",
        action="Open editor",
        outcome="Empty note",
        checkpoint_id=checkpoint["checkpoint_id"],
    )
    await expect(page.locator("#outcome")).to_have_text("Empty note")
    await expect(page.locator("#text-action")).to_have_text("Open editor")
    await expect(page.locator("#text-result")).to_be_visible()
    await expect(page.locator("#text-result")).to_have_text("Empty note")
    await expect(page.locator("#empty-title")).to_contain_text("No screenshot")
    await expect(page.locator("#frame")).to_be_hidden()
    source = tmp_path / "capture.png"
    source.write_bytes(pyvips.Image.black(300, 600).new_from_image([255] * 3).pngsave_buffer())
    checkpoint = (await call("live_checkpoint")).data
    await call(
        "computer_use_step",
        action="Click Save",
        outcome="Saved",
        checkpoint_id=checkpoint["checkpoint_id"],
        screenshot=str(source),
    )
    await expect(page.locator("#frame")).to_be_visible()
    await expect(page.locator("#frame-help")).to_contain_text("Host-reported")
    assert await page.evaluate("document.body.scrollWidth <= window.innerWidth")
    await page.locator("#note").fill("First session only")
    await call("start_computer_use", provider="codex", target="Other app")
    await expect(page.locator("#source")).to_have_text("Codex · Computer Use")
    await expect(page.locator("#note")).to_have_value("")
    await expect(page.locator("#frame")).to_be_hidden()
    await expect(page.locator("#issue")).to_be_visible()
    draft = await page.locator("#issue-body").input_value()
    assert "First session only" in draft and "Location: Notes" in draft
    await page.locator("#issue-body").fill("Edited draft from the first session")
    await call("start_computer_use", provider="claude", target="Calculator")
    await expect(page.locator("#source")).to_have_text("Claude · Computer Use")
    await expect(page.locator("#issue-body")).to_have_value("Edited draft from the first session")
    await page.locator("#close").click()
    await page.locator("#draft").click()
    assert "first session" not in (await page.locator("#issue-body").input_value()).lower()
