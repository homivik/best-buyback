"""One shared headless browser. Uses your installed Google Chrome if present."""
from __future__ import annotations

import asyncio
import os

from playwright.async_api import Browser, async_playwright

_pw = None
_browser: Browser | None = None
_lock: asyncio.Lock | None = None  # created lazily: on Python 3.9 a Lock binds to the loop current at creation

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36")


async def browser() -> Browser:
    global _pw, _browser, _lock
    if _lock is None:
        _lock = asyncio.Lock()
    async with _lock:
        if _browser and _browser.is_connected():
            return _browser
        _pw = await async_playwright().start()
        headless = os.environ.get("BBB_HEADFUL") != "1"
        # --disable-dev-shm-usage: containers give /dev/shm only 64 MB, which crashes Chrome tabs
        args = ["--disable-dev-shm-usage"]
        try:
            _browser = await _pw.chromium.launch(channel="chrome", headless=headless, args=args)
        except Exception:  # no Google Chrome (e.g. the Docker image): use Playwright's Chromium
            _browser = await _pw.chromium.launch(headless=headless, args=args)
        return _browser


HEAVY = {"image", "media", "font"}


async def _skip_heavy(route):
    if route.request.resource_type in HEAVY:
        await route.abort()
    else:
        await route.continue_()


async def new_page():
    b = await browser()
    ctx = await b.new_context(user_agent=UA, locale="en-IN", viewport={"width": 1366, "height": 900},
                              timezone_id="Asia/Kolkata")
    if os.environ.get("BBB_LIGHT", "1") == "1":  # skip what we never read: faster on small servers
        await ctx.route("**/*", _skip_heavy)
    page = await ctx.new_page()
    page.set_default_timeout(int(os.environ.get("BBB_PAGE_TIMEOUT_MS", "20000")))
    return ctx, page


async def close() -> None:
    global _pw, _browser, _lock
    if _browser:
        await _browser.close()
    if _pw:
        await _pw.stop()
    _pw = _browser = _lock = None
