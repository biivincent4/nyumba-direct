"""
AI layer for the rental marketplace.

Four jobs, each a single Claude call with a JSON-schema constrained answer:
  * review_listing   - screens a landlord's listing (text + photos) for genuineness and quality
  * parse_search     - turns "2 bed in Kilimani under 50k with parking" into filters
  * write_description- drafts a listing description from the landlord's details
  * business_insights- reads platform metrics and recommends actions to the operator

If no Anthropic credentials are configured (or a call fails), each job falls back to a
rule-based version so the platform keeps working. Every result says which engine produced it.
"""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
import os
import re
from decimal import Decimal
from typing import Literal

from django.conf import settings
from pydantic import BaseModel, ConfigDict, ValidationError

log = logging.getLogger(__name__)

MODEL = getattr(settings, "RENTALS_AI_MODEL", "claude-opus-5-5")
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_REVIEW_IMAGES = 4


# ---------------------------------------------------------------- schemas
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListingReview(_Strict):
    score: int  # 0-100, clamped after parsing
    verdict: Literal["approve", "needs_changes", "reject"]
    summary: str
    red_flags: list[str]
    suggestions: list[str]


class SearchFilters(_Strict):
    city: str | None
    neighborhood: str | None
    property_type: Literal["apartment", "house", "bedsitter", "studio", "townhouse"] | None
    min_bedrooms: int | None
    max_rent: float | None
    min_rent: float | None
    furnished: bool | None
    pets_allowed: bool | None
    amenities: list[str]
    keywords: list[str]


class Description(_Strict):
    title: str
    description: str


class Insights(_Strict):
    headline: str
    observations: list[str]
    recommended_actions: list[str]


# ---------------------------------------------------------------- client
_client = None


def ai_enabled() -> bool:
    if getattr(settings, "RENTALS_AI_DISABLED", False):
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.environ.get("ANTHROPIC_PROFILE") or os.path.isdir(os.path.expanduser("~/.config/anthropic")))


def _get_client():
    global _client
    if _client is None:
        import anthropic

        _client = anthropic.Anthropic(timeout=60.0)
    return _client


def _ask(schema: type[_Strict], system: str, content, effort: str = "low", max_tokens: int = 4000):
    """One structured Claude call. Returns a validated model, or None on any failure."""
    import anthropic

    try:
        response = _get_client().beta.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": schema.model_json_schema()},
            },
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        log.warning("Anthropic credentials rejected; using rule-based fallback")
        return None
    except anthropic.RateLimitError:
        log.warning("Anthropic rate limit hit; using rule-based fallback")
        return None
    except anthropic.APIStatusError as e:
        log.warning("Anthropic API error %s: %s", e.status_code, e.message)
        return None
    except anthropic.APIConnectionError:
        log.warning("Could not reach Anthropic API; using rule-based fallback")
        return None

    if response.stop_reason in ("refusal", "max_tokens"):
        log.warning("Claude stopped with %s", response.stop_reason)
        return None
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        return schema.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError) as e:
        log.warning("Unparseable AI output: %s", e)
        return None


# ---------------------------------------------------------------- listing review
REVIEW_SYSTEM = """You are the trust & safety reviewer for a rental marketplace that connects tenants \
directly with landlords, with no agents or middlemen. Tenants rely on you to keep fake, misleading \
and low-quality listings off the platform.

Review the listing and its photos. Judge:
- Genuineness: signs of a scam (rent far below what the area/size suggests, pressure to pay before \
viewing, requests to pay deposits off-platform, contact details or payment numbers in the description \
meant to bypass the platform, stock/watermarked/screenshot photos, photos that contradict the details).
- Completeness: enough real detail for a tenant to decide whether to visit (photos of main rooms, \
bedrooms/bathrooms, rent and deposit, location, amenities).
- Accuracy: description consistent with structured fields and photos.

score: 0-100 trust/quality score.
verdict: "approve" if it is safe and complete enough to publish; "needs_changes" if genuine but \
missing or unclear information the landlord can fix; "reject" only for likely scams or prohibited content.
red_flags: concrete problems (empty list if none). suggestions: specific fixes the landlord can make, \
written to the landlord. summary: one or two sentences for the moderation log."""


def _image_blocks(prop):
    blocks = []
    for img in list(prop.images.all()[:MAX_REVIEW_IMAGES]):
        try:
            with img.image.open("rb") as f:
                data = f.read()
        except (OSError, ValueError):
            continue
        media_type = mimetypes.guess_type(img.image.name)[0] or "image/jpeg"
        if media_type not in ("image/jpeg", "image/png", "image/gif", "image/webp"):
            continue
        blocks.append({"type": "image", "source": {"type": "base64", "media_type": media_type,
                                                    "data": base64.standard_b64encode(data).decode()}})
    return blocks


