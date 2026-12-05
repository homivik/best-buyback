"""RecycleDevice: public 'SELL & GET UPTO ₹N' for a model+storage variant.

Model page lists variants ('4GB / 128GB'); picking one points the NEXT link at the
variant page (…/apple/apple-iphone-13-4gb-128gb), which shows the top price.
"""
from __future__ import annotations

import re

from .. import matching
from ..condition import Condition
from .common import anchors, body_text, find_price, result, storage_re, sub_brand, up_to_result

SITE, LABEL = "recycledevice", "RecycleDevice"
BASE = "https://www.recycledevice.com/sell-mobile"


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="up_to")
    b = sub_brand(c)
    await page.goto(f"{BASE}/{b}", wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    models = [a for a in await anchors(page, f"/sell-mobile/{b}/") if a["href"].rstrip("/").count("/") == 5]
    hit = matching.best(c.model, models)
    if not hit:
        r["error"] = f"model '{c.model}' not found on RecycleDevice"
        return r

    await page.goto(hit["href"], wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    variant = None
    if c.storage_gb:
        variant = page.locator(".card-title", has_text=re.compile(rf"/\s*{storage_re(c.storage_gb)}\s*$", re.I)).first
        if not await variant.count():
            r["notes"].append(f"{c.storage_gb} GB variant not listed; used the first one")
            variant = None
    if variant is None:
        variant = page.locator(".card-title", has_text=re.compile(r"\d+\s*GB\s*/\s*\d+\s*(GB|TB)\s*$", re.I)).first
    if await variant.count():
        await variant.click()
        await page.wait_for_timeout(800)
    nxt = await page.evaluate("(document.querySelector('#nav_link') || {}).href || ''")
    if nxt and nxt.rstrip("/") != hit["href"].rstrip("/"):
        await page.goto(nxt, wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
    text = await body_text(page)
    r["url"] = page.url
    up_to = find_price(text, r"SELL\s*&\s*GET\s+UP\s*TO")
    r["notes"].append("Noida-based; quote from their pricing engine after condition questions, paid on the spot")
    return up_to_result(r, up_to, c)
