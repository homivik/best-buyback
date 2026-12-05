"""Local web server: http://localhost:8790"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
import json

from fastapi.responses import FileResponse, StreamingResponse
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


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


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
