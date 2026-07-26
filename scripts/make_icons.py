#!/usr/bin/env python3
"""Génère les icônes PNG de la PWA sans dépendance externe.

Rendu en 4x puis réduction (anticrénelage), écriture PNG via zlib.
Usage : python3 scripts/make_icons.py
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[1] / "frontend" / "icons"
SIZES = (512, 192, 180, 32)
SS = 4  # facteur de suréchantillonnage

BG_TOP = (109, 94, 248)
BG_BOTTOM = (59, 130, 246)
BUBBLE = (255, 255, 255)
BARS = (
    ((0.28, 0.34), (0.72, 0.40), (0, 85, 164)),   # bleu
    ((0.28, 0.45), (0.66, 0.51), (148, 163, 184)),  # gris
    ((0.28, 0.56), (0.58, 0.62), (239, 65, 54)),  # rouge
)


def rounded_rect(x, y, x0, y0, x1, y1, radius) -> bool:
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    for cx, cy in ((x0 + radius, y0 + radius), (x1 - radius, y0 + radius),
                   (x0 + radius, y1 - radius), (x1 - radius, y1 - radius)):
        inside_x = (x < x0 + radius) if cx == x0 + radius else (x > x1 - radius)
        inside_y = (y < y0 + radius) if cy == y0 + radius else (y > y1 - radius)
        if inside_x and inside_y:
            return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2
    return True


def in_triangle(px, py, a, b, c) -> bool:
    def sign(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])

    d1, d2, d3 = sign((px, py), a, b), sign((px, py), b, c), sign((px, py), c, a)
    has_neg = min(d1, d2, d3) < 0
    has_pos = max(d1, d2, d3) > 0
    return not (has_neg and has_pos)


def render(size: int) -> list[list[tuple[int, int, int]]]:
    n = size * SS
    bubble = (0.17 * n, 0.22 * n, 0.83 * n, 0.68 * n)
    tail = ((0.30 * n, 0.66 * n), (0.30 * n, 0.86 * n), (0.50 * n, 0.66 * n))
    pixels = []
    for y in range(n):
        row = []
        for x in range(n):
            t = (x / n * 0.4 + y / n * 0.6)
            color = tuple(
                int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3)
            )
            if not rounded_rect(x, y, 0, 0, n - 1, n - 1, 0.22 * n):
                color = (11, 16, 32)
            elif rounded_rect(x, y, *bubble, 0.09 * n) or in_triangle(x, y, *tail):
                color = BUBBLE
                for (bx0, by0), (bx1, by1), bar_color in BARS:
                    if rounded_rect(x, y, bx0 * n, by0 * n, bx1 * n, by1 * n, 0.03 * n):
                        color = bar_color
                        break
            row.append(color)
        pixels.append(row)
    return downsample(pixels, size)


def downsample(pixels, size: int):
    out = []
    for y in range(size):
        row = []
        for x in range(size):
            r = g = b = 0
            for dy in range(SS):
                for dx in range(SS):
                    pr, pg, pb = pixels[y * SS + dy][x * SS + dx]
                    r += pr
                    g += pg
                    b += pb
            count = SS * SS
            row.append((r // count, g // count, b // count))
        out.append(row)
    return out


def write_png(path: Path, pixels) -> None:
    height = len(pixels)
    width = len(pixels[0])
    raw = bytearray()
    for row in pixels:
        raw.append(0)  # filtre "none"
        for r, g, b in row:
            raw += bytes((r, g, b))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        write_png(OUT_DIR / f"icon-{size}.png", render(size))
        print(f"icon-{size}.png")


if __name__ == "__main__":
    main()
