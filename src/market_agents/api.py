"""HTTP API. Every company route needs that company's own X-API-Key; creating companies needs X-Admin-Key."""

import hmac
from functools import lru_cache
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from market_agents import review
from market_agents.config import get_settings
from market_agents.db import Db
from market_agents.llm import LLM, AnthropicLLM
from market_agents.models import Asset, BrandKit, ProductInfo, Run, check_id
from market_agents.pipeline import ALL_CHANNELS, execute_run, start_run
from market_agents.workspace import AlreadyExists, NotFound, UploadRejected, Workspace, WorkspaceError

app = FastAPI(title="Marketing Agents", version="0.1.0")
STATIC = Path(__file__).parent / "static"


@lru_cache
def get_ws() -> Workspace:
    s = get_settings()
    return Workspace(s.data_dir, s.max_upload_mb, s.max_images_per_product)


def get_llm() -> LLM:
    try:
        return AnthropicLLM()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


def company_auth(company_id: str, x_api_key: str | None = Header(default=None),
                 ws: Workspace = Depends(get_ws)) -> str:
    if not x_api_key:
        raise HTTPException(401, "missing X-API-Key header")
    # Same answer for "no such company" and "wrong key" so company names cannot be probed.
    if not ws.verify_key(company_id, x_api_key):
        raise HTTPException(403, "invalid credentials for this company")
    return company_id


def admin_auth(x_admin_key: str | None = Header(default=None)) -> None:
    configured = get_settings().admin_api_key
    if not configured:
        raise HTTPException(403, "admin API is disabled: set ADMIN_API_KEY")
    if not x_admin_key or not hmac.compare_digest(x_admin_key, configured):
        raise HTTPException(403, "invalid admin key")


def get_db(company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)) -> Db:
    return Db(ws.db_path(company_id))


# --------------------------------------------------------------------------- errors


@app.exception_handler(NotFound)
async def _nf(_: Request, exc: NotFound):
    return JSONResponse({"detail": str(exc)}, 404)


@app.exception_handler(AlreadyExists)
async def _ae(_: Request, exc: AlreadyExists):
    return JSONResponse({"detail": str(exc)}, 409)


@app.exception_handler(UploadRejected)
async def _ur(_: Request, exc: UploadRejected):
    return JSONResponse({"detail": str(exc)}, 400)


@app.exception_handler(WorkspaceError)
async def _we(_: Request, exc: WorkspaceError):
    return JSONResponse({"detail": str(exc)}, 400)


@app.exception_handler(review.NeedsAcknowledgement)
async def _na(_: Request, exc: review.NeedsAcknowledgement):
    return JSONResponse({"detail": str(exc), "code": "needs_acknowledgement"}, 409)


@app.exception_handler(review.ReviewError)
async def _re(_: Request, exc: review.ReviewError):
    return JSONResponse({"detail": str(exc)}, 409)


@app.exception_handler(ValueError)
async def _ve(_: Request, exc: ValueError):
    return JSONResponse({"detail": str(exc)}, 422)


# --------------------------------------------------------------------------- requests


class CreateCompany(BaseModel):
    company_id: str
    brand: BrandKit


class CampaignRequest(BaseModel):
    channels: list[str] = Field(default_factory=lambda: list(ALL_CHANNELS))
    posts_per_platform: int | None = Field(default=None, ge=1, le=5)


