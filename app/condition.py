"""Device + condition schema, and a parser that turns a spoken description into it.

The parser is rule-based so the app works with no API key. If ANTHROPIC_API_KEY is
set, parse_text() asks Claude first and falls back to the rules on any error.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field

AGE_BUCKETS = ["lt3m", "3to6m", "6to11m", "gt11m"]
BODY_LEVELS = ["flawless", "minor", "visible", "heavy"]
SCREEN_LEVELS = ["flawless", "minor_scratches", "heavy_scratches", "cracked", "spots_lines", "not_working"]
FAULTS = [
    "front_camera", "back_camera", "speaker", "mic", "charging_port", "buttons",
    "face_touch_id", "wifi_bluetooth", "network", "battery_issue", "overheating",
]

BRANDS = {
    "iphone": "apple", "apple": "apple", "samsung": "samsung", "galaxy": "samsung",
    "oneplus": "oneplus", "one plus": "oneplus", "pixel": "google", "google": "google",
    "redmi": "xiaomi", "xiaomi": "xiaomi", "mi": "xiaomi", "poco": "xiaomi",
    "realme": "realme", "vivo": "vivo", "oppo": "oppo", "motorola": "motorola",
    "moto": "motorola", "nothing": "nothing", "iqoo": "iqoo",
}


@dataclass
class Condition:
    brand: str = ""            # apple, samsung, ...
    model: str = ""            # "iPhone 13", "Galaxy S23"
    storage_gb: int | None = None
    age: str = "gt11m"         # one of AGE_BUCKETS
    powers_on: bool = True
    body: str = "minor"        # one of BODY_LEVELS
    screen: str = "flawless"   # one of SCREEN_LEVELS
    screen_replaced: bool = False
    battery_health: int | None = None
    faults: list[str] = field(default_factory=list)
    has_box: bool = False
    has_bill: bool = False
    has_charger: bool = False
    transcript: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Condition":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    @property
    def fully_working(self) -> bool:
        return (self.powers_on and not self.faults and not self.screen_replaced
                and self.screen in ("flawless", "minor_scratches"))

    @property
    def grade(self) -> str:
        """Cosmetic grade on Sahivalue's scale: like_new / superb / very_good / good."""
        # screen damage (cracks, lines) is priced separately, so only scratches count here
        worst = max(BODY_LEVELS.index(self.body),
                    {"minor_scratches": 1, "heavy_scratches": 3}.get(self.screen, 0))
        grade = ["like_new", "superb", "very_good", "good"][worst]
        if grade == "like_new" and self.age == "gt11m":
            grade = "superb"  # Sahivalue refuses "Like New" for phones older than 11 months
        return grade

    @property
    def label(self) -> str:
        s = f" {self.storage_gb}GB" if self.storage_gb else ""
        return f"{self.model}{s}".strip()


# ---------------------------------------------------------------- rule parser

_FAIL = r"(?:not working|isn'?t working|doesn'?t work|don'?t work|broken|faulty|dead|issue|issues|problem|damaged|blurry|blur|weak|not charging|loose|stopped working)"
_FAULT_PARTS = {
    "front_camera": r"front cam(?:era)?|selfie cam(?:era)?",
    "back_camera": r"back cam(?:era)?|rear cam(?:era)?|main cam(?:era)?",
    "speaker": r"speakers?|sound|earpiece",
    "mic": r"mic(?:rophone)?",
    "charging_port": r"charging port|charging|charger port|port",
    "buttons": r"buttons?|power button|volume button",
    "face_touch_id": r"face ?id|touch ?id|fingerprint",
    "wifi_bluetooth": r"wi-?fi|bluetooth",
    "network": r"network|sim|signal|calls?",
    "battery_issue": r"battery",
}


def _has(text: str, pattern: str) -> bool:
    return re.search(pattern, text) is not None


