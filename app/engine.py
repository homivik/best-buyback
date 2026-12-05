"""Runs all fetchers in parallel, caches, and ranks."""
from __future__ import annotations

import asyncio
import copy
import json
import os
import time

from . import browser, cache, pricing
from .condition import Condition
from .fetchers import ALL

TIMEOUT = int(os.environ.get("BBB_SITE_TIMEOUT", "60"))  # seconds per site
PARALLEL = int(os.environ.get("BBB_PARALLEL", "5"))  # pages open at once; all nine makes slow sites time out
_sem: asyncio.Semaphore | None = None


def _key(mod, c: Condition) -> str:
    base = f"{mod.SITE}|{c.brand}|{c.model.lower()}|{c.storage_gb}"
    if mod.SITE == "sahivalue":  # exact quote depends on condition
        base += "|" + json.dumps([c.grade, c.age, c.has_box, c.has_bill, c.has_charger, c.fully_working])
    return base


def _fail(mod, error: str) -> dict:
    return {"site": mod.SITE, "label": mod.LABEL, "ok": False, "error": error, "notes": []}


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
        ctx = None
        try:
            ctx, page = await browser.new_page()
            r = await asyncio.wait_for(mod.fetch(page, c), timeout=TIMEOUT)
        except asyncio.TimeoutError:
            r = _fail(mod, "timed out")
        except Exception as e:  # keep one broken site (or a crashed browser) from sinking the rest
            r = _fail(mod, f"{type(e).__name__}: {e}"[:200])
        finally:
            if ctx is not None:
                try:
                    await ctx.close()
                except Exception:
                    pass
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
            try:
                r = await fut
            except Exception as e:  # never let one site end the stream without a summary
                r = {"site": "?", "label": "?", "ok": False, "error": f"{type(e).__name__}: {e}"[:200], "notes": []}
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
