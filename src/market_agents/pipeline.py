"""Run a campaign: analyze photos, run the agents in parallel, check claims, render graphics, store assets."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor

from market_agents.agents import SPECS, AgentResult, Context, Item, run_agent, social_text
from market_agents.compliance import all_strings, check_claims
from market_agents.config import Settings, get_settings
from market_agents.db import Db, now
from market_agents.graphics import render_post
from market_agents.llm import LLM
from market_agents.models import Asset, SocialPost
from market_agents.vision import analyze_product
from market_agents.workspace import Workspace

ALL_CHANNELS = ("social", "seo", "email", "ads")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def email_footer(brand) -> str:
    parts = ["", "--", brand.company_name]
    if brand.postal_address:
        parts.append(brand.postal_address)
    if brand.required_disclaimer:
        parts.append(brand.required_disclaimer)
    parts.append("Unsubscribe: {{unsubscribe_link}}")
    return "\n".join(parts)


def finalize_content(kind: str, content: dict, brand) -> dict:
    """Deterministic additions the model must not be trusted to do: legal footer, disclaimers."""
    if kind == "email":
        content = {**content, "body_text": content["body_text"].rstrip() + "\n" + email_footer(brand)}
    if kind == "seo" and brand.required_disclaimer:
        long = content["long_description"].rstrip() + "\n\n" + brand.required_disclaimer
        content = {**content, "long_description": long}
    return content


def deterministic_flags(kind: str, brand) -> list[str]:
    flags = []
    if kind == "email" and not brand.postal_address:
        flags.append("COMPLIANCE: no postal address in the brand kit; commercial email usually needs one")
    return flags


def item_text(item: Item) -> str:
    c = item.content
    if isinstance(c, SocialPost):
        return social_text(c) + "\n" + c.headline + " " + c.cta
    return "\n".join(all_strings(json.loads(c.model_dump_json())))


def render_social(ws: Workspace, company_id: str, product_id: str, run_id: str, asset_id: str, brand,
                  post: SocialPost) -> str:
    photo = ws.image_path(company_id, product_id, post.image_file)
    out = ws.outputs_dir(company_id) / run_id / f"{asset_id}.png"
    render_post(brand=brand, platform=post.platform, photo=photo, headline=post.headline, cta=post.cta, out=out,
                logo=ws.logo_path(company_id), font_file=ws.font_path(company_id))
    return f"{run_id}/{asset_id}.png"


def start_run(ws: Workspace, company_id: str, product_id: str) -> str:
    ws.get_product(company_id, product_id)  # raises NotFound early
    run_id = new_id()
    Db(ws.db_path(company_id)).add_run(run_id, product_id)
    return run_id


def execute_run(ws: Workspace, company_id: str, product_id: str, run_id: str, llm: LLM,
                channels: tuple[str, ...] = ALL_CHANNELS, posts_per_platform: int | None = None,
                settings: Settings | None = None) -> list[Asset]:
    s = settings or get_settings()
    db = Db(ws.db_path(company_id))
    errors: list[str] = []
    assets: list[Asset] = []
    try:
        brand = ws.get_brand(company_id)
        product = ws.get_product(company_id, product_id)
        analyses = []
        if product.image_files:
            analyses = analyze_product(ws, company_id, product, llm, s.max_images_analyzed_per_run, s.max_workers)
        ctx = Context(brand, product, analyses, posts_per_platform or s.posts_per_platform)

        wanted = [c for c in channels if c in SPECS]
        if "social" in wanted and not product.image_files:
            wanted.remove("social")
            errors.append("social: skipped because the product has no images")

        def work(name: str) -> tuple[str, AgentResult, dict[str, list[str]]]:
            result = run_agent(llm, SPECS[name], ctx, s.max_attempts)
            texts = {f"item_{i}": item_text(it) for i, it in enumerate(result.items)}
            return name, result, check_claims(llm, product, texts)

        outcomes: list[tuple[str, AgentResult, dict[str, list[str]]]] = []
        with ThreadPoolExecutor(max_workers=s.max_workers) as pool:
            futures = {name: pool.submit(work, name) for name in wanted}
            for name, fut in futures.items():
                try:
                    outcomes.append(fut.result())
                except Exception as exc:  # one failing agent must not lose the others
                    errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:300]}")

        for _, result, claims in outcomes:
            for i, item in enumerate(result.items):
                asset_id = new_id()
                content = {"type": item.kind, **json.loads(item.content.model_dump_json())}
                content = finalize_content(item.kind, content, brand)
                flags = [f"RULE: {v}" for v in result.set_violations + result.item_violations[i]]
                flags += [f"CLAIM: {c}" for c in claims.get(f"item_{i}", [])]
                flags += deterministic_flags(item.kind, brand)
                graphic = None
                if isinstance(item.content, SocialPost):
                    try:
                        graphic = render_social(ws, company_id, product_id, run_id, asset_id, brand, item.content)
                    except Exception as exc:
                        flags.append(f"GRAPHIC: could not render ({type(exc).__name__}: {str(exc)[:150]})")
                asset = Asset(id=asset_id, run_id=run_id, product_id=product_id, kind=item.kind,
                              channel=item.channel, content=content, graphic=graphic, flags=flags, created_at=now())
                db.add_asset(asset)
                assets.append(asset)

        status = "failed" if not assets and errors else ("done_with_errors" if errors else "done")
        db.finish_run(run_id, status, {"assets": len(assets), "images_analyzed": len(analyses),
                                       "attempts": {n: r.attempts for n, r, _ in outcomes}}, errors)
        db.audit("system", "run_finished", {"run_id": run_id, "status": status, "assets": len(assets)})
    except Exception as exc:
        db.finish_run(run_id, "failed", {}, [*errors, f"{type(exc).__name__}: {str(exc)[:300]}"])
        db.audit("system", "run_failed", {"run_id": run_id})
    return assets


def run_campaign(ws: Workspace, company_id: str, product_id: str, llm: LLM, **kw) -> tuple[str, list[Asset]]:
    run_id = start_run(ws, company_id, product_id)
    return run_id, execute_run(ws, company_id, product_id, run_id, llm, **kw)

