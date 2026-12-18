"""Human approval workflow: approve, reject, revise with feedback, and export approved assets."""

import io
import json
import zipfile

from market_agents.agents import Context, Item, check_item, normalize_item
from market_agents.compliance import check_claims
from market_agents.config import Settings, get_settings
from market_agents.db import Db, now
from market_agents.llm import LLM
from market_agents.models import ITEM_MODELS, Asset, SocialPost
from market_agents.pipeline import deterministic_flags, finalize_content, item_text, new_id, render_social
from market_agents.prompts import COPY_RULES, SAFETY_RULES, data_block
from market_agents.vision import analyze_product
from market_agents.workspace import Workspace


class ReviewError(Exception):
    pass


class NeedsAcknowledgement(ReviewError):
    """The asset has open flags; a reviewer must explicitly acknowledge them to approve."""


def _get(db: Db, asset_id: str) -> Asset:
    asset = db.get_asset(asset_id)
    if asset is None:
        raise ReviewError("asset not found")
    return asset


def approve(db: Db, asset_id: str, reviewer: str, acknowledge_flags: bool = False) -> Asset:
    asset = _get(db, asset_id)
    if asset.status != "pending":
        raise ReviewError(f"only pending assets can be approved (this one is {asset.status})")
    if asset.flags and not acknowledge_flags:
        raise NeedsAcknowledgement("this asset has open flags; review them and approve with acknowledge_flags=true")
    db.set_review(asset_id, "approved", reviewer, "approved with acknowledged flags" if asset.flags else None)
    db.audit(reviewer, "approve", {"asset_id": asset_id, "flags_acknowledged": list(asset.flags)})
    return _get(db, asset_id)


def reject(db: Db, asset_id: str, reviewer: str, note: str = "") -> Asset:
    asset = _get(db, asset_id)
    if asset.status != "pending":
        raise ReviewError(f"only pending assets can be rejected (this one is {asset.status})")
    db.set_review(asset_id, "rejected", reviewer, note or None)
    db.audit(reviewer, "reject", {"asset_id": asset_id, "note": note})
    return _get(db, asset_id)


def revise(ws: Workspace, company_id: str, asset_id: str, feedback: str, reviewer: str, llm: LLM,
           settings: Settings | None = None) -> Asset:
    """Regenerate one asset following reviewer feedback. The old version is kept, marked superseded."""
    s = settings or get_settings()
    db = Db(ws.db_path(company_id))
    old = _get(db, asset_id)
    if old.status not in ("pending", "rejected"):
        raise ReviewError(f"cannot revise an asset that is {old.status}")
    model = ITEM_MODELS[old.kind]
    brand = ws.get_brand(company_id)
    product = ws.get_product(company_id, old.product_id)
    analyses = []
    if product.image_files:
        analyses = analyze_product(ws, company_id, product, llm, s.max_images_analyzed_per_run)
    ctx = Context(brand, product, analyses)

    current = {k: v for k, v in old.content.items() if k != "type"}
    system = (
        f"You are revising one piece of marketing copy for {brand.company_name}. {COPY_RULES} {SAFETY_RULES} "
        "Return the same structure as the current version, changed only as the reviewer's feedback requires."
    )
    rules: list[str] = []
    item = None
    for _ in range(s.max_attempts):
        user = (
            f"{data_block('brand', brand.model_dump(exclude={'logo_file', 'font_file'}))}\n"
            f"{data_block('product', product.model_dump())}\n"
            f"{data_block('image_analysis', [a.model_dump() for a in analyses])}\n"
            f"{data_block('previous_draft', current if item is None else json.loads(item.model_dump_json()))}\n"
            f"{data_block('feedback', [feedback, *rules])}\n"
            "Rewrite the copy so it satisfies the reviewer feedback and every rule in <feedback>."
        )
        item = normalize_item(old.kind, llm.generate(model, system, user))
        rules = check_item(old.kind, item, ctx)
        if not rules:
            break

    content = finalize_content(old.kind, {"type": old.kind, **json.loads(item.model_dump_json())}, brand)
    claims = check_claims(llm, product, {"item": item_text(Item(old.kind, old.channel, item))})
    flags = [f"RULE: {v}" for v in rules] + [f"CLAIM: {c}" for c in claims.get("item", [])]
    flags += deterministic_flags(old.kind, brand)

    new_asset_id = new_id()
    graphic = None
    if isinstance(item, SocialPost):
        try:
            graphic = render_social(ws, company_id, old.product_id, old.run_id, new_asset_id, brand, item)
        except Exception as exc:
            flags.append(f"GRAPHIC: could not render ({type(exc).__name__}: {str(exc)[:150]})")
    new = Asset(id=new_asset_id, run_id=old.run_id, product_id=old.product_id, kind=old.kind, channel=old.channel,
                content=content, graphic=graphic, flags=flags, version=old.version + 1, parent_id=old.id,
                created_at=now())
    db.add_asset(new)
    db.set_status(old.id, "superseded")
    db.audit(reviewer, "revise", {"asset_id": old.id, "new_asset_id": new.id, "feedback": feedback[:500]})
    return new


# --------------------------------------------------------------------------- export


def asset_as_text(a: Asset) -> str:
    c = {k: v for k, v in a.content.items() if k != "type"}
    lines = [f"{a.kind} / {a.channel} / version {a.version}", ""]
    for key, val in c.items():
        if isinstance(val, list):
            lines.append(f"{key}:")
            lines += [f"  - {x}" for x in val]
        else:
            lines.append(f"{key}: {val}")
    return "\n".join(lines) + "\n"


def export_approved(ws: Workspace, company_id: str, run_id: str | None = None) -> bytes:
    """Zip of approved assets only: graphics, readable copy, and a manifest."""
    db = Db(ws.db_path(company_id))
    approved = db.list_assets(run_id=run_id, status="approved")
    buf = io.BytesIO()
    manifest = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for a in approved:
            base = f"{a.kind}-{a.channel}-{a.id}"
            z.writestr(f"copy/{base}.txt", asset_as_text(a))
            if a.graphic:
                path = ws.outputs_dir(company_id) / a.graphic
                if path.resolve().is_relative_to(ws.outputs_dir(company_id).resolve()) and path.is_file():
                    z.write(path, f"graphics/{base}.png")
            manifest.append({"id": a.id, "kind": a.kind, "channel": a.channel, "version": a.version,
                             "approved_by": a.reviewed_by, "approved_at": a.reviewed_at,
                             "flags_acknowledged": a.flags})
        z.writestr("manifest.json", json.dumps({"company_id": company_id, "assets": manifest}, indent=2))
    db.audit("system", "export", {"count": len(approved), "run_id": run_id})
    return buf.getvalue()