class ApproveRequest(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    acknowledge_flags: bool = False


class RejectRequest(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    note: str = Field(default="", max_length=500)


class ReviseRequest(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    feedback: str = Field(min_length=1, max_length=1000)


# --------------------------------------------------------------------------- routes


@app.get("/health")
def health():
    return {"status": "ok"}


APP_DIR = STATIC / "app"  # the built TypeScript app (web/ -> npm run build)


@app.get("/", include_in_schema=False)
def ui():
    if (APP_DIR / "index.html").is_file():
        return RedirectResponse("/app/")
    return HTMLResponse(
        "<h1>Marketing Agents API</h1><p>The web app is not built yet. Run <code>cd web &amp;&amp; npm install "
        "&amp;&amp; npm run build</code>, then restart. The API docs are at <a href='/docs'>/docs</a>.</p>"
    )


@app.post("/admin/companies", status_code=201, dependencies=[Depends(admin_auth)])
def create_company(body: CreateCompany, ws: Workspace = Depends(get_ws)):
    check_id(body.company_id, "company_id")
    key = ws.create_company(body.company_id, body.brand)
    return {"company_id": body.company_id, "api_key": key, "note": "Store this key now; it cannot be shown again."}


@app.post("/admin/companies/{company_id}/rotate-key", dependencies=[Depends(admin_auth)])
def rotate_key(company_id: str, ws: Workspace = Depends(get_ws)):
    return {"company_id": company_id, "api_key": ws.rotate_key(company_id)}


@app.get("/c/{company_id}/brand")
def get_brand(company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    return ws.get_brand(company_id)


@app.put("/c/{company_id}/brand")
def put_brand(brand: BrandKit, company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    ws.set_brand(company_id, brand)
    Db(ws.db_path(company_id)).audit("api", "brand_updated", {})
    return ws.get_brand(company_id)


@app.put("/c/{company_id}/logo")
def put_logo(file: UploadFile = File(...), company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    ws.save_logo(company_id, file.file.read(ws.max_bytes + 1))
    return ws.get_brand(company_id)


@app.get("/c/{company_id}/logo")
def get_logo(company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    path = ws.logo_path(company_id)
    if path is None:
        raise NotFound("no logo uploaded")
    return FileResponse(path, media_type="image/png")


@app.get("/c/{company_id}/products")
def list_products(company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    return ws.list_products(company_id)


@app.post("/c/{company_id}/products", status_code=201)
def create_product(product: ProductInfo, company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    created = ws.create_product(company_id, product)
    Db(ws.db_path(company_id)).audit("api", "product_created", {"product_id": created.product_id})
    return created


@app.put("/c/{company_id}/products/{product_id}")
def update_product(product_id: str, product: ProductInfo, company_id: str = Depends(company_auth),
                   ws: Workspace = Depends(get_ws)):
    if product.product_id != product_id:
        raise HTTPException(422, "product_id in the body must match the URL")
    return ws.update_product(company_id, product)


@app.get("/c/{company_id}/products/{product_id}")
def get_product(product_id: str, company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    return ws.get_product(company_id, product_id)


@app.post("/c/{company_id}/products/{product_id}/images", status_code=201)
def upload_image(product_id: str, file: UploadFile = File(...), company_id: str = Depends(company_auth),
                 ws: Workspace = Depends(get_ws)):
    name = ws.add_image(company_id, product_id, file.file.read(ws.max_bytes + 1))
    Db(ws.db_path(company_id)).audit("api", "image_added", {"product_id": product_id, "image": name})
    return {"image_file": name}


@app.get("/c/{company_id}/products/{product_id}/images/{name}")
def get_image(product_id: str, name: str, company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    return FileResponse(ws.image_path(company_id, product_id, name))


@app.delete("/c/{company_id}/products/{product_id}/images/{name}", status_code=204)
def delete_image(product_id: str, name: str, company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    ws.remove_image(company_id, product_id, name)
    return Response(status_code=204)


@app.post("/c/{company_id}/products/{product_id}/campaigns", status_code=202)
def start_campaign(product_id: str, body: CampaignRequest, background: BackgroundTasks,
                   company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws),
                   llm: LLM = Depends(get_llm)):
    bad = [c for c in body.channels if c not in ALL_CHANNELS]
    if bad or not body.channels:
        raise HTTPException(422, f"channels must be a non-empty subset of {list(ALL_CHANNELS)}")
    run_id = start_run(ws, company_id, product_id)
    background.add_task(execute_run, ws, company_id, product_id, run_id, llm, tuple(body.channels),
                        body.posts_per_platform)
    return {"run_id": run_id, "status": "running"}


@app.get("/c/{company_id}/runs")
def list_runs(db: Db = Depends(get_db)) -> list[Run]:
    return db.list_runs()


@app.get("/c/{company_id}/runs/{run_id}")
def get_run(run_id: str, db: Db = Depends(get_db)) -> Run:
    run = db.get_run(run_id)
    if run is None:
        raise NotFound("run not found")
    return run


@app.get("/c/{company_id}/assets")
def list_assets(run_id: str | None = None, status: str | None = None, product_id: str | None = None,
                db: Db = Depends(get_db)) -> list[Asset]:
    return db.list_assets(run_id=run_id, status=status, product_id=product_id)


@app.get("/c/{company_id}/assets/{asset_id}")
def get_asset(asset_id: str, db: Db = Depends(get_db)) -> Asset:
    asset = db.get_asset(asset_id)
    if asset is None:
        raise NotFound("asset not found")
    return asset


@app.get("/c/{company_id}/assets/{asset_id}/graphic")
def get_graphic(asset_id: str, company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws),
                db: Db = Depends(get_db)):
    asset = db.get_asset(asset_id)
    if asset is None or not asset.graphic:
        raise NotFound("graphic not found")
    base = ws.outputs_dir(company_id).resolve()
    path = (base / asset.graphic).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise NotFound("graphic not found")
    return FileResponse(path, media_type="image/png")


@app.post("/c/{company_id}/assets/{asset_id}/approve")
def approve_asset(asset_id: str, body: ApproveRequest, db: Db = Depends(get_db)) -> Asset:
    return review.approve(db, asset_id, body.reviewer, body.acknowledge_flags)


@app.post("/c/{company_id}/assets/{asset_id}/reject")
def reject_asset(asset_id: str, body: RejectRequest, db: Db = Depends(get_db)) -> Asset:
    return review.reject(db, asset_id, body.reviewer, body.note)


@app.post("/c/{company_id}/assets/{asset_id}/revise")
def revise_asset(asset_id: str, body: ReviseRequest, company_id: str = Depends(company_auth),
                 ws: Workspace = Depends(get_ws), llm: LLM = Depends(get_llm)) -> Asset:
    return review.revise(ws, company_id, asset_id, body.feedback, body.reviewer, llm)


@app.get("/c/{company_id}/export")
def export(run_id: str | None = None, company_id: str = Depends(company_auth), ws: Workspace = Depends(get_ws)):
    data = review.export_approved(ws, company_id, run_id)
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{company_id}-approved.zip"'})


@app.get("/c/{company_id}/audit")
def audit(db: Db = Depends(get_db)):
    return db.list_audit()


if (APP_DIR / "index.html").is_file():
    app.mount("/app", StaticFiles(directory=APP_DIR, html=True), name="app")


def run() -> None:
    import uvicorn

    uvicorn.run("market_agents.api:app", host="127.0.0.1", port=8000)
