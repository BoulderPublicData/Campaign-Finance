"""
Download the city's exports and statement reports into ``data/original/``.

    uv run python -m scripts.fetch                  # fetch what is missing
    uv run python -m scripts.fetch --refresh --year 2026   # re-download a year
    uv run python -m scripts.fetch --verify         # check hashes, no network

Rules (AGENTS.md §2.4):

- A file under ``data/original/`` is never edited. Without ``--refresh`` an
  existing file is skipped.
- ``--refresh`` re-downloads the chosen years. A file whose bytes changed is
  replaced and its manifest entry updated in the same commit, so git history
  keeps every earlier copy; an unchanged file only gets a new ``checked_at``.
  The city edits filings in place, so refreshing is how corrections arrive.
- Every file has a manifest entry: url, bytes, sha256, retrieved_at, checked_at.
- When the city's database is down, its pages still answer HTTP 200 with an
  error message. Such a body is never stored: the fetch stops with
  ``CitySiteDown`` and the files on disk stay as they were.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import UTC, datetime

from . import config
from .http import request
from .logging_setup import get_logger
from .parsers import city_export
from .sources import StatementReport, exports

log = get_logger(__name__)


def now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_manifest() -> dict:
    if config.MANIFEST.exists():
        return json.loads(config.MANIFEST.read_text())
    return {"files": {}}


def save_manifest(m: dict) -> None:
    config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    m["files"] = dict(sorted(m["files"].items()))
    config.MANIFEST.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")


# Text the city's PHP pages print, with HTTP 200, when they cannot reach the database.
OUTAGE_MARKERS = (b"Connection could not be established", b"SQLSTATE")


class CitySiteDown(RuntimeError):
    """The city's site answered with its database-error page."""


def check_body(url: str, body: bytes) -> None:
    """Raise ``CitySiteDown`` if ``body`` is the city's database-error page."""
    if any(mark in body for mark in OUTAGE_MARKERS):
        raise CitySiteDown(f"city site returned a database error for {url}; nothing stored")


def _store(m: dict, src, body: bytes, extra: dict) -> str:
    """Write ``body`` for ``src`` unless unchanged; return 'new'|'changed'|'unchanged'."""
    check_body(src.url, body)
    entry = m["files"].get(src.key)
    digest = sha256(body)
    ts = now()
    if entry and entry["sha256"] == digest and src.path.exists():
        entry["checked_at"] = ts
        return "unchanged"
    status = "changed" if src.path.exists() else "new"
    src.path.parent.mkdir(parents=True, exist_ok=True)
    src.path.write_bytes(body)
    m["files"][src.key] = {
        "url": src.url,
        "bytes": len(body),
        "sha256": digest,
        "retrieved_at": ts,
        "checked_at": ts,
        **extra,
    }
    return status


def fetch_exports(m: dict, years, refresh: bool) -> None:
    for src in exports(years):
        if src.path.exists() and not refresh:
            if src.key not in m["files"]:  # committed by hand: record it
                b = src.path.read_bytes()
                m["files"][src.key] = {
                    "url": src.url,
                    "bytes": len(b),
                    "sha256": sha256(b),
                    "retrieved_at": None,
                    "checked_at": None,
                    "method": "POST",
                    "form": src.form,
                    "year": src.year,
                    "kind": src.kind,
                }
            continue
        r = request("POST", src.url, data=src.form)
        status = _store(
            m,
            src,
            r.content,
            {"method": "POST", "form": src.form, "year": src.year, "kind": src.kind},
        )
        log.info("export", file=src.key, status=status, bytes=len(r.content))
        save_manifest(m)


def statement_ids(year: int) -> list[int]:
    ids: set[int] = set()
    for kind in ("contributions", "expenditures"):
        df, _ = city_export.read(year, kind)
        ids |= set(df["StatementID"].astype(int))
    return sorted(ids)


def fetch_statements(m: dict, years, refresh: bool) -> None:
    for y in years:
        ids = statement_ids(y)
        todo = [StatementReport(y, s) for s in ids]
        if not refresh:
            todo = [s for s in todo if not s.path.exists()]
        log.info("statement reports", year=y, statements=len(ids), to_fetch=len(todo))
        for i, src in enumerate(todo, 1):
            r = request("GET", src.url)
            _store(
                m, src, r.content, {"method": "GET", "year": y, "statement_id": src.statement_id}
            )
            if i % 50 == 0:
                save_manifest(m)
                log.info("progress", year=y, done=i, of=len(todo))
            time.sleep(config.HTTP_DELAY)
        save_manifest(m)


def verify(m: dict) -> int:
    bad = 0
    for key, e in m["files"].items():
        p = config.ORIGINAL / key
        if not p.exists():
            print(f"MISSING {key}")
            bad += 1
        elif sha256(p.read_bytes()) != e["sha256"]:
            print(f"FAIL    {key}: sha256 mismatch")
            bad += 1
    on_disk = {
        str(p.relative_to(config.ORIGINAL))
        for p in config.ORIGINAL.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    }
    for key in sorted(on_disk - set(m["files"])):
        print(f"UNLISTED {key}")
        bad += 1
    print(f"{len(m['files'])} files checked, {bad} problems")
    return bad


def select_years(args) -> list[int]:
    if args.year:
        return [args.year]
    return [y for y in config.YEARS if y >= (args.since or config.FIRST_YEAR)]


def add_year_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--year", type=int, help="one election year")
    p.add_argument("--since", type=int, help="this year and later")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    add_year_args(p)
    p.add_argument("--refresh", action="store_true", help="re-download the selected years")
    p.add_argument("--exports-only", action="store_true", help="skip statement reports")
    p.add_argument(
        "--verify", action="store_true", help="check hashes against the manifest; no network"
    )
    args = p.parse_args(argv)
    m = load_manifest()
    if args.verify:
        return 1 if verify(m) else 0
    years = select_years(args)
    try:
        fetch_exports(m, years, args.refresh)
        if not args.exports_only:
            fetch_statements(m, years, args.refresh)
    except CitySiteDown as exc:
        save_manifest(m)
        log.error("city site down", error=str(exc))
        return 2
    save_manifest(m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
