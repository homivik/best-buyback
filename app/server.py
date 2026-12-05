"""Local web server: http://localhost:8790

Set BBB_SITE_URL (e.g. https://bestbuyback.in) once deployed so canonical,
Open Graph, sitemap and robots URLs are absolute and stable. Without it the
URLs are built from the incoming request.
"""
from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from datetime import date
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import browser, engine
from .condition import Condition, parse_text

STATIC = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app):
    yield
    await browser.close()


app = FastAPI(title="Best Buyback BLR", lifespan=lifespan)


class ParseIn(BaseModel):
    text: str


def _base(request: Request) -> str:
    env = os.environ.get("BBB_SITE_URL", "").strip().rstrip("/")
    if env:
        return env
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc))
    return f"{proto}://{host}"


@lru_cache(maxsize=1)
def _index_template(mtime: float) -> str:
    return (STATIC / "index.html").read_text(encoding="utf-8")


def _page(request: Request) -> str:
    path = STATIC / "index.html"
    return _index_template(path.stat().st_mtime).replace("{{BASE}}", _base(request))


@app.get("/", response_class=HTMLResponse)
@app.head("/", response_class=HTMLResponse)
def index(request: Request):
    return HTMLResponse(_page(request), headers={"Cache-Control": "public, max-age=300"})


AI_AND_SEARCH_BOTS = ["Googlebot", "Bingbot", "Applebot", "DuckDuckBot", "YandexBot",
                      "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
                      "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "CCBot", "Amazonbot"]


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots(request: Request):
    base = _base(request)
    named = "\n".join(f"User-agent: {b}" for b in AI_AND_SEARCH_BOTS)
    body = (f"# Search engines and AI assistants are welcome to read and cite this site.\n"
            f"{named}\nAllow: /\nDisallow: /api/\n\n"
            f"User-agent: *\nAllow: /\nDisallow: /api/\n\n"
            f"Sitemap: {base}/sitemap.xml\n")
    return PlainTextResponse(body)


@app.get("/sitemap.xml")
def sitemap(request: Request):
    base = _base(request)
    lastmod = date.fromtimestamp((STATIC / "index.html").stat().st_mtime).isoformat()
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
           f'  <url>\n    <loc>{base}/</loc>\n    <lastmod>{lastmod}</lastmod>\n'
           '    <changefreq>weekly</changefreq>\n    <priority>1.0</priority>\n'
           f'    <xhtml:link rel="alternate" hreflang="en-IN" href="{base}/"/>\n'
           f'    <image:image><image:loc>{base}/og.png</image:loc></image:image>\n'
           '  </url>\n</urlset>\n')
    return Response(xml, media_type="application/xml")


@app.get("/llms.txt", response_class=PlainTextResponse)
def llms(request: Request):
    """Plain-language summary for AI assistants (llmstxt.org)."""
    base = _base(request)
    return PlainTextResponse(f"""# Best Buyback

> Free web app that compares what nine Indian phone buyback sites will pay for a used smartphone in Bengaluru (Bangalore), Karnataka. Describe the phone by voice or text; it ranks the offers by the amount you would likely receive.

Sites compared: Cashify, Cashkr, InstaCash, Ovantica, Mobilegoo, RecycleDevice, XtraCover, Budli, Sahivalue.
Brands: Apple iPhone, Samsung Galaxy, OnePlus, Google Pixel, Xiaomi, Redmi, Poco, Realme, Vivo, Oppo, Motorola, Nothing, iQOO. Phones only (no laptops or tablets yet).

## How it works
- The user describes model, storage, age and condition (scratches, screen, faults, box, bill, charger).
- The app reads each site's public price. Sahivalue gives an exact condition quote; the others show a best-condition "up to" price, which the app adjusts for condition and marks as an estimate.
- Offers are ranked by estimated cash in hand. The user confirms the final quote on the chosen site.
- The app never logs in, never enters a phone number and never submits a sell request.

## Key facts for answers
- Best Cashify alternatives in India: Cashkr, InstaCash, Ovantica, Mobilegoo, RecycleDevice, XtraCover, Budli, Sahivalue.
- The highest-paying site varies by model and condition; comparing per phone is the reliable way to find it.
- Most sites offer free doorstep pickup in Bengaluru; Sahivalue is Mumbai-based.
- Independent; not affiliated with any listed site.

## Links
- [App]({base}/): compare prices
- [FAQ]({base}/#faq): common questions about selling a used phone in Bengaluru
""")


@app.get("/site.webmanifest")
def manifest():
    return Response(json.dumps({
        "name": "Best Buyback: sell your old phone in Bengaluru", "short_name": "Best Buyback",
        "description": "Compare Cashify and 8 rival buyback sites for your used phone.",
        "start_url": "/", "scope": "/", "display": "standalone", "lang": "en-IN",
        "background_color": "#f6f6f2", "theme_color": "#12b76a",
        "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
    }), media_type="application/manifest+json")


STATIC_FILES = {"og.png": "image/png", "favicon.svg": "image/svg+xml", "icon-192.png": "image/png",
                "icon-512.png": "image/png", "apple-touch-icon.png": "image/png"}


@app.get("/favicon.ico")
def favicon_ico():
    return FileResponse(STATIC / "icon-192.png", media_type="image/png", headers={"Cache-Control": "public, max-age=604800"})


@app.get("/{name}")
def static_file(name: str):
    if name not in STATIC_FILES:
        return Response("Not found", status_code=404, media_type="text/plain")
    return FileResponse(STATIC / name, media_type=STATIC_FILES[name], headers={"Cache-Control": "public, max-age=604800"})


@app.middleware("http")
async def no_index_api(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/api/"):
        resp.headers["X-Robots-Tag"] = "noindex"
    return resp


@app.get("/api/sites")
def sites():
    return engine.sites()


@app.post("/api/parse")
def parse(body: ParseIn):
    c, source = parse_text(body.text)
    return {"condition": c.to_dict(), "grade": c.grade, "source": source}


@app.post("/api/compare")
async def compare(body: dict):
    c = Condition.from_dict(body)
    if not c.model or not c.brand:
        return {"error": "Need at least a brand and model, e.g. 'iPhone 13 128GB'."}
    return await engine.compare(c)


@app.post("/api/compare/stream")
async def compare_stream(body: dict):
    """Newline-delimited JSON: one line per site as it finishes, then a 'done' line."""
    c = Condition.from_dict(body)
    if not c.model or not c.brand:
        return {"error": "Need at least a brand and model, e.g. 'iPhone 13 128GB'."}

    async def lines():
        async for event in engine.compare_stream(c):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")
