"""Per-company workspaces: brand kit, products, sanitized photos, hashed API key.

Every company lives in its own folder with its own SQLite file, so one company's data is never
reachable through another company's queries. IDs are validated and every path is checked to stay
inside the workspace root.
"""

import hashlib
import hmac
import io
import json
import secrets
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from market_agents.models import BrandKit, ProductInfo, check_id

MAX_PIXELS = 60_000_000
MAX_SIDE = 2400
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class WorkspaceError(Exception):
    pass


class NotFound(WorkspaceError):
    pass


class AlreadyExists(WorkspaceError):
    pass


class UploadRejected(WorkspaceError):
    pass


def sanitize_image(data: bytes, max_bytes: int) -> tuple[bytes, str]:
    """Validate an uploaded picture and re-encode it.

    Re-encoding drops EXIF (including GPS), embedded profiles and anything appended to the file.
    Returns (clean_bytes, extension).
    """
    if not data:
        raise UploadRejected("empty file")
    if len(data) > max_bytes:
        raise UploadRejected(f"file is larger than {max_bytes // (1024 * 1024)} MB")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ALLOWED_FORMATS:
                raise UploadRejected("only JPEG, PNG and WEBP images are accepted")
            if im.width * im.height > MAX_PIXELS:
                raise UploadRejected("image has too many pixels")
            im.load()
            im = ImageOps.exif_transpose(im)
            has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
            im = im.convert("RGBA") if has_alpha else im.convert("RGB")
    except UploadRejected:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as exc:
        raise UploadRejected("file is not a readable image") from exc
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    if has_alpha:
        im.save(out, "PNG", optimize=True)
        return out.getvalue(), "png"
    im.save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue(), "jpg"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class Workspace:
    def __init__(self, root: Path | str, max_upload_mb: int = 10, max_images_per_product: int = 10):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_upload_mb * 1024 * 1024
        self.max_images = max_images_per_product

    # ----------------------------------------------------------------- paths

    def _inside(self, path: Path) -> Path:
        resolved = path.resolve()
        if not resolved.is_relative_to(self.root):
            raise WorkspaceError("path escapes the workspace")
        return resolved

    def company_dir(self, company_id: str) -> Path:
        check_id(company_id, "company_id")
        return self._inside(self.root / "companies" / company_id)

    def exists(self, company_id: str) -> bool:
        try:
            return (self.company_dir(company_id) / "company.json").is_file()
        except (ValueError, WorkspaceError):
            return False

    def _require(self, company_id: str) -> Path:
        d = self.company_dir(company_id)
        if not (d / "company.json").is_file():
            raise NotFound("company not found")
        return d

    def db_path(self, company_id: str) -> Path:
        return self._require(company_id) / "app.db"

    def outputs_dir(self, company_id: str) -> Path:
        d = self._require(company_id) / "outputs"
        d.mkdir(exist_ok=True)
        return d

    def product_dir(self, company_id: str, product_id: str) -> Path:
        check_id(product_id, "product_id")
        return self._inside(self._require(company_id) / "products" / product_id)

    # ----------------------------------------------------------------- companies and keys

    def create_company(self, company_id: str, brand: BrandKit) -> str:
        d = self.company_dir(company_id)
        if d.exists():
            raise AlreadyExists("company already exists")
        for sub in ("brand", "products", "outputs"):
            (d / sub).mkdir(parents=True)
        key = "mk_" + secrets.token_urlsafe(32)
        (d / "company.json").write_text(
            json.dumps({"id": company_id, "api_key_sha256": hash_key(key), "created_at": _now()}, indent=2)
        )
        self.set_brand(company_id, brand)
        return key

    def verify_key(self, company_id: str, key: str) -> bool:
        if not key or not self.exists(company_id):
            return False
        stored = json.loads((self.company_dir(company_id) / "company.json").read_text())["api_key_sha256"]
        return hmac.compare_digest(stored, hash_key(key))

    def rotate_key(self, company_id: str) -> str:
        d = self._require(company_id)
        meta = json.loads((d / "company.json").read_text())
        key = "mk_" + secrets.token_urlsafe(32)
        meta["api_key_sha256"] = hash_key(key)
        (d / "company.json").write_text(json.dumps(meta, indent=2))
        return key

    def list_companies(self) -> list[str]:
        base = self.root / "companies"
        if not base.is_dir():
            return []
        return sorted(p.name for p in base.iterdir() if (p / "company.json").is_file())

    # ----------------------------------------------------------------- brand

    def get_brand(self, company_id: str) -> BrandKit:
        path = self._require(company_id) / "brand" / "brand.json"
        return BrandKit.model_validate_json(path.read_text())

    def set_brand(self, company_id: str, brand: BrandKit) -> None:
        d = self._require(company_id) / "brand"
        d.mkdir(exist_ok=True)
        # logo_file and font_file are managed by upload methods, never taken from client input
        current = None
        if (d / "brand.json").is_file():
            current = BrandKit.model_validate_json((d / "brand.json").read_text())
        brand = brand.model_copy(
            update={
                "logo_file": current.logo_file if current else None,
                "font_file": current.font_file if current else None,
            }
        )
        (d / "brand.json").write_text(brand.model_dump_json(indent=2))

    def save_logo(self, company_id: str, data: bytes) -> str:
        clean, _ = sanitize_image(data, self.max_bytes)
        d = self._require(company_id) / "brand"
        # always PNG so transparency survives; sanitize may return jpg for opaque logos
        with Image.open(io.BytesIO(clean)) as im:
            buf = io.BytesIO()
            im.convert("RGBA").save(buf, "PNG")
        (d / "logo.png").write_bytes(buf.getvalue())
        brand = self.get_brand(company_id).model_copy(update={"logo_file": "logo.png"})
        (d / "brand.json").write_text(brand.model_dump_json(indent=2))
        return "logo.png"

    def logo_path(self, company_id: str) -> Path | None:
        brand = self.get_brand(company_id)
        if not brand.logo_file:
            return None
        p = self._inside(self._require(company_id) / "brand" / brand.logo_file)
        return p if p.is_file() else None

    def font_path(self, company_id: str) -> Path | None:
        brand = self.get_brand(company_id)
        if not brand.font_file:
            return None
        p = self._inside(self._require(company_id) / "brand" / brand.font_file)
        return p if p.is_file() else None

    # ----------------------------------------------------------------- products

    def create_product(self, company_id: str, product: ProductInfo) -> ProductInfo:
        d = self.product_dir(company_id, product.product_id)
        if d.exists():
            raise AlreadyExists("product already exists")
        (d / "images").mkdir(parents=True)
        product = product.model_copy(update={"image_files": []})
        (d / "product.json").write_text(product.model_dump_json(indent=2))
        return product

    def update_product(self, company_id: str, product: ProductInfo) -> ProductInfo:
        current = self.get_product(company_id, product.product_id)
        product = product.model_copy(update={"image_files": current.image_files})
        path = self.product_dir(company_id, product.product_id) / "product.json"
        path.write_text(product.model_dump_json(indent=2))
        return product

    def get_product(self, company_id: str, product_id: str) -> ProductInfo:
        path = self.product_dir(company_id, product_id) / "product.json"
        if not path.is_file():
            raise NotFound("product not found")
        return ProductInfo.model_validate_json(path.read_text())

    def list_products(self, company_id: str) -> list[ProductInfo]:
        base = self._require(company_id) / "products"
        out = []
        for p in sorted(base.iterdir()):
            if (p / "product.json").is_file():
                out.append(ProductInfo.model_validate_json((p / "product.json").read_text()))
        return out

    def add_image(self, company_id: str, product_id: str, data: bytes) -> str:
        product = self.get_product(company_id, product_id)
        if len(product.image_files) >= self.max_images:
            raise UploadRejected(f"a product can have at most {self.max_images} images")
        clean, ext = sanitize_image(data, self.max_bytes)
        name = f"{hashlib.sha256(clean).hexdigest()[:12]}.{ext}"
        d = self.product_dir(company_id, product_id)
        (d / "images" / name).write_bytes(clean)
        if name not in product.image_files:
            product = product.model_copy(update={"image_files": [*product.image_files, name]})
            (d / "product.json").write_text(product.model_dump_json(indent=2))
        return name

    def remove_image(self, company_id: str, product_id: str, name: str) -> None:
        product = self.get_product(company_id, product_id)
        if name not in product.image_files:
            raise NotFound("image not found")
        d = self.product_dir(company_id, product_id)
        (self._inside(d / "images" / name)).unlink(missing_ok=True)
        product = product.model_copy(update={"image_files": [f for f in product.image_files if f != name]})
        (d / "product.json").write_text(product.model_dump_json(indent=2))

    def image_path(self, company_id: str, product_id: str, name: str) -> Path:
        product = self.get_product(company_id, product_id)
        if name not in product.image_files:  # allow-list: only names we generated
            raise NotFound("image not found")
        p = self._inside(self.product_dir(company_id, product_id) / "images" / name)
        if not p.is_file():
            raise NotFound("image not found")
        return p

    def analysis_cache(self, company_id: str, product_id: str) -> Path:
        d = self.product_dir(company_id, product_id) / "analysis"
        d.mkdir(exist_ok=True)
        return d
