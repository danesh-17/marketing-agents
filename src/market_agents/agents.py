"""The four copy agents. Each one has a schema, a prompt, and rule checks with an automatic repair loop."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel

from market_agents.compliance import text_violations
from market_agents.llm import LLM
from market_agents.models import (
    AdsOutput,
    BrandKit,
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
from market_agents.prompts import COPY_RULES, SAFETY_RULES, data_block

# Platform limits at the time of writing. Check each platform's current docs before relying on them.
X_MAX = 280
CAPTION_MAX = {"instagram": 2200, "linkedin": 3000, "x": X_MAX}
TAGS_MAX = {"instagram": 15, "linkedin": 5, "x": 3}
HEADLINE_MAX, CTA_MAX = 40, 24
TITLE_MAX, META_MAX = 60, 160
SUBJECT_MAX, PREVIEW_MAX, EMAIL_WORDS = 60, 90, (40, 250)
G_HEADLINE_MAX, G_DESC_MAX = 30, 90
META_PRIMARY_MAX, META_HEADLINE_MAX, META_DESC_MAX = 125, 40, 30
PLATFORMS = ("instagram", "linkedin", "x")


@dataclass
class Context:
    brand: BrandKit
    product: ProductInfo
    analyses: list[ImageAnalysis]
    posts_per_platform: int = 2


@dataclass
class Item:
    kind: str
    channel: str
    content: BaseModel


# --------------------------------------------------------------------------- shared helpers


def social_text(p: SocialPost) -> str:
    tags = " ".join("#" + t for t in p.hashtags)
    return p.caption + (f"\n\n{tags}" if tags else "")


def _data(ctx: Context) -> str:
    brand = ctx.brand.model_dump(exclude={"logo_file", "font_file"})
    product = ctx.product.model_dump()
    return "\n".join([
        data_block("brand", brand),
        data_block("product", product),
        data_block("image_analysis", [a.model_dump() for a in ctx.analyses]),
    ])


def _system(ctx: Context, role: str) -> str:
    return f"You are {role} for {ctx.brand.company_name}. {COPY_RULES} {SAFETY_RULES}"


def _repair(feedback: list[str], previous: BaseModel | None) -> str:
    if not feedback:
        return ""
    prev = data_block("previous_draft", json.loads(previous.model_dump_json())) if previous else ""
    rules = data_block("feedback", feedback)
    return (
        f"\n\nYour previous draft broke the rules listed in <feedback>. Fix every one of them and keep what was "
        f"already fine.\n{prev}\n{rules}"
    )


def _clean_tags(tags: list[str]) -> list[str]:
    seen, out = set(), []
    for t in tags:
        t = re.sub(r"[^A-Za-z0-9_]", "", t.lstrip("#").strip())
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


# --------------------------------------------------------------------------- item rule checks


def check_social(p: SocialPost, ctx: Context) -> list[str]:
    v = []
    if len(social_text(p)) > CAPTION_MAX[p.platform]:
        v.append(f"{p.platform} caption with hashtags is {len(social_text(p))} chars; max {CAPTION_MAX[p.platform]}")
    if len(p.hashtags) > TAGS_MAX[p.platform]:
        v.append(f"{p.platform} allows at most {TAGS_MAX[p.platform]} hashtags; got {len(p.hashtags)}")
    if not p.headline.strip() or len(p.headline) > HEADLINE_MAX:
        v.append(f"graphic headline must be 1-{HEADLINE_MAX} chars; got {len(p.headline)}")
    if len(p.cta) > CTA_MAX:
        v.append(f"cta must be at most {CTA_MAX} chars; got {len(p.cta)}")
    if p.image_file not in ctx.product.image_files:
        v.append(f"image_file '{p.image_file}' is not one of {ctx.product.image_files}")
    if not p.caption.strip():
        v.append("caption is empty")
    return v


def check_seo(s: SeoCopy, ctx: Context) -> list[str]:
    v = []
    if not s.title_tag.strip() or len(s.title_tag) > TITLE_MAX:
        v.append(f"title_tag must be 1-{TITLE_MAX} chars; got {len(s.title_tag)}")
    if not s.meta_description.strip() or len(s.meta_description) > META_MAX:
        v.append(f"meta_description must be 1-{META_MAX} chars; got {len(s.meta_description)}")
    if not 3 <= len(s.bullet_points) <= 6:
        v.append(f"need 3-6 bullet_points; got {len(s.bullet_points)}")
    if not 5 <= len(s.keywords) <= 12:
        v.append(f"need 5-12 keywords; got {len(s.keywords)}")
    if not s.long_description.strip() or not s.short_description.strip():
        v.append("short_description and long_description must not be empty")
    return v


def check_email(e: Email, ctx: Context) -> list[str]:
    v = []
    words = len(e.body_text.split())
    if not e.subject.strip() or len(e.subject) > SUBJECT_MAX:
        v.append(f"{e.kind} subject must be 1-{SUBJECT_MAX} chars; got {len(e.subject)}")
    if len(e.preview_text) > PREVIEW_MAX:
        v.append(f"{e.kind} preview_text must be at most {PREVIEW_MAX} chars; got {len(e.preview_text)}")
    if not EMAIL_WORDS[0] <= words <= EMAIL_WORDS[1]:
        v.append(f"{e.kind} body_text must be {EMAIL_WORDS[0]}-{EMAIL_WORDS[1]} words; got {words}")
    if "{{first_name}}" not in e.body_text:
        v.append(f"{e.kind} body_text must greet the reader with the placeholder {{{{first_name}}}}")
    if not e.cta_text.strip():
        v.append(f"{e.kind} cta_text is empty")
    return v


def check_google(g: GoogleAds, ctx: Context) -> list[str]:
    v = []
    if not 8 <= len(g.headlines) <= 15:
        v.append(f"need 8-15 Google headlines; got {len(g.headlines)}")
    if not 3 <= len(g.descriptions) <= 4:
        v.append(f"need 3-4 Google descriptions; got {len(g.descriptions)}")
    for i, h in enumerate(g.headlines):
        if not h.strip() or len(h) > G_HEADLINE_MAX:
            v.append(f"Google headline {i + 1} must be 1-{G_HEADLINE_MAX} chars; got {len(h)}")
    for i, d in enumerate(g.descriptions):
        if not d.strip() or len(d) > G_DESC_MAX:
            v.append(f"Google description {i + 1} must be 1-{G_DESC_MAX} chars; got {len(d)}")
    if len({h.strip().lower() for h in g.headlines}) != len(g.headlines):
        v.append("Google headlines must be unique")
    return v


def check_meta(m: MetaAd, ctx: Context) -> list[str]:
    v = []
    if not m.primary_text.strip() or len(m.primary_text) > META_PRIMARY_MAX:
        v.append(f"Meta primary_text must be 1-{META_PRIMARY_MAX} chars; got {len(m.primary_text)}")
    if not m.headline.strip() or len(m.headline) > META_HEADLINE_MAX:
        v.append(f"Meta headline must be 1-{META_HEADLINE_MAX} chars; got {len(m.headline)}")
    if len(m.description) > META_DESC_MAX:
        v.append(f"Meta description must be at most {META_DESC_MAX} chars; got {len(m.description)}")
    return v


ITEM_CHECKS: dict[str, Callable] = {
    "social_post": check_social, "seo": check_seo, "email": check_email, "google_ads": check_google,
    "meta_ad": check_meta,
}


def check_item(kind: str, item: BaseModel, ctx: Context) -> list[str]:
    """Format limits plus brand rules for one item. Used by agents and by single-asset revisions."""
    return ITEM_CHECKS[kind](item, ctx) + text_violations(ctx.brand, ctx.product, json.loads(item.model_dump_json()))


def normalize_item(kind: str, item: BaseModel) -> BaseModel:
    if kind == "social_post":
        return item.model_copy(update={"hashtags": _clean_tags(item.hashtags)})
    return item


# --------------------------------------------------------------------------- agent specs


@dataclass
class AgentSpec:
    name: str
    schema: type[BaseModel]
    prompt: Callable[[Context, list[str], BaseModel | None], tuple[str, str]]
    items: Callable[[BaseModel], list[Item]]
    check_set: Callable[[BaseModel, Context], list[str]] = field(default=lambda out, ctx: [])
    # which channels this spec writes for, used by the CLI and docs
    channels: tuple[str, ...] = ()


def _social_prompt(ctx, feedback, previous):
    n = ctx.posts_per_platform
    user = (
        f"{_data(ctx)}\n\nWrite exactly {n} social posts for each of instagram, linkedin and x "
        f"({n * 3} posts total). Each post needs a different angle and, where possible, a different "
        f"image_file taken from this exact list: {ctx.product.image_files}. Prefer images whose analysis says "
        "usable_for_graphics is true.\n"
        f"- headline: short text printed on the graphic, at most {HEADLINE_MAX} characters.\n"
        f"- caption: the post text without hashtags. X caption plus hashtags at most {X_MAX} characters.\n"
        f"- hashtags: words without the # sign. Max {TAGS_MAX['instagram']} for instagram, {TAGS_MAX['linkedin']} "
        f"for linkedin, {TAGS_MAX['x']} for x. Include brand.brand_hashtags where they fit.\n"
        f"- cta: button text on the graphic, at most {CTA_MAX} characters.\n"
        "- alt_text: accurate description of the chosen image based on image_analysis."
    )
    return _system(ctx, "a senior social media copywriter"), user + _repair(feedback, previous)


def _social_set(out: SocialOutput, ctx: Context) -> list[str]:
    counts = {p: sum(1 for x in out.posts if x.platform == p) for p in PLATFORMS}
    return [f"need exactly {ctx.posts_per_platform} {p} posts; got {c}" for p, c in counts.items()
            if c != ctx.posts_per_platform]


def _social_items(out: SocialOutput) -> list[Item]:
    return [Item("social_post", p.platform, p) for p in out.posts]


def _seo_prompt(ctx, feedback, previous):
    user = (
        f"{_data(ctx)}\n\nWrite product page copy for search and shopping listings. "
        f"title_tag at most {TITLE_MAX} chars with the product name early. meta_description at most {META_MAX} "
        "chars with a benefit and a soft call to action. short_description: 1-2 sentences. long_description: "
        "3 short paragraphs separated by blank lines. bullet_points: 3-6 scannable feature bullets. "
        "keywords: 5-12 search phrases a real shopper would type."
    )
    return _system(ctx, "an e-commerce SEO copywriter"), user + _repair(feedback, previous)


def _seo_items(out: SeoCopy) -> list[Item]:
    return [Item("seo", "web", out)]


def _email_prompt(ctx, feedback, previous):
    user = (
        f"{_data(ctx)}\n\nWrite a 3-email campaign, in this order: kind=launch (introduce the product), "
        "kind=benefits (what it does for the buyer, using only supplied facts), kind=reminder (gentle nudge, "
        f"no fake urgency or invented deadlines). subject at most {SUBJECT_MAX} chars. preview_text at most "
        f"{PREVIEW_MAX} chars. body_text {EMAIL_WORDS[0]}-{EMAIL_WORDS[1]} words, plain text, starting with a "
        "greeting that uses the literal placeholder {{first_name}}. Do not add an unsubscribe line or address: the "
        "system appends the legal footer. cta_text is the button label."
    )
    return _system(ctx, "an email marketing copywriter"), user + _repair(feedback, previous)


def _email_set(out: EmailOutput, ctx: Context) -> list[str]:
    kinds = [e.kind for e in out.emails]
    if kinds == ["launch", "benefits", "reminder"]:
        return []
    return [f"emails must be launch, benefits, reminder in order; got {kinds}"]


def _email_items(out: EmailOutput) -> list[Item]:
    return [Item("email", "email", e) for e in out.emails]


def _ads_prompt(ctx, feedback, previous):
    user = (
        f"{_data(ctx)}\n\nWrite paid ad copy.\n"
        f"google: 8-15 unique headlines at most {G_HEADLINE_MAX} chars each; 3-4 descriptions at most "
        f"{G_DESC_MAX} chars each.\n"
        f"meta: exactly 3 variants with different angles; primary_text at most {META_PRIMARY_MAX} chars, headline "
        f"at most {META_HEADLINE_MAX}, description at most {META_DESC_MAX}; cta from the allowed list."
    )
    return _system(ctx, "a performance-marketing copywriter"), user + _repair(feedback, previous)


def _ads_set(out: AdsOutput, ctx: Context) -> list[str]:
    return [] if len(out.meta) == 3 else [f"need exactly 3 Meta variants; got {len(out.meta)}"]


def _ads_items(out: AdsOutput) -> list[Item]:
    return [Item("google_ads", "google", out.google), *[Item("meta_ad", "meta", m) for m in out.meta]]


SPECS: dict[str, AgentSpec] = {
    "social": AgentSpec("social", SocialOutput, _social_prompt, _social_items, _social_set,
                        ("instagram", "linkedin", "x")),
    "seo": AgentSpec("seo", SeoCopy, _seo_prompt, _seo_items, channels=("web",)),
    "email": AgentSpec("email", EmailOutput, _email_prompt, _email_items, _email_set, ("email",)),
    "ads": AgentSpec("ads", AdsOutput, _ads_prompt, _ads_items, _ads_set, ("google", "meta")),
}


# --------------------------------------------------------------------------- runner


@dataclass
class AgentResult:
    items: list[Item]
    attempts: int
    set_violations: list[str] = field(default_factory=list)  # about the whole output, e.g. wrong post count
    item_violations: list[list[str]] = field(default_factory=list)  # one list per item, same order as items

    @property
    def violations(self) -> list[str]:
        return self.set_violations + [v for vs in self.item_violations for v in vs]


def _normalize_output(spec: AgentSpec, out: BaseModel) -> BaseModel:
    if spec.name == "social":
        return out.model_copy(update={"posts": [normalize_item("social_post", p) for p in out.posts]})
    return out


def run_agent(llm: LLM, spec: AgentSpec, ctx: Context, max_attempts: int = 3) -> AgentResult:
    """Generate, check every rule, and ask the model to repair its own draft up to max_attempts times."""
    feedback: list[str] = []
    out: BaseModel | None = None
    result: AgentResult | None = None
    for attempt in range(1, max_attempts + 1):
        system, user = spec.prompt(ctx, feedback, out)
        out = _normalize_output(spec, llm.generate(spec.schema, system, user))
        items = spec.items(out)
        result = AgentResult(
            items=items,
            attempts=attempt,
            set_violations=list(spec.check_set(out, ctx)),
            item_violations=[check_item(it.kind, it.content, ctx) for it in items],
        )
        if not result.violations:
            return result
        feedback = result.set_violations + [
            f"{it.kind} #{i}: {v}" for i, (it, vs) in enumerate(zip(items, result.item_violations, strict=True), 1)
            for v in vs
        ]
    return result
