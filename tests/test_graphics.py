from PIL import Image, ImageDraw

from market_agents.graphics import (
    TEMPLATES,
    best_text_color,
    contrast_ratio,
    fit_text,
    hex_to_rgb,
    render_post,
)
from tests.conftest import SAMPLE

PHOTO = next((SAMPLE / "images").glob("*.jpg"))


def test_contrast_math():
    assert round(contrast_ratio((0, 0, 0), (255, 255, 255)), 1) == 21.0
    assert contrast_ratio((10, 10, 10), (10, 10, 10)) == 1.0


def test_best_text_color_falls_back_when_brand_color_unreadable():
    dark = hex_to_rgb("#222222")
    assert best_text_color(dark, hex_to_rgb("#333333")) == (255, 255, 255)
    assert best_text_color(hex_to_rgb("#F5F5F5"), hex_to_rgb("#FFFFFF")) == (0, 0, 0)
    assert best_text_color(dark, hex_to_rgb("#FFFFFF")) == (255, 255, 255)  # readable brand color is kept


def test_each_platform_renders_exact_size(tmp_path, brand):
    for platform, size in TEMPLATES.items():
        out = render_post(brand=brand, platform=platform, photo=PHOTO, headline="Slow evenings, well lit",
                          cta="Shop the candle", out=tmp_path / f"{platform}.png")
        with Image.open(out) as im:
            assert im.size == size and im.format == "PNG"


def test_long_headline_is_fitted_or_truncated(brand):
    d = ImageDraw.Draw(Image.new("RGB", (100, 100)))
    layout = fit_text(d, "word " * 2000, None, max_w=600, max_h=200, start=90)
    assert layout.height <= 200
    assert layout.lines[-1].endswith("…")
    short = fit_text(d, "Short", None, max_w=600, max_h=200, start=90)
    assert short.lines == ["Short"]


def test_unbreakable_word_does_not_overflow():
    d = ImageDraw.Draw(Image.new("RGB", (100, 100)))
    layout = fit_text(d, "W" * 200, None, max_w=300, max_h=100, start=60)
    assert all(d.textlength(line, font=layout.font) <= 300 for line in layout.lines)


def test_logo_and_empty_cta(tmp_path, brand):
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (200, 80), (255, 0, 0, 255)).save(logo)
    out = render_post(brand=brand, platform="instagram", photo=PHOTO, headline="Hello", cta="", out=tmp_path / "a.png",
                      logo=logo)
    assert out.is_file()


def test_gradient_uses_brand_primary_at_bottom(tmp_path, brand):
    out = render_post(brand=brand, platform="instagram", photo=PHOTO, headline="", cta="", out=tmp_path / "b.png")
    with Image.open(out) as im:
        px = im.convert("RGB").getpixel((im.width - 5, im.height - 5))
    primary = hex_to_rgb(brand.colors.primary)
    assert all(abs(a - b) < 40 for a, b in zip(px, primary, strict=True))
