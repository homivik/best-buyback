"""Turning raw site numbers into comparable figures, and ranking them.

Three kinds of number come back from the sites:
  exact   - the site priced this exact condition (Sahivalue)
  up_to   - the site's public best-condition price (everyone else);
            we estimate the condition-adjusted figure from it

Every factor here is a plain multiplier you can tune.
"""
from __future__ import annotations

from .condition import Condition

GRADE = {"like_new": 1.00, "superb": 0.93, "very_good": 0.82, "good": 0.70}
AGE = {"lt3m": 1.00, "3to6m": 0.98, "6to11m": 0.96, "gt11m": 0.93}
SCREEN = {"cracked": 0.60, "spots_lines": 0.55, "not_working": 0.45}
FAULT = {"face_touch_id": 0.75, "back_camera": 0.85, "front_camera": 0.90, "charging_port": 0.88,
         "speaker": 0.92, "mic": 0.92, "buttons": 0.93, "wifi_bluetooth": 0.88, "network": 0.80,
         "battery_issue": 0.92, "overheating": 0.90}

# How much of the quoted number tends to survive the doorstep check, per site.
# Your own judgement — tune freely. Shown in the UI as "expected".
RELIABILITY = {
    "cashify": 0.93,    # many reviews of re-quotes at pickup
    "cashkr": 0.98,     # quote locked before pickup
    "budli": 0.95,      # locked 7 days, but can be revised after inspection
    "sahivalue": 0.97,  # exact quote; Mumbai-based, confirm Bengaluru pickup
    "instacash": 0.94,  # final offer set by their app diagnostic
    "ovantica": 0.94,   # Bengaluru-based; exact value after questionnaire
    "mobilegoo": 0.93,  # base price; calculator deducts for condition
    "recycledevice": 0.93,
    "xtracover": 0.93,
}


def condition_factor(c: Condition) -> tuple[float, list[str]]:
    f, why = 1.0, []

    def apply(x: float, reason: str):
        nonlocal f
        if x != 1.0:
            f *= x
            why.append(f"{reason} ×{x:.2f}")

    if not c.powers_on:
        apply(0.15, "doesn't power on")
        return f, why
    apply(GRADE[c.grade], f"cosmetic grade {c.grade.replace('_', ' ')}")
    apply(AGE[c.age], "age")
    if c.screen in SCREEN:
        apply(SCREEN[c.screen], f"screen {c.screen.replace('_', ' ')}")
    if c.screen_replaced:
        apply(0.85, "screen replaced")
    for fault in c.faults:
        apply(FAULT.get(fault, 0.92), fault.replace("_", " "))
    if c.brand == "apple" and c.battery_health is not None and c.battery_health < 80:
        apply(0.92, f"battery {c.battery_health}%")
    if not c.has_box and not c.has_bill:
        apply(0.98, "no box or bill")
    return f, why


def estimate_from_up_to(up_to: int, c: Condition) -> tuple[int, list[str]]:
    f, why = condition_factor(c)
    return int(round(up_to * f / 50) * 50), why


def rank(quotes: list[dict], c: Condition) -> dict:
    """Fill in 'expected' per quote, sort, and write the recommendation."""
    for q in quotes:
        base = q.get("price") if q.get("kind") == "exact" else q.get("estimate")
        q["expected"] = int(round(base * RELIABILITY.get(q["site"], 0.95) / 50) * 50) if base else None
    ok = [q for q in quotes if q.get("expected")]
    ok.sort(key=lambda q: -q["expected"])
    rest = [q for q in quotes if not q.get("expected")]

    rec = None
    if ok:
        top = ok[0]
        rec = {"site": top["site"], "label": top["label"], "expected": top["expected"], "url": top.get("url"),
               "kind": top["kind"],
               "text": f"{top['label']} looks best: about ₹{top['expected']:,} in hand."}
        if len(ok) > 1:
            gap = top["expected"] - ok[1]["expected"]
            rec["text"] += f" That's ₹{gap:,} more than {ok[1]['label']}."
        if top["kind"] != "exact":
            rec["text"] += " It's an estimate from their public top price, so open their quote to confirm."
            exact = next((q for q in ok if q["kind"] == "exact"), None)
            if exact:
                rec["text"] += (f" The only confirmed number is {exact['label']}'s ₹{exact['price']:,}: "
                                f"estimates often come in lower once you answer the site's full questionnaire.")
    return {"ranked": ok + rest, "recommendation": rec}
