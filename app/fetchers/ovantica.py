"""Ovantica (Bengaluru): public 'Regular Price ₹N' for a model+storage variant.

Variant pages look like …/sell-iphone/used-apple-iphone-13/4-gb-128-gb. The exact
value needs their condition questionnaire and login, so we estimate from this.
"""
from __future__ import annotations

from .. import matching
from ..condition import Condition
from .common import anchors, body_text, find_price, result, sub_brand, up_to_result

SITE, LABEL = "ovantica", "Ovantica"
BASE = "https://ovantica.com/sell-old-mobile-phone"
BRAND_SLUG = {"apple": "sell-iphone", "google": "sell-google-pixel-phone", "xiaomi": "sell-mi-phone",
              "redmi": "sell-mi-phone", "poco": "sell-poco-phone"}


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="up_to")
    b = sub_brand(c)
    slug = BRAND_SLUG.get(b, f"sell-{b}-phone")
    await page.goto(f"{BASE}/{slug}", wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)
    models = [a for a in await anchors(page, f"/{slug}/used-") if a["href"].rstrip("/").count("/") == 5]
    hit = matching.best(c.model, models)
    if not hit:
        r["error"] = f"model '{c.model}' not found on Ovantica"
        return r

    await page.goto(hit["href"], wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    variants = [a for a in await anchors(page, hit["href"].rstrip("/") + "/") if "/" in a["text"] or "GB" in a["text"]]
    pick = None
    if c.storage_gb:
        pick = next((v for v in variants if c.storage_gb in matching.storage_in(v["text"])), None)
        if not pick:
            r["notes"].append(f"{c.storage_gb} GB variant not listed; used the first one")
    pick = pick or (variants[0] if variants else None)
    if pick:
        await page.goto(pick["href"], wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
    text = await body_text(page)
    r["url"] = page.url
    up_to = find_price(text, r"Regular\s+Price")
    elite = find_price(text, r"Elite\s+Price")
    if elite and up_to and elite > up_to:
        r["notes"].append(f"'Elite' price up to ₹{elite:,} if you also buy from them")
    r["notes"].append("Bengaluru-based; exact value after their condition questions and login")
    return up_to_result(r, up_to, c)
