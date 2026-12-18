"""Command line: set up a company, add a product with photos, generate, review, export."""

import argparse
import sys
from pathlib import Path

from market_agents import review
from market_agents.config import get_settings
from market_agents.db import Db
from market_agents.llm import AnthropicLLM
from market_agents.models import BrandKit, ProductInfo
from market_agents.pipeline import ALL_CHANNELS, run_campaign
from market_agents.workspace import Workspace, WorkspaceError


def _ws() -> Workspace:
    s = get_settings()
    return Workspace(s.data_dir, s.max_upload_mb, s.max_images_per_product)


def cmd_init(a) -> None:
    brand = BrandKit.model_validate_json(Path(a.brand).read_text())
    key = _ws().create_company(a.company, brand)
    print(f"Created company '{a.company}'.")
    print(f"API key (shown once, store it safely): {key}")


def cmd_add_product(a) -> None:
    ws = _ws()
    product = ProductInfo.model_validate_json(Path(a.product_file).read_text())
    ws.create_product(a.company, product)
    for img in a.images:
        name = ws.add_image(a.company, product.product_id, Path(img).read_bytes())
        print(f"  added image {img} as {name}")
    print(f"Product '{product.product_id}' ready.")


def cmd_generate(a) -> None:
    ws = _ws()
    run_id, assets = run_campaign(ws, a.company, a.product, AnthropicLLM(), channels=tuple(a.channels),
                                  posts_per_platform=a.posts)
    run = Db(ws.db_path(a.company)).get_run(run_id)
    print(f"Run {run_id}: {run.status}, {len(assets)} assets")
    for err in run.errors:
        print(f"  ERROR: {err}")
    for x in assets:
        flag = f"  [{len(x.flags)} flag(s)]" if x.flags else ""
        print(f"  {x.id}  {x.kind:12} {x.channel:10}{flag}")
    print("Next: marketing-agent review --company", a.company)


def cmd_review(a) -> None:
    ws = _ws()
    for x in Db(ws.db_path(a.company)).list_assets(run_id=a.run, status=a.status):
        print(f"\n=== {x.id}  {x.kind}/{x.channel}  v{x.version}  [{x.status}] ===")
        print(review.asset_as_text(x))
        if x.graphic:
            print(f"graphic: {ws.outputs_dir(a.company) / x.graphic}")
        for f in x.flags:
            print(f"  FLAG: {f}")


def cmd_approve(a) -> None:
    asset = review.approve(Db(_ws().db_path(a.company)), a.asset, a.reviewer, a.acknowledge_flags)
    print(f"{asset.id}: {asset.status}")


def cmd_reject(a) -> None:
    asset = review.reject(Db(_ws().db_path(a.company)), a.asset, a.reviewer, a.note)
    print(f"{asset.id}: {asset.status}")


def cmd_revise(a) -> None:
    new = review.revise(_ws(), a.company, a.asset, a.feedback, a.reviewer, AnthropicLLM())
    print(f"New version {new.id} (v{new.version}) created; run review to read it.")


def cmd_export(a) -> None:
    data = review.export_approved(_ws(), a.company, a.run)
    Path(a.out).write_bytes(data)
    print(f"Wrote {a.out} ({len(data)} bytes). Only approved assets are included.")


def cmd_serve(_a) -> None:
    from market_agents.api import run

    run()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="marketing-agent")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init-company", help="create a company workspace from a brand kit JSON file")
    s.add_argument("--company", required=True)
    s.add_argument("--brand", required=True)
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("add-product", help="add a product from a JSON file plus photos")
    s.add_argument("--company", required=True)
    s.add_argument("--product-file", required=True)
    s.add_argument("--images", nargs="*", default=[])
    s.set_defaults(fn=cmd_add_product)

    s = sub.add_parser("generate", help="run the agents for a product")
    s.add_argument("--company", required=True)
    s.add_argument("--product", required=True)
    s.add_argument("--channels", nargs="+", default=list(ALL_CHANNELS), choices=ALL_CHANNELS)
    s.add_argument("--posts", type=int, default=None, help="posts per social platform")
    s.set_defaults(fn=cmd_generate)

    s = sub.add_parser("review", help="print assets with their flags")
    s.add_argument("--company", required=True)
    s.add_argument("--run")
    s.add_argument("--status", choices=["pending", "approved", "rejected", "superseded"])
    s.set_defaults(fn=cmd_review)

    s = sub.add_parser("approve")
    s.add_argument("asset")
    s.add_argument("--company", required=True)
    s.add_argument("--reviewer", required=True)
    s.add_argument("--acknowledge-flags", action="store_true")
    s.set_defaults(fn=cmd_approve)

    s = sub.add_parser("reject")
    s.add_argument("asset")
    s.add_argument("--company", required=True)
    s.add_argument("--reviewer", required=True)
    s.add_argument("--note", default="")
    s.set_defaults(fn=cmd_reject)

    s = sub.add_parser("revise", help="regenerate one asset following feedback")
    s.add_argument("asset")
    s.add_argument("--company", required=True)
    s.add_argument("--reviewer", required=True)
    s.add_argument("--feedback", required=True)
    s.set_defaults(fn=cmd_revise)

    s = sub.add_parser("export", help="zip approved assets")
    s.add_argument("--company", required=True)
    s.add_argument("--run")
    s.add_argument("--out", default="approved.zip")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("serve", help="start the API and review UI on http://127.0.0.1:8000")
    s.set_defaults(fn=cmd_serve)

    args = p.parse_args(argv)
    try:
        args.fn(args)
    except (WorkspaceError, review.ReviewError, ValueError, RuntimeError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
