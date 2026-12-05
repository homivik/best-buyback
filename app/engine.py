"""Runs all fetchers in parallel, caches, and ranks."""
from __future__ import annotations

import asyncio
import copy
import json
import time

from . import browser, cache, pricing
from .condition import Condition
from .fetchers import ALL

TIMEOUT = 60
PARALLEL = 5  # pages open at once; all nine at once makes slow sites time out
_sem: asyncio.Semaphore | None = None


def _key(mod, c: Condition) -> str:
    base = f"{mod.SITE}|{c.brand}|{c.model.lower()}|{c.storage_gb}"
    if mod.SITE == "sahivalue":  # exact quote depends on condition
        base += "|" + json.dumps([c.grade, c.age, c.has_box, c.has_bill, c.has_charger, c.fully_working])
    return base


async def _run(mod, c: Condition) -> dict:
    key = _key(mod, c)
    hit = cache.get(key)
    if hit:
        r = copy.deepcopy(hit)
        if r.get("kind") == "up_to" and r.get("price"):
            r["estimate"], r["factors"] = pricing.estimate_from_up_to(r["price"], c)
        r["cached"] = True
        return r

    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(PARALLEL)
    async with _sem:
        t0 = time.time()
        ctx, page = await browser.new_page()
        try:
            r = await asyncio.wait_for(mod.fetch(page, c), timeout=TIMEOUT)
        except asyncio.TimeoutError:
            r = {"site": mod.SITE, "label": mod.LABEL, "ok": False, "error": "timed out", "notes": []}
        except Exception as e:  # keep one broken site from sinking the rest
            r = {"site": mod.SITE, "label": mod.LABEL, "ok": False, "error": f"{type(e).__name__}: {e}"[:200], "notes": []}
        finally:
            await ctx.close()
        r["seconds"] = round(time.time() - t0, 1)
    if r.get("ok"):
        cache.put(key, r)
    return r


async def compare(c: Condition) -> dict:
    results = await asyncio.gather(*[_run(m, c) for m in ALL])
    ranked = pricing.rank(list(results), c)
    return {"device": c.label, "grade": c.grade, "condition": c.to_dict(),
            "quotes": ranked["ranked"], "recommendation": ranked["recommendation"]}


async def compare_stream(c: Condition):
    """Yields each site's result as it finishes, then the ranked summary."""
    tasks = [asyncio.ensure_future(_run(m, c)) for m in ALL]
    results = []
    try:
        for fut in asyncio.as_completed(tasks):
            r = await fut
            results.append(r)
            yield {"type": "site", "result": r}
    finally:
        for t in tasks:
            t.cancel()
    ranked = pricing.rank(results, c)
    yield {"type": "done", "device": c.label, "grade": c.grade,
           "quotes": ranked["ranked"], "recommendation": ranked["recommendation"]}


def sites() -> list[dict]:
    return [{"site": m.SITE, "label": m.LABEL} for m in ALL]
