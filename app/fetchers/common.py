from __future__ import annotations

import re

RUPEE = r"₹\s*([\d,]+)"


def money(s: str | None) -> int | None:
    if not s:
        return None
    digits = re.sub(r"[^\d]", "", s)
    return int(digits) if digits else None


def find_price(text: str, label_regex: str) -> int | None:
    m = re.search(label_regex + r"\s*" + RUPEE, text, re.I | re.S)
    return money(m.group(1)) if m else None


async def anchors(page, href_contains: str) -> list[dict]:
    return await page.evaluate(
        """(needle) => [...document.querySelectorAll('a[href]')]
            .filter(a => a.href.includes(needle))
            .map(a => ({href: a.href.split('?')[0].split('#')[0],
                        text: (a.innerText || a.getAttribute('title') || a.getAttribute('aria-label') || '').trim()}))
            .filter(a => a.text)""",
        href_contains,
    )


async def body_text(page) -> str:
    # a click may have started a navigation: wait for the new page instead of reading an empty one
    for _ in range(3):
        try:
            await page.wait_for_load_state("domcontentloaded")
            return await page.evaluate("document.body ? document.body.innerText : ''") or ""
        except Exception:  # context destroyed mid-navigation
            await page.wait_for_timeout(1000)
    return ""


def result(site: str, label: str, **kw) -> dict:
    base = {"site": site, "label": label, "kind": None, "price": None, "estimate": None,
            "expected": None, "url": None, "notes": [], "ok": False, "error": None}
    base.update(kw)
    return base


def find_number(text: str, label_regex: str) -> int | None:
    """Like find_price, but the ₹ sign is optional (some sites print the bare number)."""
    m = re.search(label_regex + r"\s*(?:₹|Rs\.?|INR)?\s*([\d,]{3,})", text, re.I | re.S)
    return money(m.group(1)) if m else None


def storage_re(gb: int) -> str:
    """Regex fragment for a storage size as sites print it: '128 GB', '128GB', '1 TB'."""
    return rf"{gb // 1024}\s*TB" if gb >= 1024 else rf"{gb}\s*GB"


def sub_brand(c) -> str:
    """Sites split Xiaomi into Redmi / Poco / Mi; everything else is the brand itself."""
    if c.brand != "xiaomi":
        return c.brand
    first = (c.model.split() or [""])[0].lower()
    return first if first in ("redmi", "poco") else "xiaomi"


async def leaf_texts(page, max_len: int = 60) -> list[dict]:
    """Visible elements whose own text is short: model tiles on sites that use JS clicks, not links."""
    return await page.evaluate(
        """(n) => [...document.querySelectorAll('body *')]
            .filter(e => e.offsetParent !== null && e.children.length === 0)
            .map(e => ({text: (e.innerText || '').trim()}))
            .filter(e => e.text && e.text.length <= n)""",
        max_len,
    )


def up_to_result(r: dict, up_to: int | None, c, missing: str = "couldn't read the 'up to' price") -> dict:
    from .. import pricing
    if not up_to:
        r["error"] = missing
        return r
    r["price"] = up_to
    r["estimate"], r["factors"] = pricing.estimate_from_up_to(up_to, c)
    r["ok"] = True
    return r
