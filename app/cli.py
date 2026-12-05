"""Command line: python -m app.cli "iphone 13 128gb, 1 year old, minor scratches, battery 86%" """
from __future__ import annotations

import asyncio
import json
import sys

from . import browser, engine
from .condition import parse_text


async def main(text: str, as_json: bool) -> None:
    c, source = parse_text(text)
    print(f"Parsed ({source}): {c.label} | grade {c.grade} | age {c.age} | screen {c.screen} | "
          f"faults {c.faults or 'none'} | battery {c.battery_health} | box {c.has_box} bill {c.has_bill}\n")
    try:
        out = await engine.compare(c)
    finally:
        await browser.close()
    if as_json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return
    for q in out["quotes"]:
        if q.get("ok"):
            kind = "exact" if q["kind"] == "exact" else f"est. from up-to ₹{q['price']:,}"
            val = q["price"] if q["kind"] == "exact" else q["estimate"]
            print(f"  {q['label']:<14} ₹{val:>8,}  ({kind})  expected ₹{q['expected']:,}  [{q.get('seconds','c')}s]")
        else:
            print(f"  {q['label']:<14} –  {q.get('error')}")
    if out.get("recommendation"):
        print("\n→ " + out["recommendation"]["text"])


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    asyncio.run(main(" ".join(args) or "iphone 13 128gb one year old minor scratches battery 86%", "--json" in sys.argv))
