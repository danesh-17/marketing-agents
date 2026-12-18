"""Draw three synthetic 'product photos' of a fictional candle so the sample runs with no real assets."""

import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def candle_scene(path: Path, bg_top, bg_bottom, jar=(176, 105, 40), seed=0, size=(1600, 1200), lit=True):
    rnd = random.Random(seed)
    w, h = size
    img = Image.new("RGB", size)
    px = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        px.line([(0, y), (w, y)], fill=tuple(int(bg_top[i] * (1 - t) + bg_bottom[i] * t) for i in range(3)))
    # table
    px.rectangle((0, int(h * 0.72), w, h), fill=(92, 64, 44))
    # soft glow
    glow = Image.new("RGB", size, (0, 0, 0))
    if lit:
        ImageDraw.Draw(glow).ellipse((w * 0.25, h * 0.15, w * 0.75, h * 0.8), fill=(120, 80, 30))
        glow = glow.filter(ImageFilter.GaussianBlur(120))
        img = Image.blend(img, Image.composite(glow, img, glow.convert("L")), 0.55)
    d = ImageDraw.Draw(img)
    cx, base = w // 2 + rnd.randint(-60, 60), int(h * 0.74)
    jw, jh = 360, 330
    d.rounded_rectangle((cx - jw // 2, base - jh, cx + jw // 2, base), radius=36, fill=jar)
    d.rounded_rectangle((cx - jw // 2 + 18, base - jh + 18, cx - jw // 2 + 70, base - 18), radius=20,
                        fill=tuple(min(255, c + 45) for c in jar))
    d.rounded_rectangle((cx - jw // 2 + 14, base - jh - 40, cx + jw // 2 - 14, base - jh + 6), radius=14,
                        fill=(120, 82, 52))
    if lit:
        d.ellipse((cx - 26, base - jh - 150, cx + 26, base - jh - 40), fill=(255, 214, 120))
        d.ellipse((cx - 12, base - jh - 120, cx + 12, base - jh - 52), fill=(255, 245, 210))
    # sprigs
    for k in range(5):
        x0 = cx + 300 + k * 18
        d.line([(x0, base), (x0 - 70 + k * 12, base - 260 - k * 16)], fill=(68, 92, 70), width=6)
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "JPEG", quality=90)


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("examples/lumen-oak/images")
    candle_scene(out / "candle-evening.jpg", (24, 28, 32), (62, 48, 40), seed=1)
    candle_scene(out / "candle-morning.jpg", (214, 200, 178), (190, 168, 140), jar=(150, 96, 44), seed=2, lit=False)
    candle_scene(out / "candle-detail.jpg", (40, 52, 46), (88, 70, 52), jar=(196, 120, 44), seed=3)
    print("wrote 3 synthetic images to", out)
