"""Bounded raster decoding for local screenshots and report previews."""

from __future__ import annotations

from pathlib import Path

import pyvips

MAX_HOST_BYTES = 10 * 1024 * 1024
_MAX_FILE_BYTES = 64 * 1024 * 1024
_PNG = b"\x89PNG\r\n\x1a\n"


def _check_static_png(raw: bytes) -> None:
    # The PNG loader silently decodes the default frame of an animated PNG.
    offset = len(_PNG)
    while offset + 12 <= len(raw):
        size = int.from_bytes(raw[offset : offset + 4], "big")
        kind = raw[offset + 4 : offset + 8]
        if kind in (b"acTL", b"fcTL", b"fdAT"):
            raise ValueError("Animated screenshots are not accepted.")
        offset += 12 + size
        if kind == b"IEND" and size == 0:
            return
    raise ValueError("Incomplete PNG.")


def _decode(raw: bytes, *, host: bool) -> pyvips.Image:
    if raw.startswith(_PNG):
        if host:
            _check_static_png(raw)
        loader = pyvips.Image.pngload_buffer
    elif raw.startswith(b"\xff\xd8\xff"):
        loader = pyvips.Image.jpegload_buffer
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        if host and raw[12:16] == b"VP8X" and len(raw) > 20 and raw[20] & 2:
            raise ValueError("Animated screenshots are not accepted.")
        loader = pyvips.Image.webpload_buffer
    elif not host and raw.startswith((b"GIF87a", b"GIF89a")):
        loader = pyvips.Image.gifload_buffer
    else:
        raise ValueError("Unsupported screenshot format.")

    image = loader(raw, access="sequential", fail_on="warning")
    limit = 16_000_000 if host else 64_000_000
    if image.width * image.height > limit or max(image.width, image.height) > 65_535:
        raise ValueError("Screenshot dimensions are too large.")
    if host and image.get_typeof("n-pages") and image.get("n-pages") > 1:
        raise ValueError("Animated screenshots are not accepted.")

    # Flatten before resizing so invisible pixels cannot bleed into the preview.
    rgb = image.colourspace("srgb")
    if rgb.hasalpha():
        rgb = rgb.flatten(background=[255, 255, 255])
    rgb = rgb.copy(xres=1, yres=1).copy_memory()
    for key in rgb.get_fields():
        rgb.remove(key)
    return rgb


def read_rgb(path: Path) -> pyvips.Image:
    """Read a static screenshot or the first frame, detached from the source file."""
    if not path.is_file():
        raise ValueError("Expected a screenshot file.")
    with path.open("rb") as source:
        raw = source.read(_MAX_FILE_BYTES + 1)
    if len(raw) > _MAX_FILE_BYTES:
        raise ValueError("Screenshot exceeds 64 MiB.")
    try:
        return _decode(raw, host=False)
    except pyvips.Error as exc:
        raise ValueError("Invalid screenshot.") from exc


def sanitize_screenshot(raw: bytes, max_frame_bytes: int) -> bytes:
    if len(raw) > MAX_HOST_BYTES:
        raise ValueError("Screenshot exceeds 10 MiB.")
    try:
        image = _decode(raw, host=True)
        for size in (2048, 1280):
            frame = image.thumbnail_image(size, height=size, size="down")
            encoded = frame.pngsave_buffer(keep="none")
            if len(encoded) <= max_frame_bytes:
                return encoded
    except pyvips.Error as exc:
        raise ValueError("Invalid screenshot.") from exc
    raise ValueError("Screenshot exceeds the preview limit.")


def write_preview(source: Path, destination: Path) -> None:
    thumb = read_rgb(source).thumbnail_image(1600, height=6000, size="down")
    destination.write_bytes(thumb.webpsave_buffer(Q=78, effort=6, keep="none"))
