"""Sahivalue: an exact, condition-priced quote with no login.

The sell form is a Zoho Creator form embedded in an iframe. Filling it shows
"Your Sahivalue: Rs N" live. We fill the fields and read that number.

NEVER click the form's Submit button: that sends a real sell request with
contact details. This fetcher only fills fields and reads the live price.

Sahivalue only quotes fully working devices online; anything with a fault gets
"visit our store for a customized quote" (store is in Mumbai).
"""
from __future__ import annotations

import re

from ..condition import Condition
from .common import money, result

SITE, LABEL = "sahivalue", "Sahivalue"
URL = "https://www.sahivalue.com/sell"

GRADE_TEXT = {"like_new": "Like New", "superb": "Superb", "very_good": "Very Good", "good": "Good"}
AGE_TEXT = {"lt3m": "15 days - 3 months", "3to6m": "3 months - 6 months",
            "6to11m": "6 months - 11 months", "gt11m": "More than 11 months"}


async def _frame(page):
    for _ in range(40):
        for f in page.frames:
            if "zohopublic" in f.url and "Sahivalue_Sell" in f.url:
                return f
        await page.wait_for_timeout(250)
    return None


async def _click_text(frame, pattern: str) -> bool:
    loc = frame.get_by_text(re.compile(pattern, re.I)).first
    if await loc.count():
        await loc.click()
        await frame.page.wait_for_timeout(500)
        return True
    return False


async def _pick_model(frame, query: str, storage: int | None) -> str | None:
    """Use the 'OR Choose your Model directly' dropdown."""
    page = frame.page
    # native <select> variant
    for sel in await frame.locator("select").all():
        opts = await sel.evaluate("s => [...s.options].map(o => o.text)")
        hit = _best_option(opts, query, storage)
        if hit:
            await sel.select_option(label=hit)
            return hit
    # Zoho uses a Select2 picklist; the direct model picker is the field "Model_Direct"
    try:
        await frame.wait_for_selector(".select2-container.zc-Model_Direct", timeout=10000)
    except Exception:
        return None
    await frame.wait_for_timeout(1500)  # let the form's scripts finish wiring up
    box = frame.locator(".select2-container.zc-Model_Direct").first
    await box.locator(".select2-choice").first.click()
    await frame.wait_for_selector(".select2-drop-active", state="visible", timeout=8000)
    from .. import matching
    typed = matching.core(query)  # e.g. "S23"; storage is filtered after, since naming varies
    await page.keyboard.type(typed, delay=40)   # focus is already in the dropdown's search box
    try:
        await frame.wait_for_selector(".select2-drop-active li.select2-result-selectable", state="visible", timeout=8000)
    except Exception:
        pass
    await page.wait_for_timeout(500)
    opts = await frame.evaluate("""() => [...document.querySelectorAll('.select2-drop-active li.select2-result-selectable')]
        .filter(e => e.offsetParent !== null).map(e => e.innerText.trim()).filter(t => t && t.length < 80)""")
    hit = _best_option(opts, query, storage)
    if not hit:
        await page.keyboard.press("Escape")
        return None
    await frame.locator(".select2-drop-active li.select2-result-selectable", has_text=hit).first.click()
    await page.wait_for_timeout(2000)
    return hit


def _best_option(options: list[str], query: str, storage: int | None) -> str | None:
    from .. import matching
    cands = [{"text": o} for o in options]
    if storage:
        cands = [o for o in cands if storage in matching.storage_in(o["text"])] or []
    hit = matching.best(query, cands)
    return hit["text"] if hit else None


async def fetch(page, c: Condition) -> dict:
    r = result(SITE, LABEL, kind="exact", url=URL)
    if c.brand not in ("apple", "samsung", "google", "oneplus"):
        r["error"] = "Sahivalue mainly buys Apple and flagship phones"
        return r
    if not c.fully_working:
        r["error"] = "Sahivalue quotes only fully working devices online (others: store visit in Mumbai)"
        return r

    await page.goto(URL, wait_until="domcontentloaded")
    frame = await _frame(page)
    if not frame:
        r["error"] = "sell form didn't load"
        return r
    try:
        await frame.wait_for_selector("text=/Choose your Model/i", timeout=15000)
    except Exception:
        r["error"] = "sell form didn't load"
        return r

    picked = await _pick_model(frame, c.model, c.storage_gb)
    if not picked:
        r["error"] = f"'{c.label}' not in Sahivalue's model list"
        return r
    r["notes"].append(f"Matched '{picked}'")

    await _click_text(frame, r"^\s*100% Working")
    await _click_text(frame, rf"^\s*{GRADE_TEXT[c.grade]}\s*:")
    if c.has_charger:
        await _click_text(frame, r"^\s*Original Data Cable")
    if c.has_box:
        await _click_text(frame, r"^\s*Box with same IMEI")
    if c.has_bill:
        await _click_text(frame, r"^\s*Bill with GST")
    await _click_text(frame, rf"^\s*{re.escape(AGE_TEXT[c.age])}\s*$")

    # read the live price - do NOT submit
    price = None
    for _ in range(20):
        txt = await frame.evaluate("document.body.innerText")
        if re.search(r"visit our store", txt, re.I):
            r["error"] = "Sahivalue asks for a store visit for this device"
            return r
        m = re.search(r"Your\s+Sahivalue\s*:\s*Rs\.?\s*([\d,]+)", txt, re.I)
        if m:
            price = money(m.group(1))
            break
        await page.wait_for_timeout(500)
    if not price:
        r["error"] = "price didn't appear after filling the form"
        return r
    r["price"] = price
    r["ok"] = True
    r["notes"].append("Exact quote for your condition, no login needed. Mumbai-based: confirm Bengaluru pickup")
    return r
