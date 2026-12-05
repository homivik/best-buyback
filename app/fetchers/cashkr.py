"""Cashkr: the public 'You get up to ₹X' price for a model+storage variant.

The condition-based estimate is masked (₹ XX,XXX) until you log in.
"""
from __future__ import annotations

import re

from .. import matching, pricing
from ..condition import Condition
from .common import anchors, body_text, find_price, result

SITE, LABEL = "cashkr", "Cashkr"
BASE = "https://www.cashkr.com/sell-old-mobile-phones"


async def _model_url(page, c: Condition) -> str | None:
    await page.goto(f"{BASE}/{c.brand}", wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    links = [l for l in await anchors(page, f"/sell-old-mobile-phones/{c.brand}/")
             if l["href"].rstrip("/").count("/") == f"{BASE}/{c.brand}/x".count("/")]
    hit = matching.best(c.model, links)
    if hit:
        return hit["href"]
    # fallback: the header search box
    box = page.locator("header input, input[type='search'], input[placeholder]").first
    if await box.count():
        await box.fill(c.model)
        await page.wait_for_timeout(1500)
        opts = await page.evaluate("""() => [...document.querySelectorAll('a[href*="/sell-old-mobile-phones/"], [role=option], li')]
            .map(e => ({href: e.href || '', text: (e.innerText||'').trim()})).filter(e => e.text && e.text.length < 60)""")
        hit = matching.best(c.model, opts)
        if hit and hit.get("href"):
            return hit["href"]
    return None


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="up_to")
    url = await _model_url(page, c)
    if not url:
        r["error"] = f"model '{c.model}' not found on Cashkr"
        return r
    await page.goto(url, wait_until="domcontentloaded")
    await page.wait_for_timeout(1200)

    if c.storage_gb:
        size = f"{c.storage_gb // 1024}\\s*TB" if c.storage_gb >= 1024 else f"{c.storage_gb}\\s*GB"
        # variant buttons read like "4 GB/128 GB"
        variant = page.get_by_text(re.compile(rf"(^|/)\s*{size}\s*$", re.I)).first
        if await variant.count():
            await variant.click()
            try:
                await page.wait_for_function("document.body.innerText.match(/You get up to/i)", timeout=10000)
            except Exception:
                pass
        else:
            r["notes"].append("storage variant not listed; using model page")

    text = await body_text(page)
    up_to = find_price(text, r"You get up to") or find_price(text, r"for\s+up to")
    r["url"] = page.url
    if not up_to:
        r["error"] = "couldn't read the 'up to' price"
        return r
    r["price"] = up_to
    r["estimate"], r["factors"] = pricing.estimate_from_up_to(up_to, c)
    r["ok"] = True
    r["notes"].append("Quote is locked for 7 days once you book; exact figure needs login")
    return r
