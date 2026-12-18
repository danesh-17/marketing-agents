"""Branded post graphics composed from the company's real photo. No image-generation service involved.

Layout: photo fills the canvas, a brand-color gradient rises from the bottom, the headline sits on the
gradient in whichever of the brand text color, white or black reads best, and the CTA is a pill in the
brand accent color. The logo (or company name) sits top-left on a translucent plate.
"""

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from market_agents.models import BrandKit

TEMPLATES = {"instagram": (1080, 1080), "linkedin": (1200, 627), "x": (1600, 900)}

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    v = value.lstrip("#")
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


def _lin(c: int) -> float:
    c = c / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = (_lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def best_text_color(background: tuple[int, int, int], preferred: tuple[int, int, int]) -> tuple[int, int, int]:
    """The brand text color if it is readable (4.5:1), otherwise whichever of white/black contrasts more."""
    if contrast_ratio(preferred, background) >= 4.5:
        return preferred
    return max([(255, 255, 255), (0, 0, 0)], key=lambda c: contrast_ratio(c, background))


def load_font(size: int, font_file: Path | None = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in ([str(font_file)] if font_file else []) + FONT_CANDIDATES:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            line = trial
            continue
        if line:
            lines.append(line)
        line = word
    if line:
        lines.append(line)
    return lines


@dataclass
class TextLayout:
    lines: list[str]
    font: object
    line_h: int

    @property
    def height(self) -> int:
        return self.line_h * len(self.lines)


def fit_text(draw: ImageDraw.ImageDraw, text: str, font_file: Path | None, max_w: int, max_h: int,
             start: int, minimum: int = 22) -> TextLayout:
    """Largest font size at which the wrapped text fits the box; truncates with an ellipsis as a last resort."""
    size = start
    while True:
        font = load_font(size, font_file)
        lines = wrap(draw, text, font, max_w)
        line_h = int(size * 1.18)
        fits = len(lines) * line_h <= max_h and all(draw.textlength(ln, font=font) <= max_w for ln in lines)
        if fits or size <= minimum:
            break
        size -= 2
    max_lines = max(1, max_h // line_h)
    if len(lines) > max_lines or any(draw.textlength(ln, font=font) > max_w for ln in lines):
        lines = lines[:max_lines]
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_w:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    return TextLayout(lines, font, line_h)


def _plate(base: Image.Image, box: tuple[int, int, int, int], alpha: int = 150) -> None:
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=14, fill=(0, 0, 0, alpha))
    base.alpha_composite(layer)


def render_post(*, brand: BrandKit, platform: str, photo: Path, headline: str, cta: str, out: Path,
                logo: Path | None = None, font_file: Path | None = None) -> Path:
    w, h = TEMPLATES[platform]
    with Image.open(photo) as im:
        base = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (w, h), Image.LANCZOS, centering=(0.5, 0.45))
    base = base.convert("RGBA")

    primary = hex_to_rgb(brand.colors.primary)
    accent = hex_to_rgb(brand.colors.accent)
    margin = int(w * 0.06)

    # brand gradient rising from the bottom
    gh = int(h * 0.52)
    mask = Image.linear_gradient("L").resize((w, gh)).point(lambda v: int(v * 0.9))
    base.paste(Image.new("RGBA", (w, gh), (*primary, 255)), (0, h - gh), mask)

    draw = ImageDraw.Draw(base)
    text_color = best_text_color(primary, hex_to_rgb(brand.colors.text))

    # CTA pill
    pill_bottom = h - margin
    if cta.strip():
        cta_font = load_font(max(20, int(h * 0.034)), font_file)
        cw = int(draw.textlength(cta, font=cta_font))
        ph = int(cta_font.size * 2.1) if hasattr(cta_font, "size") else int(h * 0.07)
        pw = cw + int(ph * 0.9)
        top = pill_bottom - ph
        draw.rounded_rectangle((margin, top, margin + pw, pill_bottom), radius=ph // 2, fill=accent)
        draw.text((margin + pw / 2, top + ph / 2), cta, font=cta_font, fill=best_text_color(accent, (255, 255, 255)),
                  anchor="mm")
        headline_bottom = top - int(h * 0.035)
    else:
        headline_bottom = pill_bottom

    # headline
    box_w = w - 2 * margin
    box_h = int(h * 0.32)
    layout = fit_text(draw, headline, font_file, box_w, box_h, start=int(h * 0.085))
    y = headline_bottom - layout.height
    for line in layout.lines:
        draw.text((margin, y), line, font=layout.font, fill=text_color)
        y += layout.line_h

    # logo or company name, top-left on a translucent plate
    pad = int(margin * 0.35)
    if logo and logo.is_file():
        with Image.open(logo) as lg:
            lg = lg.convert("RGBA")
            target_h = int(h * 0.09)
            lg = lg.resize((max(1, int(lg.width * target_h / lg.height)), target_h), Image.LANCZOS)
        _plate(base, (margin - pad, margin - pad, margin + lg.width + pad, margin + lg.height + pad), 170)
        base.alpha_composite(lg, (margin, margin))
    else:
        name_font = load_font(max(18, int(h * 0.03)), font_file)
        tw = int(draw.textlength(brand.company_name, font=name_font))
        th = int(getattr(name_font, "size", 24) * 1.2)
        _plate(base, (margin - pad, margin - pad, margin + tw + pad, margin + th + pad))
        ImageDraw.Draw(base).text((margin, margin), brand.company_name, font=name_font, fill=(255, 255, 255))

    out.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out, "PNG", optimize=True)
    return out
