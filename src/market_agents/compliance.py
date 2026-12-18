"""Brand and claim checks. Deterministic rules first, then an LLM pass for unsupported factual claims."""

import re
from typing import Any

from market_agents.llm import LLM
from market_agents.models import BrandKit, ClaimCheck, ProductInfo
from market_agents.prompts import SAFETY_RULES, data_block

# Phrases that regulators and ad platforms treat as risky. Allowed only if the company lists them
# in the product's approved_claims.
RISKY_TERMS = [
    "guaranteed", "guarantee", "cure", "cures", "clinically proven", "risk-free", "miracle", "100%",
    "#1", "best in the world", "no side effects", "doctor recommended",
]


def all_strings(value: Any) -> list[str]:
    """Every string anywhere inside a nested dict/list structure."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in all_strings(v)]
    if isinstance(value, list | tuple):
        return [s for v in value for s in all_strings(v)]
    return []


def _word_re(term: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", re.IGNORECASE)


def text_violations(brand: BrandKit, product: ProductInfo, content: dict) -> list[str]:
    """Banned words and unapproved risky claims found in any text of one item."""
    text = "\n".join(all_strings(content))
    out: list[str] = []
    for word in brand.banned_words:
        if word.strip() and _word_re(word.strip()).search(text):
            out.append(f"uses banned word '{word.strip()}'")
    approved = " ".join(product.approved_claims).lower()
    for term in RISKY_TERMS:
        if term.lower() not in approved and _word_re(term).search(text):
            out.append(f"uses risky claim '{term}' that is not in the product's approved claims")
    return out


CLAIM_SYSTEM = (
    "You are a strict fact-checker for marketing copy. You compare copy against the product facts the company "
    "supplied. " + SAFETY_RULES
)


def check_claims(llm: LLM, product: ProductInfo, items: dict[str, str]) -> dict[str, list[str]]:
    """Ask Claude which factual claims in each piece of copy are not backed by the product facts.

    `items` maps item id to its text. Returns item id -> list of issue strings. Subjective style
    ("a cozy evening") is not flagged; specific numbers, performance, certifications, awards,
    discounts, delivery promises, reviews and comparisons are.
    """
    if not items:
        return {}
    facts = {
        "name": product.name, "category": product.category, "description": product.description,
        "features": product.features, "price": product.price, "approved_claims": product.approved_claims,
    }
    user = (
        f"{data_block('product', facts)}\n\n"
        f"{data_block('copy', [{'item_id': k, 'text': v} for k, v in items.items()])}\n\n"
        "List every factual claim in the copy that the product data does not support: specific numbers, "
        "measurements, performance, certifications, awards, prices or discounts, delivery or stock promises, "
        "testimonials, and comparisons with other brands. Do not flag subjective brand voice or generic "
        "invitations to buy. Return one issue per unsupported claim with the item_id it appears in. "
        "Return an empty list if everything is supported."
    )
    result = llm.generate(ClaimCheck, CLAIM_SYSTEM, user)
    found: dict[str, list[str]] = {}
    for issue in result.issues:
        if issue.item_id in items:
            found.setdefault(issue.item_id, []).append(f"unsupported claim: \"{issue.claim}\" ({issue.reason})")
    return found
