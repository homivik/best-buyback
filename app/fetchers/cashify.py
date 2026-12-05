"""Cashify: the public 'Sell Upto ₹X' price for a model+storage variant.

The exact condition-based quote sits behind a phone-number OTP login, so we stop
at the public variant page and estimate from it.
"""
from __future__ import annotations

import re

from .. import matching, pricing
from ..condition import Condition
from .common import anchors, body_text, find_price, result

SITE, LABEL = "cashify", "Cashify"
BASE = "https://www.cashify.in/sell-old-mobile-phone"
PRICE_LABEL = r"(?:Sell|Get)\s*Up\s*to"          # label varies: "Sell Upto" / "Get Upto"
PRICE_JS = r"/(Sell|Get)\s*Up\s*to\s*₹\s*[\d,]+/i"
BRAND_SLUG = {"apple": "apple", "samsung": "samsung", "oneplus": "oneplus", "google": "google",
              "xiaomi": "xiaomi", "realme": "realme", "vivo": "vivo", "oppo": "oppo",
              "motorola": "motorola", "nothing": "nothing", "iqoo": "iqoo"}


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="up_to")
    slug = BRAND_SLUG.get(c.brand)
    if not slug:
        r["error"] = f"brand '{c.brand}' not mapped"
        return r

    await page.goto(f"{BASE}/sell-{slug}", wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    hit = matching.best(c.model, await anchors(page, "/sell-old-mobile-phone/used-"))
    for _ in range(15):  # most models sit behind "Load More"
        if hit:
            break
        more = page.get_by_text("Load More", exact=True).first
        try:
            await more.wait_for(state="visible", timeout=5000)
        except Exception:
            break
        if not await more.count():
            break
        await more.click()
        await page.wait_for_timeout(1000)
        hit = matching.best(c.model, await anchors(page, "/sell-old-mobile-phone/used-"))
    if not hit:
        r["error"] = f"model '{c.model}' not found on Cashify"
        return r

    await page.goto(hit["href"], wait_until="domcontentloaded")
    await page.wait_for_timeout(1200)
    if c.storage_gb:
        size = f"{c.storage_gb // 1024} TB" if c.storage_gb >= 1024 else f"{c.storage_gb} GB"
        # labels look like "128 GB" (iPhones) or "8 GB/256 GB" (Android)
        size_re = size.replace(" ", r"\s*")  # kept out of the f-string: Python <3.12 forbids backslashes there
        variant = page.get_by_text(re.compile(rf"(^|/)\s*{size_re}\s*$", re.I)).first
        if await variant.count():
            # picking a variant navigates to its own page, which shows the price.
            # Don't press "Get Exact Value": that opens the login-gated calculator.
            await variant.click()
            try:
                await page.wait_for_function(f"document.body.innerText.match({PRICE_JS})", timeout=10000)
            except Exception:
                pass
        else:
            r["notes"].append(f"{size} variant not listed; using model page")

    text = await body_text(page)
    up_to = find_price(text, PRICE_LABEL)
    r["url"] = page.url
    if not up_to:
        r["error"] = "couldn't read the 'up to' price"
        return r
    r["price"] = up_to
    r["estimate"], r["factors"] = pricing.estimate_from_up_to(up_to, c)
    r["ok"] = True
    r["notes"].append("Exact quote needs a phone-number login on Cashify")
    return r