def _parse_device(t: str) -> tuple[str, str, int | None]:
    storage = None
    sizes = [(int(n), u) for n, u in re.findall(r"(\d+)\s*(gb|tb|gig)", t)]
    if sizes:
        gb = [n * 1024 if u == "tb" else n for n, u in sizes]
        storage = max(gb)
    else:
        m = re.search(r"\b(64|128|256|512)\b", t)
        if m:
            storage = int(m.group(1))

    brand, model = "", ""
    keys = sorted(BRANDS, key=len, reverse=True)
    m = re.search(r"\b(" + "|".join(re.escape(k) for k in keys) + r")\b", t)
    if m:
        brand = BRANDS[m.group(1)]
        rest = t[m.start():]
        rest = re.split(r",|\.|;|\bwith\b|\band\b|\bit'?s\b|\bis\b|\bhas\b|\bwhich\b|\bthat\b|\d+\s*(?:gb|tb)|\bbought\b|\bused\b|\bin\b|\bcondition\b|\b(?:cracked|broken|screen|display|battery|box|bill|scratch\w*|minor|light|old|about|around|year|years|months?)\b", rest)[0]
        words = rest.split()[:5]
        model = " ".join(words).strip()
        model = re.sub(r"\biphone\b", "iPhone", model)
        model = re.sub(r"\bgalaxy\b", "Galaxy", model)
        model = " ".join(w if w.startswith(("iPhone", "Galaxy")) else
                         (w.upper() if re.fullmatch(r"[a-z]\d+\w*", w) else w.capitalize())
                         for w in model.split())
        model = model.replace("IPhone", "iPhone").replace("Oneplus", "OnePlus").replace("Iqoo", "iQOO")
        model = re.sub(r"\b(\d+)([a-z]{1,2})\b", lambda m: m.group(1) + m.group(2).upper(), model)
    return brand, model, storage


def _parse_age(t: str) -> str | None:
    months = None
    if m := re.search(r"(\d+(?:\.\d+)?)\s*(year|yr)s?", t):
        months = float(m.group(1)) * 12
    elif m := re.search(r"(\d+)\s*months?", t):
        months = int(m.group(1))
    elif _has(t, r"(a|one) year|last year"):
        months = 12
    elif _has(t, r"(a|one) month|few weeks|last month|brand new|sealed"):
        months = 1
    elif _has(t, r"two years|couple of years"):
        months = 24
    if months is None:
        return None
    if months < 3:
        return "lt3m"
    if months < 6:
        return "3to6m"
    if months < 11:
        return "6to11m"
    return "gt11m"


def _neg(t: str, thing: str) -> bool:
    return _has(t, rf"(?:no|without|don'?t have|dont have|missing|lost|not have|no original)\s+(?:the\s+|any\s+|original\s+)*(?:{thing})")


