"""Tiny JSON-file cache so repeat lookups don't hit the sites again."""
from __future__ import annotations

import json
import time
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / ".cache.json"
TTL = 12 * 3600


def _load() -> dict:
    try:
        return json.loads(PATH.read_text())
    except Exception:
        return {}


def get(key: str):
    item = _load().get(key)
    if item and time.time() - item["t"] < TTL:
        return item["v"]
    return None


def put(key: str, value) -> None:
    data = _load()
    data[key] = {"t": time.time(), "v": value}
    PATH.write_text(json.dumps(data))
