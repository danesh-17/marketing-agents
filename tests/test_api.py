import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from market_agents import api
from market_agents.config import get_settings
from market_agents.workspace import Workspace
from tests.conftest import SAMPLE, FakeLLM

ADMIN = {"X-Admin-Key": "admin-secret-for-tests"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "admin-secret-for-tests")
    get_settings.cache_clear()
    ws = Workspace(tmp_path / "ws")
    fake = FakeLLM()
    api.app.dependency_overrides[api.get_ws] = lambda: ws
    api.app.dependency_overrides[api.get_llm] = lambda: fake
    c = TestClient(api.app)
    c.fake = fake
    yield c
    api.app.dependency_overrides.clear()
    get_settings.cache_clear()


def brand_json():
    return {"company_name": "Lumen & Oak", "voice": "warm and calm", "banned_words": ["cheap"],
            "postal_address": "1 Example St", "colors": {"primary": "#2B3A33"}}


def make_company(client, cid="lumen-oak"):
    r = client.post("/admin/companies", json={"company_id": cid, "brand": brand_json()}, headers=ADMIN)
    assert r.status_code == 201, r.text
    return {"X-API-Key": r.json()["api_key"]}


def add_product(client, h, cid="lumen-oak", pid="candle-one"):
    body = {"product_id": pid, "name": "Candle", "description": "A hand-poured soy candle.", "features": ["Soy wax"]}
    assert client.post(f"/c/{cid}/products", json=body, headers=h).status_code == 201
    for img in sorted((SAMPLE / "images").glob("*.jpg")):
        r = client.post(f"/c/{cid}/products/{pid}/images", files={"file": (img.name, img.read_bytes(), "image/jpeg")},
                        headers=h)
        assert r.status_code == 201, r.text


def test_admin_endpoints_need_admin_key(client):
    body = {"company_id": "lumen-oak", "brand": brand_json()}
    assert client.post("/admin/companies", json=body).status_code == 403
    assert client.post("/admin/companies", json=body, headers={"X-Admin-Key": "wrong"}).status_code == 403
    assert client.post("/admin/companies", json=body, headers=ADMIN).status_code == 201
    assert client.post("/admin/companies", json=body, headers=ADMIN).status_code == 409


def test_admin_disabled_without_configured_key(client, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "")
    get_settings.cache_clear()
    r = client.post("/admin/companies", json={"company_id": "x-co", "brand": brand_json()}, headers=ADMIN)
    assert r.status_code == 403


def test_company_routes_require_that_companys_key(client):
    a = make_company(client, "alpha-co")
    b = make_company(client, "beta-co")
    assert client.get("/c/alpha-co/products").status_code == 401
    assert client.get("/c/alpha-co/products", headers=a).status_code == 200
    assert client.get("/c/alpha-co/products", headers=b).status_code == 403  # B's key on A's data
    assert client.get("/c/ghost-co/products", headers=a).status_code == 403  # same answer as wrong key
    assert client.get("/c/..%2Fx/products", headers=a).status_code in (403, 404)


def test_cross_tenant_assets_are_invisible(client):
    a = make_company(client, "alpha-co")
    b = make_company(client, "beta-co")
    add_product(client, a, "alpha-co")
    client.post("/c/alpha-co/products/candle-one/campaigns", json={"channels": ["seo"]}, headers=a)
    asset_id = client.get("/c/alpha-co/assets", headers=a).json()[0]["id"]
    assert client.get(f"/c/alpha-co/assets/{asset_id}", headers=b).status_code == 403
    assert client.get("/c/beta-co/assets", headers=b).json() == []
    assert client.get(f"/c/beta-co/assets/{asset_id}", headers=b).status_code == 404  # B's own DB has no such id


def test_upload_validation(client):
    h = make_company(client)
    client.post("/c/lumen-oak/products", json={"product_id": "candle-one", "name": "C", "description": "d"}, headers=h)
    bad = client.post("/c/lumen-oak/products/candle-one/images", files={"file": ("x.jpg", b"not an image", "image/jpeg")},
                      headers=h)
    assert bad.status_code == 400


def test_image_route_blocks_traversal(client):
    h = make_company(client)
    add_product(client, h)
    assert client.get("/c/lumen-oak/products/candle-one/images/..%2F..%2Fcompany.json", headers=h).status_code == 404
    assert client.get("/c/lumen-oak/products/candle-one/images/nope.jpg", headers=h).status_code == 404


