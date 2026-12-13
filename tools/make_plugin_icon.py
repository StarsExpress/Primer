"""Draw the Claude Code plugin icon: a white P on a deep green rounded square.

    python -m tools.make_plugin_icon                 # writes .claude-plugin/icon.png at 1024 px
    python -m tools.make_plugin_icon --size 512

The plugin directory accepts a square PNG from 512 to 2048 pixels, under 2 MB, and rejects SVG and
WebP. The shapes are signed distances and every pixel is 3 by 3 supersampled, then the PNG is assembled
from zlib and its chunks, so this needs nothing outside the standard library. The geometry is written
as fractions of the side, so another size is the same picture.
"""

from __future__ import annotations

import argparse
import math
import struct
import zlib
from pathlib import Path

DEFAULT_SIZE = 1024
SUPERSAMPLING = 3
BACKGROUND = (16, 74, 54)
FOREGROUND = (255, 255, 255)

# The rounded square, then the P: the stem, and the ring that forms the bowl. Every value is a fraction
# of the side, so the drawing scales with --size.
LEFT, TOP, RIGHT, BOTTOM, RADIUS = 0.0625, 0.0625, 0.9375, 0.9375, 0.205
STEM_LEFT, STEM_RIGHT = 0.3584, 0.4775
STEM_TOP, STEM_BOTTOM = 0.2529, 0.7471
BOWL_CENTER_X, BOWL_CENTER_Y = 0.4775, 0.417
BOWL_OUTER, BOWL_INNER = 0.164, 0.0742

OUTPUT_PATH = Path(__file__).resolve().parent.parent / ".claude-plugin" / "icon.png"


def inside_rounded_rect(point_x: float, point_y: float, size: int) -> bool:
    """Whether a point is inside the rounded square."""
    radius = RADIUS * size
    left, right = LEFT * size, RIGHT * size
    top, bottom = TOP * size, BOTTOM * size
    center_x, center_y = (left + right) / 2, (top + bottom) / 2

    half_x = (right - left) / 2 - radius
    half_y = (bottom - top) / 2 - radius
    dx = abs(point_x - center_x) - half_x
    dy = abs(point_y - center_y) - half_y

    outside = math.hypot(max(dx, 0.0), max(dy, 0.0))
    inside = min(max(dx, dy), 0.0)

    return outside + inside - radius <= 0.0


def inside_p(point_x: float, point_y: float, size: int) -> bool:
    """Whether a point is inside the monogram: the stem, or the half of the ring on its right."""
    stem = (
        STEM_LEFT * size <= point_x <= STEM_RIGHT * size
        and STEM_TOP * size <= point_y <= STEM_BOTTOM * size
    )

    if stem:
        return True

    if point_x < BOWL_CENTER_X * size:
        return False

    distance = math.hypot(
        point_x - BOWL_CENTER_X * size, point_y - BOWL_CENTER_Y * size
    )

    return BOWL_INNER * size <= distance <= BOWL_OUTER * size


def coverage(column: int, row: int, size: int) -> tuple[int, int]:
    """How many samples inside this pixel are in the square, and how many of those are in the P."""
    in_square = 0
    in_letter = 0

    for sample_row in range(SUPERSAMPLING):
        for sample_column in range(SUPERSAMPLING):
            point_x = column + (sample_column + 0.5) / SUPERSAMPLING
            point_y = row + (sample_row + 0.5) / SUPERSAMPLING

            if not inside_rounded_rect(point_x, point_y, size):
                continue

            in_square += 1

            if inside_p(point_x, point_y, size):
                in_letter += 1

    return in_square, in_letter


def pixel(column: int, row: int, size: int) -> bytes:
    """One RGBA pixel: transparent outside the square, green inside it, white where the P covers it."""
    sample_count = SUPERSAMPLING * SUPERSAMPLING
    in_square, in_letter = coverage(column, row, size)

    if in_square == 0:
        return bytes((0, 0, 0, 0))

    alpha = round(255 * in_square / sample_count)
    letter = in_letter / in_square

    red = round(BACKGROUND[0] * (1 - letter) + FOREGROUND[0] * letter)
    green = round(BACKGROUND[1] * (1 - letter) + FOREGROUND[1] * letter)
    blue = round(BACKGROUND[2] * (1 - letter) + FOREGROUND[2] * letter)

    return bytes((red, green, blue, alpha))


def chunk(tag: bytes, data: bytes) -> bytes:
    """One PNG chunk: length, tag, data, and the CRC of tag and data."""
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def render(size: int) -> bytes:
    """The PNG bytes of the icon at this side length."""
    rows = b"".join(
        b"\x00" + b"".join(pixel(column, row, size) for column in range(size))
        for row in range(size)
    )
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


def main(argv: list[str] | None = None) -> int:
    """Draw the icon and write it to disk."""
    parser = argparse.ArgumentParser(description="Draw the Claude Code plugin icon.")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE, help="side in pixels")
    parser.add_argument("--out", type=Path, default=OUTPUT_PATH, help="where to write it")
    options = parser.parse_args(argv)

    if not 512 <= options.size <= 2048:
        parser.error("--size must be between 512 and 2048, as the plugin directory requires")

    data = render(options.size)
    options.out.parent.mkdir(parents=True, exist_ok=True)
    options.out.write_bytes(data)
    print(f"wrote {options.out} ({options.size}x{options.size}, {len(data)} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
