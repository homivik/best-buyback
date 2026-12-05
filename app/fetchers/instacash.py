"""InstaCash: the public 'Instacash Get Upto N' price for a model+storage variant.

Each variant has its own page (…/apple/apple-iphone-13-128gb-7391). The final offer
needs their app diagnostic, so we read the public top price and estimate from it.
"""
from __future__ import annotations

import re

from .. import matching
from ..condition import Condition
from .common import anchors, body_text, find_number, result, up_to_result

SITE, LABEL = "instacash", "InstaCash"
BASE = "https://www.getinstacash.in/sell/used-smartphone"
BRAND_PAGE = {"apple": "apple-101", "samsung": "samsung-103", "xiaomi": "xiaomi-104",
              "oneplus": "oneplus-107", "oppo": "oppo-120", "vivo": "vivo-131"}


def _slug_text(href: str) -> str:
    """'…/apple/apple-iphone-13-128gb-7391' -> 'apple iphone 13 128gb'"""
    slug = href.rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"-\d+$", "", slug).replace("-", " ")


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="up_to")
    brand_page = BRAND_PAGE.get(c.brand)
    if not brand_page:
        r["error"] = f"InstaCash lists only Apple, Samsung, Xiaomi, OnePlus, Oppo and Vivo online"
        return r
    await page.goto(f"{BASE}/{brand_page}", wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)
    brand = brand_page.rsplit("-", 1)[0]
    variants = [{"href": a["href"], "text": _slug_text(a["href"])}
                for a in await anchors(page, f"/sell/used-smartphone/{brand}/")]
    if c.storage_gb:
        sized = [v for v in variants if c.storage_gb in matching.storage_in(v["text"])]
        variants = sized or variants
    hit = matching.best(c.model, variants)
    if not hit:
        r["error"] = f"model '{c.model}' not found on InstaCash"
        return r
    if c.storage_gb and c.storage_gb not in matching.storage_in(hit["text"]):
        r["notes"].append(f"{c.storage_gb} GB variant not listed; used {hit['text']}")

    await page.goto(hit["href"], wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    text = await body_text(page)
    r["url"] = page.url
    up_to = find_number(text, r"Instacash\s+Get\s+Up\s*to")
    prime = find_number(text, r"Prime\s+Get\s+Up\s*to")
    if prime and up_to and prime > up_to:
        r["notes"].append(f"'Prime' doorstep evaluation goes up to ₹{prime:,}")
    r["notes"].append("Final offer comes after their in-app diagnostic; free pickup in Bengaluru")
    return up_to_result(r, up_to, c)
