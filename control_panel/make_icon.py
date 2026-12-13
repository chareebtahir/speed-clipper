"""Draw the SplitPeak Autopilot app icon (control_panel/app.ico)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "app.ico"


def draw(size: int = 256) -> Image.Image:
    big = size * 4
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = big / 64
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius=int(14 * s), fill=(30, 58, 138, 255))
    d.polygon([(8 * s, 50 * s), (26 * s, 18 * s), (32 * s, 28 * s), (32 * s, 50 * s)], fill=(56, 189, 248, 255))
    d.polygon([(32 * s, 28 * s), (40 * s, 12 * s), (58 * s, 50 * s), (32 * s, 50 * s)], fill=(248, 250, 252, 255))
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    draw().save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(OUT)
