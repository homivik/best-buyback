"""XtraCover: public 'Get Upto ₹N' for a model+storage variant.

Model and variant tiles are JS clicks, not links, so we click by visible text.
We stop before 'Get Exact Value', which starts their questionnaire and sign-in.
"""
from __future__ import annotations

import re

from .. import matching
from ..condition import Condition
from .common import body_text, find_price, leaf_texts, result, storage_re, up_to_result

SITE, LABEL = "xtracover", "XtraCover"
BASE = "https://www.xtracover.com/sell/mobiles"


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="up_to")
    await page.goto(f"{BASE}/{c.brand}", wait_until="domcontentloaded")
    await page.wait_for_timeout(2500)
    hit = matching.best(c.model, await leaf_texts(page))
    if not hit:
        box = page.locator("#txtBaseModelSearch").first
        if await box.count():
            await box.press_sequentially(matching.core(c.model), delay=40)
            await page.wait_for_timeout(2000)
            hit = matching.best(c.model, await leaf_texts(page))
    if not hit:
        r["error"] = f"model '{c.model}' not found on XtraCover"
        return r

    await page.get_by_text(hit["text"], exact=True).first.click()
    await page.wait_for_timeout(2500)
    if c.storage_gb:
        variant = page.get_by_text(re.compile(rf"(^|/)\s*{storage_re(c.storage_gb)}\s*$", re.I)).first
        if not await variant.count():
            r["notes"].append(f"{c.storage_gb} GB variant not listed; used the first one")
            variant = page.get_by_text(re.compile(r"(^|/)\s*\d+\s*(GB|TB)\s*$", re.I)).first
    else:
        variant = page.get_by_text(re.compile(r"(^|/)\s*\d+\s*(GB|TB)\s*$", re.I)).first
    if await variant.count():
        await variant.click()
        try:
            await page.wait_for_function("/Get\\s*Up\\s*to\\s*₹/i.test(document.body.innerText)", timeout=10000)
        except Exception:
            pass
    text = await body_text(page)
    r["url"] = page.url
    up_to = find_price(text, r"Get\s*Up\s*to")
    r["notes"].append("Delhi-based; exact value needs their questionnaire and sign-in")
    return up_to_result(r, up_to, c)
