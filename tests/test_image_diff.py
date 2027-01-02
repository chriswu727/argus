from pathlib import Path
from unittest.mock import Mock

import pytest
from pyvips import Image

from argus.application.screenshots import screenshot_diff
from argus.image_diff import write_diff
from argus.images import read_rgb
from argus.screen.backend import ScreenBackend


def _image(path: Path, image: Image) -> Path:
    path.write_bytes(image.pngsave_buffer())
    return path


async def test_screenshot_diff_overlays_pixels_and_preserves_bounds(isolated_runtime, tmp_path):
    session = isolated_runtime.session
    session.browser = Mock(current_url="http://example.test/")
    black = Image.black(10, 10, bands=3)
    grey = black.draw_rect([128, 128, 128], 1, 1, 8, 8, fill=True)
    a = _image(tmp_path / "first.png", black)
    b = _image(tmp_path / "second.png", grey)
    message, artifact = await screenshot_diff(str(a), str(b))
    assert "64.0% of pixels changed" in message and "(1, 1, 9, 9)" in message
    assert Path(session.screenshots[-1].path) == artifact.path
    result = read_rgb(artifact.path)
    assert result.getpoint(0, 0) == [0, 0, 0]
    assert result.getpoint(1, 1) == [255, 0, 0]
    assert result.getpoint(4, 4) == [191, 64, 64]


@pytest.mark.parametrize(
    ("color", "expected"),
    [([25, 25, 25], 0), ([26, 26, 26], 25), ([0, 1, 0], 0), ([0, 0, 255], 25)],
)
def test_isolated_pixel_and_luminance_threshold(tmp_path, color, expected):
    before = Image.black(2, 2, bands=3)
    after = before.draw_rect(color, 1, 1, 1, 1)
    bbox, pct = write_diff(before, after, 25, tmp_path / "result.png")
    assert bbox == (1, 1, 2, 2)
    assert pct == pytest.approx(expected)


def test_screenshot_diff_matches_different_dimensions(tmp_path):
    before = Image.black(40, 30, bands=3)
    after = Image.black(50, 20, bands=3)
    path = tmp_path / "result.png"
    assert write_diff(before, after, 25, path) == (None, 0)
    image = read_rgb(path)
    assert (image.width, image.height) == (40, 20)


def test_screen_stability_waits_for_unmodified_frames(tmp_path):
    first = Image.black(8, 8, bands=3)
    a = _image(tmp_path / "a.png", first)
    b = _image(tmp_path / "b.png", first + 255)
    backend = Mock()
    backend._capture_window.side_effect = [str(a), str(b), str(b), str(b)]
    settled, reason, path, stats = ScreenBackend.wait_for_stable(
        backend, stable_window_ms=2, poll_ms=1
    )
    assert settled and reason == "settled" and path == str(b)
    assert stats["frames"] == 3 and stats["last_diff_pct"] == 0