def _listing_facts(prop) -> dict:
    return {
        "title": prop.title, "description": prop.description, "type": prop.property_type,
        "bedrooms": prop.bedrooms, "bathrooms": prop.bathrooms, "size_sqm": prop.size_sqm,
        "rent_per_month": str(prop.rent), "deposit": str(prop.deposit), "city": prop.city,
        "neighborhood": prop.neighborhood, "amenities": prop.amenities, "furnished": prop.furnished,
        "pets_allowed": prop.pets_allowed, "photo_count": prop.images.count(),
    }


CONTACT_RE = re.compile(r"(\+?\d[\d\s\-]{8,}\d)|([\w.+-]+@[\w-]+\.[\w.]+)|(whats\s?app|m-?pesa|paybill|till\s*no)", re.I)


def _rule_review(prop, area_median: Decimal | None) -> ListingReview:
    flags, suggestions, score = [], [], 100
    photos = prop.images.count()
    if photos == 0:
        flags.append("No photos uploaded.")
        suggestions.append("Upload at least 3 clear photos: living room, a bedroom and the kitchen.")
        score -= 35
    elif photos < 3:
        suggestions.append("Add more photos (at least 3) so tenants can see the main rooms.")
        score -= 10
    if len(prop.description.split()) < 25:
        suggestions.append("Write a fuller description (at least 25 words): condition, water/power, security, nearby amenities.")
        score -= 15
    if CONTACT_RE.search(f"{prop.title} {prop.description}"):
        flags.append("Description contains contact details (phone or email) or payment instructions.")
        suggestions.append("Remove contact and payment details; tenants contact you through visit requests.")
        score -= 30
    if not prop.neighborhood:
        suggestions.append("Add the neighborhood so tenants can find the listing.")
        score -= 5
    if prop.rent and prop.deposit and prop.deposit > prop.rent * 3:
        flags.append("Deposit is more than 3x the monthly rent.")
        score -= 15
    if area_median and prop.rent < area_median * Decimal("0.4"):
        flags.append(f"Rent is far below the typical {area_median:.0f} for similar listings in {prop.city}.")
        score -= 30
    score = max(0, min(100, score))
    verdict = "approve" if score >= 70 and not flags else ("reject" if score < 35 else "needs_changes")
    summary = "Rule-based screening: " + ("no issues found." if verdict == "approve" else f"{len(flags)} red flag(s), {len(suggestions)} suggestion(s).")
    return ListingReview(score=score, verdict=verdict, summary=summary, red_flags=flags, suggestions=suggestions)


def review_listing(prop, area_median: Decimal | None = None) -> tuple[ListingReview, str]:
    if ai_enabled():
        facts = _listing_facts(prop)
        if area_median:
            facts["median_rent_for_similar_listings_in_city"] = str(area_median)
        content = _image_blocks(prop) + [{"type": "text", "text": "Listing:\n" + json.dumps(facts, indent=2)}]
        result = _ask(ListingReview, REVIEW_SYSTEM, content, effort="medium")
        if result:
            result.score = max(0, min(100, result.score))
            return result, "claude"
    return _rule_review(prop, area_median), "rules"


# ---------------------------------------------------------------- search
SEARCH_SYSTEM = """Convert a tenant's free-text house search into filters for a rental database. \
Rent is monthly in the local currency; interpret "50k" as 50000. Use null for anything not mentioned. \
amenities: short lowercase names like "parking", "wifi", "borehole", "gym", "pool", "security", "balcony". \
keywords: other important words worth matching in the description. Never invent a city or neighborhood."""

PROPERTY_TYPES = ["apartment", "house", "bedsitter", "studio", "townhouse"]
AMENITY_WORDS = ["parking", "wifi", "borehole", "gym", "pool", "security", "balcony", "garden", "lift", "generator", "cctv"]


