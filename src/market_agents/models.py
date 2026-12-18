"""Data models: company brand kit, product facts, agent outputs, and stored assets."""

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def check_id(value: str, what: str = "id") -> str:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValueError(f"{what} must be 2-40 chars: lowercase letters, digits and hyphens, starting with a letter "
                         "or digit")
    return value


# --------------------------------------------------------------------------- company input


class Colors(BaseModel):
    primary: str = "#1F3A5F"
    secondary: str = "#F4EFE6"
    accent: str = "#E0A458"
    text: str = "#FFFFFF"

    @field_validator("primary", "secondary", "accent", "text")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not HEX_RE.fullmatch(v):
            raise ValueError("colors must look like #RRGGBB")
        return v


class BrandKit(BaseModel):
    company_name: str = Field(min_length=1, max_length=80)
    tagline: str = Field(default="", max_length=140)
    voice: str = Field(min_length=3, max_length=1000)
    audience: str = Field(default="", max_length=500)
    colors: Colors = Field(default_factory=Colors)
    banned_words: list[str] = Field(default_factory=list, max_length=100)
    brand_hashtags: list[str] = Field(default_factory=list, max_length=10)
    website: str = Field(default="", max_length=200)
    postal_address: str = Field(default="", max_length=300)
    required_disclaimer: str = Field(default="", max_length=500)
    logo_file: str | None = None
    font_file: str | None = None
    language: str = Field(default="en", max_length=20)


class ProductInfo(BaseModel):
    product_id: str
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="", max_length=120)
    description: str = Field(min_length=1, max_length=3000)
    features: list[str] = Field(default_factory=list, max_length=30)
    price: str = Field(default="", max_length=60)
    url: str = Field(default="", max_length=300)
    # Claims the company has substantiated. Anything riskier than these is flagged for review.
    approved_claims: list[str] = Field(default_factory=list, max_length=30)
    notes: str = Field(default="", max_length=1000)
    image_files: list[str] = Field(default_factory=list)

    @field_validator("product_id")
    @classmethod
    def _id(cls, v: str) -> str:
        return check_id(v, "product_id")


# --------------------------------------------------------------------------- agent outputs


class ImageAnalysis(BaseModel):
    image_file: str
    subject: str
    setting: str
    mood: str
    dominant_colors: list[str]
    notable_details: list[str]
    visible_text: str
    alt_text: str
    usable_for_graphics: bool


Platform = Literal["instagram", "linkedin", "x"]


class SocialPost(BaseModel):
    platform: Platform
    image_file: str
    headline: str
    caption: str
    hashtags: list[str]
    cta: str
    alt_text: str


class SocialOutput(BaseModel):
    posts: list[SocialPost]


class SeoCopy(BaseModel):
    title_tag: str
    meta_description: str
    short_description: str
    long_description: str
    bullet_points: list[str]
    keywords: list[str]


class Email(BaseModel):
    kind: Literal["launch", "benefits", "reminder"]
    subject: str
    preview_text: str
    body_text: str
    cta_text: str


class EmailOutput(BaseModel):
    emails: list[Email]


class GoogleAds(BaseModel):
    headlines: list[str]
    descriptions: list[str]


class MetaAd(BaseModel):
    primary_text: str
    headline: str
    description: str
    cta: Literal["SHOP_NOW", "LEARN_MORE", "ORDER_NOW", "GET_OFFER", "SIGN_UP"]


class AdsOutput(BaseModel):
    google: GoogleAds
    meta: list[MetaAd]


class ClaimIssue(BaseModel):
    item_id: str
    claim: str
    reason: str


class ClaimCheck(BaseModel):
    issues: list[ClaimIssue]


ITEM_MODELS: dict[str, type[BaseModel]] = {
    "social_post": SocialPost,
    "seo": SeoCopy,
    "email": Email,
    "google_ads": GoogleAds,
    "meta_ad": MetaAd,
}

# --------------------------------------------------------------------------- stored records

AssetStatus = Literal["pending", "approved", "rejected", "superseded"]


class Asset(BaseModel):
    id: str
    run_id: str
    product_id: str
    kind: str
    channel: str
    content: dict[str, Any]
    graphic: str | None = None
    status: AssetStatus = "pending"
    flags: list[str] = Field(default_factory=list)
    version: int = 1
    parent_id: str | None = None
    created_at: str
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    review_note: str | None = None


class Run(BaseModel):
    id: str
    product_id: str
    status: str
    created_at: str
    summary: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
