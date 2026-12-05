"""Budli: the public 'GET UP TO ₹X' price on the model page.

Budli's on-page quote form is protected by reCAPTCHA, so we only read the public
model-level price (not per storage variant) and estimate from it.
"""
from __future__ import annotations

from .. import matching, pricing
from ..condition import Condition
from .common import anchors, body_text, find_price, result

SITE, LABEL = "budli", "Budli"
INDEX = "https://budli.in/sell-used-mobile-phones/"
BRAND_HINT = {"apple": "apple", "samsung": "samsung", "xiaomi": "xiaomi", "motorola": "motorola",
              "realme": "realme", "google": "google", "oneplus": "oneplus", "vivo": "vivo", "oppo": "oppo"}


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="up_to")
    hint = BRAND_HINT.get(c.brand, "others")
    await page.goto(INDEX, wait_until="domcontentloaded")
    await page.wait_for_timeout(1000)
    brand_links = [l for l in await anchors(page, "/sell-used-mobile-phones/")
                   if hint in l["href"].split("/sell-used-mobile-phones/")[-1]]
    brand_url = (brand_links[0]["href"] if brand_links else INDEX + hint).rstrip("/") + "/"

    await page.goto(brand_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(1200)
    models = [l for l in await anchors(page, brand_url) if l["href"].rstrip("/") != brand_url.rstrip("/")]
    hit = matching.best(c.model, models)
    if not hit:
        r["error"] = f"model '{c.model}' not found on Budli"
        return r

    await page.goto(hit["href"], wait_until="domcontentloaded")
    await page.wait_for_timeout(1000)
    text = await body_text(page)
    up_to = find_price(text, r"GET\s+UP\s+TO")
    r["url"] = page.url
    if not up_to:
        r["error"] = "couldn't read the 'Get up to' price"
        return r
    r["price"] = up_to
    r["estimate"], r["factors"] = pricing.estimate_from_up_to(up_to, c)
    r["ok"] = True
    r["notes"].append("Model-level top price (not per storage); price locked 7 days; paid after inspection")
    return r