def _rule_search(query: str, known_places: list[str]) -> SearchFilters:
    q = query.lower()

    def money(s):
        s = s.replace(",", "")
        return float(s[:-1]) * 1000 if s.endswith("k") else float(s)

    max_rent = min_rent = None
    if m := re.search(r"(?:under|below|less than|max(?:imum)?|<)\s*(?:kes|ksh|\$)?\s*([\d,.]+k?)", q):
        max_rent = money(m.group(1))
    if m := re.search(r"(?:over|above|more than|min(?:imum)?|from)\s*(?:kes|ksh|\$)?\s*([\d,.]+k?)", q):
        min_rent = money(m.group(1))
    beds = None
    if m := re.search(r"(\d+)\s*(?:-|\s)?\s*(?:bed|br|bedroom)", q):
        beds = int(m.group(1))
    ptype = next((t for t in PROPERTY_TYPES if t in q), None)
    place = next((p for p in known_places if p and p.lower() in q), None)
    return SearchFilters(
        city=None, neighborhood=place, property_type=ptype, min_bedrooms=beds, max_rent=max_rent,
        min_rent=min_rent, furnished=True if "furnished" in q and "unfurnished" not in q else None,
        pets_allowed=True if "pet" in q else None,
        amenities=[a for a in AMENITY_WORDS if a in q], keywords=[],
    )


def parse_search(query: str, known_places: list[str]) -> tuple[SearchFilters, str]:
    if ai_enabled():
        text = f"Places that exist on the platform: {', '.join(known_places[:200]) or 'none yet'}\n\nSearch: {query}"
        result = _ask(SearchFilters, SEARCH_SYSTEM, text, effort="low", max_tokens=1500)
        if result:
            return result, "claude"
    return _rule_search(query, known_places), "rules"


# ---------------------------------------------------------------- descriptions
DESCRIBE_SYSTEM = """Write a rental listing for a landlord on a direct-to-tenant marketplace. \
Be accurate: use only the facts given and never invent features, distances or prices. Warm, plain \
language, 80-150 words, no contact details, no ALL CAPS, no exclamation marks. \
title: under 70 characters, e.g. "Bright 2-bedroom apartment in Kilimani with parking"."""


def write_description(details: dict) -> tuple[Description, str]:
    if ai_enabled():
        result = _ask(Description, DESCRIBE_SYSTEM, "Facts:\n" + json.dumps(details, indent=2, default=str), effort="low")
        if result:
            return result, "claude"
    beds = details.get("bedrooms") or 1
    ptype = details.get("property_type") or "home"
    where = ", ".join(x for x in [details.get("neighborhood"), details.get("city")] if x)
    amen = details.get("amenities") or []
    title = f"{beds}-bedroom {ptype} in {where}" if where else f"{beds}-bedroom {ptype}"
    parts = [f"A {'furnished ' if details.get('furnished') else ''}{beds}-bedroom, "
             f"{details.get('bathrooms') or 1}-bathroom {ptype}{' in ' + where if where else ''}."]
    if amen:
        parts.append("Amenities include " + ", ".join(amen) + ".")
    if details.get("rent"):
        parts.append(f"Rent is {details['rent']} per month" + (f" with a deposit of {details['deposit']}." if details.get("deposit") else "."))
    if details.get("notes"):
        parts.append(str(details["notes"]).strip())
    parts.append("Request a site visit to view it in person.")
    return Description(title=title[:70], description=" ".join(parts)), "rules"


# ---------------------------------------------------------------- insights
INSIGHTS_SYSTEM = """You are the operations analyst for a rental marketplace connecting tenants \
directly with landlords. Read the platform metrics and tell the operator what is happening and what \
to do this week. Be specific and quantitative; refer to the numbers. 3-6 observations, 3-5 actions."""


def business_insights(metrics: dict) -> tuple[Insights, str]:
    if ai_enabled():
        result = _ask(Insights, INSIGHTS_SYSTEM, json.dumps(metrics, indent=2, default=str), effort="medium")
        if result:
            return result, "claude"
    obs, actions = [], []
    l, v = metrics["listings"], metrics["visits"]
    obs.append(f"{l['published']} published listings out of {l['total']} total.")
    if l["awaiting_landlord_fixes"]:
        obs.append(f"{l['awaiting_landlord_fixes']} listings are waiting on landlord fixes.")
        actions.append("Nudge landlords with listings in 'changes requested' to apply the AI suggestions.")
    if l["pending_review"]:
        actions.append(f"Clear the moderation queue ({l['pending_review']} listings).")
    if v["pending"]:
        obs.append(f"{v['pending']} visit requests are still waiting for a landlord response.")
        actions.append("Remind landlords to respond to visit requests within 24 hours.")
    if v["total"]:
        obs.append(f"Visit approval rate: {v['approval_rate']}%.")
    if metrics.get("top_searched_places"):
        obs.append("Most searched areas: " + ", ".join(metrics["top_searched_places"]) + ".")
    if not actions:
        actions.append("Recruit more landlords in the most searched areas.")
    return Insights(headline="Platform snapshot (rule-based)", observations=obs, recommended_actions=actions), "rules"