def parse_rules(text: str) -> Condition:
    t = " " + text.lower().replace("’", "'") + " "
    c = Condition(transcript=text)
    c.brand, c.model, c.storage_gb = _parse_device(t)
    c.age = _parse_age(t) or "gt11m"

    if _has(t, r"not (?:turning|switching) on|doesn'?t (?:turn|switch) on|won'?t (?:turn|switch) on|\bdead phone\b|phone is dead|completely dead"):
        c.powers_on = False

    # body
    if _has(t, r"no scratch|flawless|mint|like new|brand new|perfect condition|zero scratch|no marks|no dents"):
        c.body = "flawless"
    if _has(t, r"(minor|small|light|tiny|few|hairline|slight)\s+(scratch|scuff|mark)"):
        c.body = "minor"
    elif _has(t, r"scratches|scuffs|scratched|marks on"):
        c.body = "visible"
    if _has(t, r"(heavy|lot of|lots of|many|deep|bad)\s+(scratch|scuff|dent)|\bdent|back glass (?:is )?(?:broken|cracked)|bent"):
        c.body = "heavy"

    # screen
    scr = r"(?:screen|display|front glass)"
    near = r"(?:\s+(?!but\b|and\b|though\b)[\w']+){0,4}?\s+"   # a few words, not across "but"/"and"
    crack = r"(?:crack|cracks|cracked|broken|shattered|chipped|chip)"
    t_back = t
    t = re.sub(r"back (?:glass|panel|cover|side)[^,.;]*", " ", t)  # back-glass damage is body damage
    if t != t_back and _has(t_back, r"back (?:glass|panel)\s+(?:is\s+)?(?:cracked|broken|shattered)"):
        c.body = "heavy"
    no_crack = _has(t, r"no (?:cracks?|chips?)|not cracked|without (?:any )?cracks?|(?:screen|display) is (?:fine|perfect|ok|okay|good)")
    if not no_crack and (_has(t, rf"{scr}{near}{crack}\b") or _has(t, rf"\b{crack}{near}{scr}")):
        c.screen = "cracked"
    elif _has(t, rf"(?:lines?|dots?|spots?|patch|shadow|burn.?in|green line|pink line)\s+(?:on|in)\s+(?:the\s+)?{scr}|{scr}\s+(?:has\s+)?(?:lines?|dots?|spots?|patch|shadow|burn)"):
        c.screen = "spots_lines"
    elif _has(t, rf"(?:{scr}|touch)\s+(?:is\s+)?(?:not working|doesn'?t work|unresponsive|dead)"):
        c.screen = "not_working"
    elif _has(t, rf"(?:heavy|lots of|deep|many)\s+scratch\w*\s+on\s+(?:the\s+)?{scr}"):
        c.screen = "heavy_scratches"
    elif _has(t, rf"(?:minor|small|light|few|hairline)\s+scratch\w*\s+on\s+(?:the\s+)?{scr}|{scr}\s+has\s+(?:minor|small|light)\s+scratch"):
        c.screen = "minor_scratches"
    if _has(t, rf"{scr}\s+(?:was\s+|has been\s+|is\s+)?(?:replaced|changed)|(?:replaced|changed|new)\s+(?:the\s+)?{scr}|duplicate {scr}|non.?original {scr}"):
        c.screen_replaced = True

    t = t_back

    # battery health
    if m := re.search(r"battery(?:\s+health)?\s*(?:is|at|of|:)?\s*(\d{2,3})\s*(?:%|percent)", t) or \
            re.search(r"(\d{2,3})\s*(?:%|percent)\s*(?:battery|bh|health)", t):
        bh = int(m.group(1))
        if 40 <= bh <= 100:
            c.battery_health = bh

    # faults
    for fault, part in _FAULT_PARTS.items():
        if _has(t, rf"(?:{part})\s+(?:\w+\s+){{0,3}}{_FAIL}") or _has(t, rf"{_FAIL}\s+(?:\w+\s+){{0,1}}(?:{part})"):
            if fault == "battery_issue" and c.battery_health:
                continue
            c.faults.append(fault)
    if _has(t, r"overheat|heats up|gets hot|heating"):
        c.faults.append("overheating")
    if _has(t, r"everything works|all working|fully working|works perfectly|no issues|no problems|working perfectly"):
        c.faults = [f for f in c.faults if f == "overheating"]

    # accessories
    c.has_box = _has(t, r"\bbox\b") and not _neg(t, r"box")
    c.has_bill = _has(t, r"\bbill\b|invoice|receipt") and not _neg(t, r"bill|invoice|receipt")
    c.has_charger = _has(t, r"charger|cable") and not _neg(t, r"charger|cable")
    return c


# ---------------------------------------------------------------- optional LLM parser

_LLM_PROMPT = """Turn this spoken description of a used gadget into JSON. Use only these keys:
brand (apple|samsung|oneplus|google|xiaomi|realme|vivo|oppo|motorola|nothing|iqoo),
model (marketing name without brand prefix for iPhones, e.g. "iPhone 13", "Galaxy S23 FE", "OnePlus 11R"),
storage_gb (int or null), age (lt3m|3to6m|6to11m|gt11m), powers_on (bool),
body (flawless|minor|visible|heavy), screen (flawless|minor_scratches|heavy_scratches|cracked|spots_lines|not_working),
screen_replaced (bool), battery_health (int or null),
faults (list from: front_camera, back_camera, speaker, mic, charging_port, buttons, face_touch_id, wifi_bluetooth, network, battery_issue, overheating),
has_box, has_bill, has_charger (bools).
If something isn't said, use: age gt11m, body minor, screen flawless, faults [], accessories false.
Reply with the JSON object only.

Description: """


def parse_llm(text: str) -> Condition | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    try:
        import httpx
        r = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": os.environ.get("BBB_MODEL", "claude-haiku-5-5"), "max_tokens": 500,
                  "messages": [{"role": "user", "content": _LLM_PROMPT + text}]},
            timeout=20,
        )
        r.raise_for_status()
        raw = r.json()["content"][0]["text"]
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        c = Condition.from_dict(data)
        c.transcript = text
        return c
    except Exception:
        return None


def parse_text(text: str) -> tuple[Condition, str]:
    c = parse_llm(text)
    if c is not None:
        return c, "llm"
    return parse_rules(text), "rules"
