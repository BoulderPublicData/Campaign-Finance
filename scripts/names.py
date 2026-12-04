"""
Contributor and payee names: cleaning, an organization flag, and a
standardized ("formal") first name.

Nothing here merges records or assigns IDs. Every as-filed name is kept in
the output beside the cleaned columns (docs/data-dictionary.md §2).

- ``clean_part``: trims, collapses spaces, turns ``;`` back into ``,`` (the
  city's app replaces commas in names with semicolons: ``Foundry Group; LLC``),
  and title-cases a part typed in all lower or all upper case
  (``marsh`` → ``Marsh``, ``HEALTHIER COLORADO`` → ``Healthier Colorado``).
  Mixed case is kept as typed (``McKinnon``, ``deVries``).
- ``is_organization``: a keyword rule (from the Charting Boulder donor
  pipeline, extended for words seen in these filings), plus the hand-checked
  overrides in ``data/lookups/organization-overrides.csv``. It is a heuristic:
  see the data dictionary's caveats.
- ``first_name_std``: the formal given name for a person. With initials and
  suffixes dropped, a one-word given name is looked up in
  ``data/lookups/nicknames.csv`` (``Jim`` → ``James``). A nickname with more
  than one plausible formal name (``Chris``, ``Steve``, ``Sam``) is left as
  filed, and so are compound given names (``Sue Ellen``) and joint gifts
  (``John and Jane``).
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache

from . import config

SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "md", "phd", "esq", "dds", "cpa"}

# Words that mark a name as an organization. The first group is from the
# Charting Boulder donor pipeline; the second was added for names seen in the
# 2015-2026 city filings. "church" and "house" are left out on purpose: both
# are common surnames here (see organization-overrides.csv for the few
# organizations they would have caught).
ORG_WORDS = re.compile(
    r"\b("
    r"llc|inc|corp|co|company|ltd|lp|llp|pc|p\.c|group|associates|partners|properties|"
    r"holdings|trust|foundation|fund|committee|pac|union|local\s*#?\s*\d+|realty|homes|"
    r"development|enterprises|ventures|investments|management|design|construction|"
    r"architects|consulting|services|bank|club|council|association|assn|society|"
    r"alliance|coalition|action|dsa|afl|cio|ucc|neighbors|citizens|friends of|"
    r"boulder county|city of|"
    r"colorado|boulder|airbnb|realtors|firefighters|iaff|investors|consultants|"
    r"museum|ballet|shelter|arts|center|centre|cycles|mercantile|fdn|media|"
    r"democrats|republicans|party|campaign|for council|for boulder|for mayor"
    r")\b",
    re.I,
)
_PERSONAL_SUFFIX = re.compile(r"\b(jr|sr|iii)\b", re.I)
_JOINT = re.compile(r"(\s&\s|\band\b|/)", re.I)


# Kept in capitals when a name is re-cased (``SMITH LLC`` → ``Smith LLC``).
ACRONYMS = {
    "LLC",
    "LLP",
    "LP",
    "PC",
    "PAC",
    "IAFF",
    "AIA",
    "IPG",
    "EFAA",
    "EFFA",
    "CU",
    "USA",
    "ACLU",
    "NAACP",
    "DSA",
    "AFL",
    "CIO",
    "UCC",
    "BMC",
    "PLAN",
    "IEO",
    "SEIU",
    "AFSCME",
    "II",
    "III",
    "IV",
    "MD",
    "PHD",
    "CPA",
    "DDS",
}


def _smart_title(word: str) -> str:
    if word.upper().strip(".,") in ACRONYMS:
        return word.upper()
    w = word.capitalize()
    w = re.sub(r"(?<=[-'’])(\w)", lambda m: m.group(1).upper(), w)  # O'Neil, Smith-Jones
    w = re.sub(r"^(Mc)(\w)", lambda m: m.group(1) + m.group(2).upper(), w)  # McDonald
    return w


def clean_part(s: str | None) -> str:
    s = (s or "").replace(";", ",").replace(" ", " ")
    s = re.sub(r"\s+", " ", s).strip(" ,")
    if not s:
        return ""
    letters = [c for c in s if c.isalpha()]
    if letters and (all(c.islower() for c in letters) or all(c.isupper() for c in letters)):
        s = " ".join(_smart_title(w) for w in s.split(" "))
    return s


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


@lru_cache(maxsize=1)
def nicknames() -> dict[str, str]:
    """nickname → formal name, from data/lookups/nicknames.csv (ambiguous rows have no formal)."""
    with open(config.LOOKUPS / "nicknames.csv", newline="") as fh:
        return {r["nickname"].lower(): r["formal"] for r in csv.DictReader(fh) if r["formal"]}


@lru_cache(maxsize=1)
def org_overrides() -> dict[tuple[str, str], bool]:
    p = config.LOOKUPS / "organization-overrides.csv"
    if not p.exists():
        return {}
    with open(p, newline="") as fh:
        return {
            (_key(r["first_name"]), _key(r["last_name"])): r["is_organization"].strip().lower()
            == "true"
            for r in csv.DictReader(fh)
        }


_PLACEHOLDER = {"na", "n a", "none", "null"}


def _drop_placeholder(s: str) -> str:
    return "" if _key(s) in _PLACEHOLDER else s


def is_organization(first: str, last: str) -> bool:
    first, last = _drop_placeholder(first), _drop_placeholder(last)
    k = (_key(first), _key(last))
    if k in org_overrides():
        return org_overrides()[k]
    raw = f"{first} {last}"
    if not first.strip():
        return bool(last.strip()) and len(last.split()) > 1  # a one-field multiword name
    if _key(first) and (_key(first) == _key(last)):  # "Airbnb Airbnb"
        return True
    return bool(ORG_WORDS.search(raw)) and not _PERSONAL_SUFFIX.search(raw)


def org_name(first: str, last: str) -> tuple[str, str]:
    """(display name, standardized name) for an organization split across the two
    fields. ``Airbnb``/``Airbnb`` → ``Airbnb``; ``Open Boulder - Lit Drop Expense``/
    ``Open Boulder`` → display keeps the longer text, std the shorter."""
    f, la = clean_part(first), clean_part(last)
    kf, kl = _key(f), _key(la)
    if not kf:
        return la, la
    if not kl or kf == kl:
        return f, f
    if kf.startswith(kl):
        return f, la
    if kl.startswith(kf):
        return la, f
    return f"{f} {la}", f"{f} {la}"


def first_name_std(first: str) -> str:
    """Formal given name. Initials (``J``, ``R.``) and suffixes are dropped; a
    single remaining word is looked up in nicknames.csv; a compound given name
    (``Mary Ann``, ``Rachel Rose``) and a joint gift are kept as filed."""
    f = clean_part(first)
    if not f or _JOINT.search(f):
        return f
    words = [w.strip(".,") for w in re.split(r"\s+", f) if w]
    words = [w for w in words if _key(w) not in SUFFIXES and len(_key(w)) > 1] or words
    if len(words) == 1:
        return nicknames().get(_key(words[0])) or words[0]
    return " ".join(words)


def last_name_std(last: str) -> str:
    words = clean_part(last).split(" ")
    return " ".join(w for w in words if _key(w) not in SUFFIXES).strip(" ,")


def person_or_org(first: str, last: str, anonymous: bool = False) -> dict[str, object]:
    """All cleaned name fields for one contributor."""
    if anonymous or _key(last).startswith("anonymous"):
        return dict(
            name="Anonymous",
            name_std="Anonymous",
            first_name_std="",
            last_name_std="",
            is_organization=False,
        )
    first, last = _drop_placeholder(first), _drop_placeholder(last)
    if is_organization(first, last):
        disp, std = org_name(first, last)
        return dict(
            name=disp, name_std=std, first_name_std="", last_name_std="", is_organization=True
        )
    f, la = clean_part(first), clean_part(last)
    fs, ls = first_name_std(first), last_name_std(last)
    return dict(
        name=f"{f} {la}".strip(),
        name_std=f"{fs} {ls}".strip(),
        first_name_std=fs,
        last_name_std=ls,
        is_organization=False,
    )


def payee_name(first: str, last: str) -> str:
    """Payees are mostly businesses typed into the last-name field; join and clean."""
    f, la = clean_part(first), clean_part(last)
    if _key(f) and _key(f) == _key(la):
        return la
    return f"{f} {la}".strip()
