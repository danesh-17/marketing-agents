import io
import json
import zipfile

import pytest

from market_agents import review
from market_agents.db import Db
from market_agents.pipeline import run_campaign


@pytest.fixture
def setup(ws, company, product, llm):
    cid, _ = company
    _, assets = run_campaign(ws, cid, product.product_id, llm)
    return ws, cid, Db(ws.db_path(cid)), assets, llm


def test_approve_clean_asset(setup):
    _, _, db, assets, _ = setup
    a = next(x for x in assets if not x.flags)
    out = review.approve(db, a.id, "dana")
    assert out.status == "approved" and out.reviewed_by == "dana"


def test_flagged_asset_needs_acknowledgement(setup):
    ws, cid, db, assets, llm = setup
    llm.claim_issue = ("item_0", "Burns for 200 hours", "x")
    _, more = run_campaign(ws, cid, assets[0].product_id, llm, channels=("seo",))
    flagged = more[0]
    assert flagged.flags
    with pytest.raises(review.NeedsAcknowledgement):
        review.approve(db, flagged.id, "dana")
    assert db.get_asset(flagged.id).status == "pending"
    assert review.approve(db, flagged.id, "dana", acknowledge_flags=True).status == "approved"
    assert any(e["action"] == "approve" and e["detail"]["flags_acknowledged"] for e in db.list_audit())


def test_cannot_approve_twice_or_approve_rejected(setup):
    _, _, db, assets, _ = setup
    a, b = [x for x in assets if not x.flags][:2]
    review.approve(db, a.id, "dana")
    with pytest.raises(review.ReviewError):
        review.approve(db, a.id, "dana")
    review.reject(db, b.id, "dana", "off brand")
    with pytest.raises(review.ReviewError):
        review.approve(db, b.id, "dana")
    assert db.get_asset(b.id).review_note == "off brand"


def test_revise_creates_new_version_and_supersedes_old(setup):
    ws, cid, db, assets, llm = setup
    post = next(x for x in assets if x.kind == "social_post")
    new = review.revise(ws, cid, post.id, "make it warmer", "dana", llm)
    assert new.version == 2 and new.parent_id == post.id and new.status == "pending"
    assert db.get_asset(post.id).status == "superseded"
    assert new.graphic and (ws.outputs_dir(cid) / new.graphic).is_file()
    prompt = [c for c in llm.calls if c[0] == "SocialPost"][-1][2]
    assert "make it warmer" in prompt
    with pytest.raises(review.ReviewError):
        review.approve(db, post.id, "dana")


def test_export_contains_only_approved(setup):
    ws, cid, db, assets, _ = setup
    social = next(x for x in assets if x.kind == "social_post" and not x.flags)
    other = next(x for x in assets if x.kind == "seo" and not x.flags)
    review.approve(db, social.id, "dana")
    review.reject(db, other.id, "dana")
    z = zipfile.ZipFile(io.BytesIO(review.export_approved(ws, cid)))
    names = z.namelist()
    assert any(n.startswith("graphics/") and social.id in n for n in names)
    assert not any(other.id in n for n in names)
    manifest = json.loads(z.read("manifest.json"))
    assert [m["id"] for m in manifest["assets"]] == [social.id] and manifest["assets"][0]["approved_by"] == "dana"


def test_empty_export_is_valid(setup):
    ws, cid, *_ = setup
    z = zipfile.ZipFile(io.BytesIO(review.export_approved(ws, cid)))
    assert json.loads(z.read("manifest.json"))["assets"] == []
