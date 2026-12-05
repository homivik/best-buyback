"""Fuzzy matching of model names against the links/options each site shows."""
from __future__ import annotations

import re

# Words that make a different phone if they appear on one side only.
VARIANT_WORDS = {"pro", "max", "mini", "plus", "ultra", "lite", "fe", "neo", "prime",
                 "fold", "flip", "edge", "air", "promax", "r", "t", "s", "a", "e", "c"}
NOISE = {"sell", "used", "old", "buy", "mobile", "phone", "online", "apple", "samsung",
         "the", "new", "refurbished", "5g", "4g", "gb", "tb", "ram", "rom", "storage"}


def tokens(s: str) -> list[str]:
    s = s.lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"\bi\s+phone\b", "iphone", s)
    s = re.sub(r"\b\d+\s*(gb)?\s*/\s*\d+\s*(gb|tb)?\b", " ", s)   # "8/256GB", "4 GB/128 GB"
    s = re.sub(r"\b\d+\s*(gb|tb)\b", " ", s)
    s = re.sub(r"\b\d+\s*(months?|days?|years?|yrs?|%|percent|mah|mp|hz|w)\b", " ", s)
    s = re.sub(r"\b[45]g\b", " ", s)
    s = s.replace("+", " plus ")
    toks = re.findall(r"[a-z]+|\d+", s)
    return [t for t in toks if t not in NOISE]


def score(query: str, candidate: str) -> float | None:
    """Higher is better; None means 'not this model'."""
    q, c = tokens(query), tokens(candidate)
    if not q or not c:
        return None
    qs, cs = set(q), set(c)
    if not qs <= cs:
        return None
    extra = cs - qs
    if extra & VARIANT_WORDS:
        return None
    if any(t.isdigit() for t in extra):
        return None
    return 10 - len(extra)


def score_loose(query: str, title: str) -> float | None:
    """For free-text listing titles: the model name must appear as a run of words,
    not followed by a variant word or another number (so '13' != '13 Pro', '13 mini')."""
    q, t = tokens(query), tokens(title)
    if not q:
        return None
    for i in range(len(t) - len(q) + 1):
        if t[i:i + len(q)] == q:
            nxt = t[i + len(q)] if i + len(q) < len(t) else ""
            if nxt in VARIANT_WORDS - {"a", "e", "s", "t", "c", "r"} or (nxt.isdigit() and int(nxt) < 30):
                return None
            return 1.0
    return None


def best(query: str, candidates: list[dict], key: str = "text") -> dict | None:
    scored = [(score(query, c.get(key, "")), c) for c in candidates]
    scored = [(s, c) for s, c in scored if s is not None]
    if not scored:
        return None
    scored.sort(key=lambda x: -x[0])
    return scored[0][1]


BRAND_WORDS = {"samsung", "galaxy", "apple", "oneplus", "one", "plus", "google", "xiaomi", "redmi",
               "realme", "vivo", "oppo", "motorola", "moto", "nothing", "iqoo", "poco", "mi"}


def core(model: str) -> str:
    """Short search text a site's own search box will match: 'Galaxy S23 FE' -> 'S23 FE',
    'iPhone 13' -> 'iPhone 13', 'Redmi Note 12 Pro' -> 'Note 12 Pro'."""
    words = model.split()
    if words and words[0].lower() == "iphone":
        return model
    kept = [w for w in words if w.lower() not in BRAND_WORDS or w.lower() == "plus" and words.index(w) > 1]
    return " ".join(kept) or model


def storage_in(text: str) -> set[int]:
    out = set()
    for n, u in re.findall(r"(\d+)\s*(gb|tb)", text.lower()):
        out.add(int(n) * (1024 if u == "tb" else 1))
    return out
