import ast
import re
import threading
from pathlib import Path

import pytest

from market_agents.models import (
    AdsOutput,
    BrandKit,
    ClaimCheck,
    ClaimIssue,
    Email,
    EmailOutput,
    GoogleAds,
    ImageAnalysis,
    MetaAd,
    ProductInfo,
    SeoCopy,
    SocialOutput,
    SocialPost,
)
from market_agents.workspace import Workspace

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "lumen-oak"


def words(n: int, lead: str = "Hello {{first_name}},") -> str:
    return lead + " " + " ".join(["calm"] * n)


class FakeLLM:
    """Deterministic stand-in for Claude. Records every call so tests can inspect prompts."""

    def __init__(self):
        self.calls: list[tuple[str, str, str]] = []
        self.lock = threading.Lock()
        self.bad_social_first = False  # first social draft breaks rules, repair draft is clean
        self.always_bad_social = False
        self.fail_schemas: set[str] = set()
        self.claim_issue: tuple[str, str, str] | None = None  # (item_id, claim, reason)

    def count(self, name: str) -> int:
        return sum(1 for n, _, _ in self.calls if n == name)

    def generate(self, schema, system, user, images=()):
        name = schema.__name__
        with self.lock:
            self.calls.append((name, system, user))
            n_so_far = sum(1 for c in self.calls if c[0] == name)
        if name in self.fail_schemas:
            raise RuntimeError(f"{name} exploded")
        if schema is ImageAnalysis:
            img = images[0].name if images else "x.jpg"
            return ImageAnalysis(image_file=img, subject="a lit candle in an amber jar", setting="wooden table",
                                 mood="calm", dominant_colors=["amber", "dark green"], notable_details=["wooden lid"],
                                 visible_text="", alt_text="An amber jar candle burning on a wooden table.",
                                 usable_for_graphics=True)
        if schema is SocialOutput:
            return self._social(user, n_so_far)
        if schema is SeoCopy:
            return self._seo()
        if schema is EmailOutput:
            return EmailOutput(emails=[self._email(k) for k in ("launch", "benefits", "reminder")])
        if schema is AdsOutput:
            return AdsOutput(google=self._google(), meta=[self._meta(i) for i in range(3)])
        if schema is ClaimCheck:
            if self.claim_issue and self.claim_issue[0] in user:
                return ClaimCheck(issues=[ClaimIssue(item_id=self.claim_issue[0], claim=self.claim_issue[1],
                                                     reason=self.claim_issue[2])])
            return ClaimCheck(issues=[])
        if schema is SocialPost:
            return self._post("instagram", 0, ast.literal_eval(re.findall(r"\"image_files\": (\[.*?\])", user, re.S)[0]
                                                               .replace("\n", ""))[0], suffix=" revised")
        if schema is Email:
            return self._email("launch")
        if schema is GoogleAds:
            return self._google()
        if schema is MetaAd:
            return self._meta(0)
        raise AssertionError(f"unexpected schema {name}")

    # ---- builders

    @staticmethod
    def _post(platform, i, image, suffix="", caption=None, tags=None):
        return SocialPost(platform=platform, image_file=image, headline=f"Slow evenings {i}{suffix}"[:40],
                          caption=caption or f"Light it, breathe out, and let the day settle. Post {i}.",
                          hashtags=tags if tags is not None else ["#LumenAndOak", "candles"], cta="Shop the candle",
                          alt_text="A candle in an amber jar.")

    def _social(self, user, n_so_far):
        images = ast.literal_eval(re.search(r"exact list: (\[.*?\])", user).group(1))
        per = int(re.search(r"exactly (\d+) social posts", user).group(1))
        broken = self.always_bad_social or (self.bad_social_first and n_so_far == 1)
        posts = []
        for p in ("instagram", "linkedin", "x"):
            for i in range(per):
                post = self._post(p, i, images[i % len(images)])
                if broken and p == "x" and i == 0:
                    post = post.model_copy(update={"caption": "cheap " + "x" * 300})
                posts.append(post)
        return SocialOutput(posts=posts)

    @staticmethod
    def _seo():
        return SeoCopy(title_tag="Cedar & Amber Soy Candle | Lumen & Oak",
                       meta_description="Hand-poured soy candle with cedarwood, amber and vanilla notes.",
                       short_description="A hand-poured soy candle for slow evenings.",
                       long_description="Hand-poured soy wax.\n\nCedarwood, amber and vanilla.\n\nA reusable amber jar.",
                       bullet_points=["Hand-poured soy wax", "Cotton wick", "Reusable amber jar"],
                       keywords=["soy candle", "cedar candle", "amber candle", "gift candle", "hand poured candle"])

    @staticmethod
    def _email(kind):
        return Email(kind=kind, subject=f"The {kind} note", preview_text="A quiet little note",
                     body_text=words(60), cta_text="See the candle")

    @staticmethod
    def _google():
        return GoogleAds(headlines=[f"Cedar Amber Candle {i}" for i in range(8)],
                         descriptions=["Hand-poured soy candle for slow evenings.", "Cedarwood, amber and vanilla.",
                                       "Reusable amber glass jar with a wooden lid."])

    @staticmethod
    def _meta(i):
        return MetaAd(primary_text=f"Slow evenings start here. Variant {i}.", headline=f"Cedar & Amber {i}",
                      description="Soy candle", cta="SHOP_NOW")


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def brand() -> BrandKit:
    return BrandKit.model_validate_json((SAMPLE / "brand.json").read_text())


@pytest.fixture
def product_info() -> ProductInfo:
    return ProductInfo.model_validate_json((SAMPLE / "product.json").read_text())


@pytest.fixture
def ws(tmp_path) -> Workspace:
    return Workspace(tmp_path / "ws")


@pytest.fixture
def company(ws, brand):
    key = ws.create_company("lumen-oak", brand)
    return "lumen-oak", key


@pytest.fixture
def product(ws, company, product_info):
    cid, _ = company
    ws.create_product(cid, product_info)
    for img in sorted((SAMPLE / "images").glob("*.jpg")):
        ws.add_image(cid, product_info.product_id, img.read_bytes())
    return ws.get_product(cid, product_info.product_id)