def test_full_flow_generate_review_export(client):
    h = make_company(client)
    add_product(client, h)
    r = client.post("/c/lumen-oak/products/candle-one/campaigns", json={"channels": ["social", "seo"]}, headers=h)
    assert r.status_code == 202
    run = client.get(f"/c/lumen-oak/runs/{r.json()['run_id']}", headers=h).json()
    assert run["status"] == "done"

    assets = client.get("/c/lumen-oak/assets?status=pending", headers=h).json()
    assert len(assets) == 7
    post = next(a for a in assets if a["kind"] == "social_post")
    g = client.get(f"/c/lumen-oak/assets/{post['id']}/graphic", headers=h)
    assert g.status_code == 200 and g.headers["content-type"] == "image/png" and g.content[:4] == b"\x89PNG"

    ok = client.post(f"/c/lumen-oak/assets/{post['id']}/approve", json={"reviewer": "dana"}, headers=h)
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    again = client.post(f"/c/lumen-oak/assets/{post['id']}/approve", json={"reviewer": "dana"}, headers=h)
    assert again.status_code == 409

    z = zipfile.ZipFile(io.BytesIO(client.get("/c/lumen-oak/export", headers=h).content))
    assert any(n.startswith("graphics/") for n in z.namelist())
    actions = [e["action"] for e in client.get("/c/lumen-oak/audit", headers=h).json()]
    assert "approve" in actions and "run_finished" in actions


def test_flagged_asset_returns_needs_acknowledgement(client):
    h = make_company(client)
    add_product(client, h)
    client.fake.claim_issue = ("item_0", "Burns 200 hours", "not in product data")
    client.post("/c/lumen-oak/products/candle-one/campaigns", json={"channels": ["seo"]}, headers=h)
    a = client.get("/c/lumen-oak/assets", headers=h).json()[0]
    r = client.post(f"/c/lumen-oak/assets/{a['id']}/approve", json={"reviewer": "dana"}, headers=h)
    assert r.status_code == 409 and r.json()["code"] == "needs_acknowledgement"
    ok = client.post(f"/c/lumen-oak/assets/{a['id']}/approve", json={"reviewer": "dana", "acknowledge_flags": True},
                     headers=h)
    assert ok.status_code == 200


def test_revise_endpoint(client):
    h = make_company(client)
    add_product(client, h)
    client.post("/c/lumen-oak/products/candle-one/campaigns", json={"channels": ["social"]}, headers=h)
    post = client.get("/c/lumen-oak/assets", headers=h).json()[0]
    r = client.post(f"/c/lumen-oak/assets/{post['id']}/revise", json={"reviewer": "dana", "feedback": "shorter"},
                    headers=h)
    assert r.status_code == 200 and r.json()["version"] == 2


def test_bad_channel_and_inputs_rejected(client):
    h = make_company(client)
    add_product(client, h)
    assert client.post("/c/lumen-oak/products/candle-one/campaigns", json={"channels": ["tiktok"]}, headers=h).status_code == 422
    assert client.post("/c/lumen-oak/products/candle-one/campaigns", json={"channels": []}, headers=h).status_code == 422
    assert client.post("/c/lumen-oak/products/no-such/campaigns", json={"channels": ["seo"]}, headers=h).status_code == 404
    bad = {"product_id": "Bad Id!", "name": "n", "description": "d"}
    assert client.post("/c/lumen-oak/products", json=bad, headers=h).status_code == 422


def test_ui_is_served(client):
    r = client.get("/")  # redirects to the built app, or explains how to build it
    assert r.status_code == 200 and "Marketing Agents" in r.text or 'id="root"' in r.text
    assert client.get("/health").json() == {"status": "ok"}


def test_logo_endpoint(client):
    h = make_company(client)
    assert client.get("/c/lumen-oak/logo", headers=h).status_code == 404
    png = io.BytesIO()
    from PIL import Image
    Image.new("RGBA", (40, 20), (255, 0, 0, 255)).save(png, "PNG")
    up = client.put("/c/lumen-oak/logo", files={"file": ("logo.png", png.getvalue(), "image/png")}, headers=h)
    assert up.status_code == 200 and up.json()["logo_file"] == "logo.png"
    got = client.get("/c/lumen-oak/logo", headers=h)
    assert got.status_code == 200 and got.content[:4] == b"\x89PNG"
    assert client.get("/c/lumen-oak/logo").status_code == 401
