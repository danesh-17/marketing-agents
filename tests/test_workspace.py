import io

import pytest
from PIL import Image

from market_agents.models import BrandKit, ProductInfo
from market_agents.workspace import AlreadyExists, NotFound, UploadRejected, Workspace, sanitize_image


def jpeg_bytes(size=(64, 48), exif=False, extra=b""):
    im = Image.new("RGB", size, (200, 120, 40))
    buf = io.BytesIO()
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "SecretCameraMaker"
        ex[0x8825] = {1: "N", 2: (37.0, 46.0, 30.0)}  # GPS block
        im.save(buf, "JPEG", exif=ex)
    else:
        im.save(buf, "JPEG")
    return buf.getvalue() + extra


def test_company_key_roundtrip(ws, brand):
    key = ws.create_company("acme-co", brand)
    assert key.startswith("mk_")
    assert ws.verify_key("acme-co", key)
    assert not ws.verify_key("acme-co", key + "x")
    assert not ws.verify_key("acme-co", "")
    assert not ws.verify_key("missing-co", key)
    # the key itself is never stored
    assert key not in (ws.company_dir("acme-co") / "company.json").read_text()


def test_duplicate_company_rejected(ws, brand):
    ws.create_company("acme-co", brand)
    with pytest.raises(AlreadyExists):
        ws.create_company("acme-co", brand)


@pytest.mark.parametrize("bad", ["../evil", "A", "", "a", "-x", "x/y", "x" * 41, "has space", "dot.dot"])
def test_bad_company_ids_rejected(ws, brand, bad):
    with pytest.raises(ValueError):
        ws.create_company(bad, brand)
    assert not ws.verify_key(bad, "mk_anything")


def test_rotate_key_invalidates_old(ws, company):
    cid, old = company
    new = ws.rotate_key(cid)
    assert new != old and ws.verify_key(cid, new) and not ws.verify_key(cid, old)


def test_brand_update_cannot_set_logo_or_font_paths(ws, company, brand):
    cid, _ = company
    ws.set_brand(cid, brand.model_copy(update={"logo_file": "../../etc/passwd", "font_file": "/etc/passwd"}))
    saved = ws.get_brand(cid)
    assert saved.logo_file is None and saved.font_file is None


def test_logo_upload_sets_logo(ws, company):
    cid, _ = company
    ws.save_logo(cid, jpeg_bytes())
    assert ws.logo_path(cid).name == "logo.png"


def test_exif_and_gps_are_stripped():
    clean, ext = sanitize_image(jpeg_bytes(exif=True), 5_000_000)
    assert ext == "jpg"
    assert b"SecretCameraMaker" not in clean
    with Image.open(io.BytesIO(clean)) as im:
        assert not im.getexif()


def test_appended_payload_is_dropped():
    clean, _ = sanitize_image(jpeg_bytes(extra=b"<?php system($_GET['x']); ?>"), 5_000_000)
    assert b"<?php" not in clean


def test_non_images_and_wrong_formats_rejected():
    gif = io.BytesIO()
    Image.new("P", (8, 8)).save(gif, "GIF")
    for data in (b"", b"not an image at all", gif.getvalue(), b"\x89PNG\r\n\x1a\ngarbage"):
        with pytest.raises(UploadRejected):
            sanitize_image(data, 5_000_000)


def test_oversize_rejected():
    with pytest.raises(UploadRejected):
        sanitize_image(jpeg_bytes(), 100)


def test_png_with_alpha_stays_png():
    buf = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(buf, "PNG")
    _, ext = sanitize_image(buf.getvalue(), 5_000_000)
    assert ext == "png"


def test_images_are_deduplicated_and_capped(tmp_path, brand, product_info):
    ws = Workspace(tmp_path / "w", max_images_per_product=2)
    ws.create_company("acme-co", brand)
    ws.create_product("acme-co", product_info)
    a = ws.add_image("acme-co", product_info.product_id, jpeg_bytes((10, 10)))
    assert ws.add_image("acme-co", product_info.product_id, jpeg_bytes((10, 10))) == a
    ws.add_image("acme-co", product_info.product_id, jpeg_bytes((11, 10)))
    with pytest.raises(UploadRejected):
        ws.add_image("acme-co", product_info.product_id, jpeg_bytes((12, 10)))


def test_image_path_is_allow_listed(ws, company, product):
    cid, _ = company
    ws.image_path(cid, product.product_id, product.image_files[0])
    for bad in ("../../company.json", "../product.json", "nope.jpg", "/etc/passwd"):
        with pytest.raises(NotFound):
            ws.image_path(cid, product.product_id, bad)


def test_companies_are_isolated(ws, brand, product_info):
    ws.create_company("alpha-co", brand)
    ws.create_company("beta-co", brand)
    ws.create_product("alpha-co", product_info)
    assert [p.product_id for p in ws.list_products("alpha-co")] == [product_info.product_id]
    assert ws.list_products("beta-co") == []
    with pytest.raises(NotFound):
        ws.get_product("beta-co", product_info.product_id)
    assert ws.db_path("alpha-co") != ws.db_path("beta-co")


def test_product_validation(ws, company):
    cid, _ = company
    with pytest.raises(ValueError):
        ProductInfo(product_id="../x", name="n", description="d")
    with pytest.raises(ValueError):
        BrandKit(company_name="x", voice="calm", colors={"primary": "red"})
