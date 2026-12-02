"""Normalisation and comparison of company names and addresses.

Matching is deliberately conservative: only an exact match *after* documented
normalisation counts as a match. Anything merely "similar" is surfaced to a
human with its similarity score instead of being silently accepted.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

# Order matters: longest phrases first.
_SUFFIXES: list[tuple[str, str]] = [
    (r"\bPRIVATE LIMITED\b", "PVT LTD"),
    (r"\bPVT LIMITED\b", "PVT LTD"),
    (r"\bPRIVATE LTD\b", "PVT LTD"),
    (r"\bP LTD\b", "PVT LTD"),
    (r"\bPVT LTD\b", "PVT LTD"),
    (r"\bLIMITED LIABILITY PARTNERSHIP\b", "LLP"),
    (r"\bLIMITED\b", "LTD"),
]
_SUFFIX_FORMS = ("PVT LTD", "LTD", "LLP")
_PREFIXES = re.compile(r"^(M S|MESSRS|THE)\s+")


def _basic(text: str | None) -> str:
    t = (text or "").upper().replace("&", " AND ")
    t = re.sub(r"[^A-Z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def normalize_name(name: str | None) -> tuple[str, str | None]:
    """Return (core name, canonical legal suffix or None)."""
    t = _basic(name)
    t = _PREFIXES.sub("", t)
    for pattern, repl in _SUFFIXES:
        t = re.sub(pattern, repl, t)
    t = re.sub(r"\s+", " ", t).strip()
    for suffix in _SUFFIX_FORMS:
        if t.endswith(" " + suffix) or t == suffix:
            return t[: -len(suffix)].strip(), suffix
    return t, None


_COMPACT_SUFFIXES = [("PRIVATELIMITED", "PVTLTD"), ("PVTLIMITED", "PVTLTD"), ("PRIVATELTD", "PVTLTD"),
                     ("PVTLTD", "PVTLTD"), ("LIMITED", "LTD"), ("LTD", "LTD"), ("LLP", "LLP")]


def _compact_split(name: str | None) -> tuple[str, str | None]:
    t = _basic(name).replace(" ", "")
    for pre in ("MS", "MESSRS", "THE"):
        # only strip "M/s" when the original had it as a separate prefix
        if _basic(name).startswith(pre + " "):
            t = t[len(pre):]
            break
    for long, canon in _COMPACT_SUFFIXES:
        if t.endswith(long):
            return t[: -len(long)], canon
    return t, None


def similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    seq = SequenceMatcher(None, a, b).ratio()
    ta, tb = set(a.split()), set(b.split())
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    return round(max(seq, jac), 3)


@dataclass
class NameComparison:
    verdict: str          # MATCH | SIMILAR | DIFFERENT | MISSING
    score: float
    normalized_a: str
    normalized_b: str
    note: str


def compare_names(a: str | None, b: str | None, similar_threshold: float = 0.80) -> NameComparison:
    if not (a or "").strip() or not (b or "").strip():
        return NameComparison("MISSING", 0.0, _basic(a), _basic(b), "One of the names is missing")
    core_a, suf_a = normalize_name(a)
    core_b, suf_b = normalize_name(b)
    norm_a = f"{core_a} {suf_a or ''}".strip()
    norm_b = f"{core_b} {suf_b or ''}".strip()
    if core_a == core_b:
        if suf_a == suf_b:
            return NameComparison("MATCH", 1.0, norm_a, norm_b, "Identical after normalising case, punctuation and legal suffix")
        if suf_a is None or suf_b is None:
            return NameComparison("MATCH", 0.97, norm_a, norm_b,
                                  "Same name; legal suffix omitted on one side (common on bank records)")
        return NameComparison("SIMILAR", 0.9, norm_a, norm_b,
                              f"Same name but different entity type ({suf_a} vs {suf_b})")
    # OCR often drops spaces ("NORTHWINDANALYTICSPVTLTD"). Compare with spaces removed.
    ca, sa = _compact_split(a)
    cb, sb = _compact_split(b)
    if ca and ca == cb and (sa == sb or sa is None or sb is None):
        return NameComparison("MATCH", 0.95, norm_a, norm_b,
                              "Identical once spacing is ignored (typical OCR artefact)")
    score = similarity(core_a, core_b)
    if score >= similar_threshold:
        return NameComparison("SIMILAR", score, norm_a, norm_b,
                              "Names are similar but not identical — could be a typo or a different entity")
    return NameComparison("DIFFERENT", score, norm_a, norm_b, "Names refer to materially different parties")


_ADDR_ABBR = {
    "ROAD": "RD", "STREET": "ST", "MAIN": "MAIN", "CROSS": "CROSS", "FLOOR": "FLR",
    "BUILDING": "BLDG", "NAGAR": "NGR", "SECTOR": "SEC", "PHASE": "PH", "NEAR": "NR",
    "OPPOSITE": "OPP", "LAYOUT": "LYT", "APARTMENT": "APT", "AVENUE": "AVE",
}
PIN_IN_TEXT = re.compile(r"\b([1-9][0-9]{5})\b")


def address_tokens(addr: str | None) -> set[str]:
    toks = _basic(addr).split()
    return {_ADDR_ABBR.get(t, t) for t in toks if t not in {"NO", "AND", "OF", "THE", "INDIA"}}


def extract_pin(addr: str | None) -> str | None:
    m = PIN_IN_TEXT.search(addr or "")
    return m.group(1) if m else None


@dataclass
class AddressComparison:
    verdict: str   # MATCH | PARTIAL | DIFFERENT | MISSING
    score: float
    pin_a: str | None
    pin_b: str | None
    note: str


def compare_addresses(a: str | None, b: str | None) -> AddressComparison:
    if not (a or "").strip() or not (b or "").strip():
        return AddressComparison("MISSING", 0.0, extract_pin(a), extract_pin(b), "One of the addresses is missing")
    pa, pb = extract_pin(a), extract_pin(b)
    ta, tb = address_tokens(a), address_tokens(b)
    overlap = len(ta & tb) / min(len(ta), len(tb)) if ta and tb else 0.0
    overlap = round(overlap, 3)
    if pa and pb and pa != pb:
        return AddressComparison("DIFFERENT", overlap, pa, pb, f"PIN codes differ ({pa} vs {pb})")
    if overlap >= 0.75 and pa == pb:
        return AddressComparison("MATCH", overlap, pa, pb, "Same PIN code and matching street details")
    if pa == pb:
        return AddressComparison("PARTIAL", overlap, pa, pb, "Same PIN code but street details differ")
    return AddressComparison("DIFFERENT", overlap, pa, pb, "Addresses do not match")
