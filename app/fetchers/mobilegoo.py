"""Mobilegoo: base price of a model+storage variant from their public item data.

The variant page loads item data (incl. its base 'price') from their API; that's the
figure a flawless phone starts from. The condition calculator asks for a phone number
before showing the final number, so we stop at the base price and estimate from it.
"""
from __future__ import annotations

import re

from .. import matching
from ..condition import Condition
from .common import anchors, result, storage_re, sub_brand, up_to_result

SITE, LABEL = "mobilegoo", "Mobilegoo"
BASE = "https://www.mobilegoo.in/sell/mobile"


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="up_to")
    items: dict[str, int] = {}

    async def on_response(resp):
        if "apig.mobilegoo.in" not in resp.url:
            return
        try:
            data = (await resp.json()).get("data") or {}
        except Exception:
            return
        item = data.get("item") or {}
        if item.get("slug") and item.get("price"):
            items[item["slug"]] = int(item["price"])

    page.on("response", on_response)
    b = sub_brand(c)
    await page.goto(f"{BASE}/{b}", wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)
    hit = matching.best(c.model, await anchors(page, "/sell/mobile/item/"))
    if not hit:
        r["error"] = f"model '{c.model}' not found on Mobilegoo"
        return r

    await page.goto(hit["href"], wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    pat = storage_re(c.storage_gb) if c.storage_gb else r"\d+\s*(GB|TB)"
    variant = page.get_by_text(re.compile(rf"(^|/)\s*{pat}\s*$", re.I)).first
    if c.storage_gb and not await variant.count():
        r["notes"].append(f"{c.storage_gb} GB variant not listed; used the first one")
        variant = page.get_by_text(re.compile(r"(^|/)\s*\d+\s*(GB|TB)\s*$", re.I)).first
    if await variant.count():
        await variant.click()
        await page.wait_for_timeout(2000)
    slug = page.url.rstrip("/").rsplit("/", 1)[-1]
    if slug not in items:
        # the calculator page is what loads the item's price; opening it sends nothing
        btn = page.get_by_text("Find Assured Selling Price").first
        if await btn.count():
            await btn.click()
            await page.wait_for_timeout(3000)
    r["url"] = f"{BASE}/item/{slug}"
    up_to = items.get(slug) or (list(items.values())[-1] if items else None)
    r["notes"].append("Bengaluru pickup; final quote needs a phone number in their calculator")
    return up_to_result(r, up_to, c, missing="couldn't read the base price")
