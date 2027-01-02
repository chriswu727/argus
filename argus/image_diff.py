from __future__ import annotations

from pathlib import Path

from pyvips import Image


def compare(before: Image, after: Image, threshold: int) -> tuple[Image, Image, Image]:
    width = min(before.width, after.width)
    height = min(before.height, after.height)

    def fit(image: Image) -> Image:
        if image.width == width and image.height == height:
            return image
        return image.resize(width / image.width, vscale=height / image.height)

    after = fit(after)
    delta = (fit(before) - after).abs()
    # Match the previous rounded BT.601 luminance threshold, including half steps.
    luminance = delta[0] * 19595 + delta[1] * 38470 + delta[2] * 7471
    mask = luminance >= (threshold * 65536 + 32768)
    return after, delta, mask


def write_diff(
    before: Image, after: Image, threshold: int, destination: Path
) -> tuple[tuple[int, int, int, int] | None, float]:
    image, delta, mask = compare(before, after, threshold)
    # Even a sub-threshold or isolated pixel belongs in the change bounds.
    x, y, width, height = delta.find_trim(threshold=0, background=[0, 0, 0], line_art=True)
    if not width or not height:
        destination.write_bytes(image.pngsave_buffer(keep="none"))
        return None, 0.0
    red = [255, 0, 0]
    marked = mask.ifthenelse((image + red) * 0.5, image).cast("uchar")
    for i in range(min(3, (width + 1) // 2, (height + 1) // 2)):
        marked = marked.draw_rect(red, x + i, y + i, width - 2 * i, height - 2 * i)
    destination.write_bytes(marked.pngsave_buffer(keep="none"))
    return (x, y, x + width, y + height), mask.avg() * 100 / 255
