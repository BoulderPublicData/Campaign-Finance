"""
Read one of the city's CSV exports, repairing two known defects.

The exports are not valid CSV in two ways, and both are counted in the
``repairs`` list this module returns (written to ``data/audit/source-repairs.csv``):

1. **Split records.** A committee name with a line break in it is not quoted
   as a whole, so the record is split over two lines: one of 2 fields
   (StatementID, the first part of the name) and one of n-1 fields. The two are
   joined with a space. First seen in 2026 (one committee, 8 contribution and
   14 expenditure rows on 2026-12-04).
2. **Trailing empty header.** The expenditure exports end their header with an
   empty column name (``...,ExpenditureID,``). It is dropped.

Anything else that does not have the header's field count raises, so a new
defect fails the build instead of shifting columns silently.

Values are returned as stripped strings; typing happens in ``scripts/clean.py``.
"""

from __future__ import annotations

import csv
import io

import pandas as pd

from .. import config

CONTRIBUTION_COLUMNS = [
    "StatementID",
    "Committee",
    "Type",
    "CommitteeNumber",
    "Candidate",
    "FilingDate",
    "AmendedDate",
    "OfficialFiling",
    "TransactionDate",
    "LastName",
    "FirstName",
    "Contribution",
    "ContributionType",
    "Anonymous",
    "FromCandidate",
    "MatchAmount",
    "YTDAmount",
    "AmendsContributionID",
    "ContributionID",
]
EXPENDITURE_COLUMNS = [
    "StatementID",
    "Committee",
    "Type",
    "CommitteeNumber",
    "Candidate",
    "FilingDate",
    "AmendedDate",
    "OfficialFiling",
    "TransactionDate",
    "LastName",
    "FirstName",
    "Expenditure",
    "Purpose",
    "AmendsExpenditureID",
    "ExpenditureID",
]
COLUMNS = {"contributions": CONTRIBUTION_COLUMNS, "expenditures": EXPENDITURE_COLUMNS}


class ExportFormatError(ValueError):
    pass


def parse_text(text: str, kind: str, year: int) -> tuple[pd.DataFrame, list[dict]]:
    rows = list(csv.reader(io.StringIO(text)))
    header = [h.strip() for h in rows[0]]
    body = [r for r in rows[1:] if any(f.strip() for f in r)]
    repairs: list[dict] = []
    if header and header[-1] == "":
        header = header[:-1]
        repairs.append(
            dict(year=year, kind=kind, repair="empty last header column dropped", rows=0)
        )
    if header != COLUMNS[kind]:
        raise ExportFormatError(f"{year} {kind}: unexpected header {header}")
    n = len(header)
    out, joined, i = [], 0, 0
    while i < len(body):
        r = body[i]
        if len(r) == n + 1 and r[-1] == "":
            r = r[:-1]
        if len(r) == 2 and i + 1 < len(body) and len(body[i + 1]) == n - 1:
            r = [r[0], f"{r[1].strip()} {body[i + 1][0].strip()}"] + body[i + 1][1:]
            joined += 1
            i += 1
        if len(r) != n:
            raise ExportFormatError(
                f"{year} {kind}: record {i + 1} has {len(r)} fields, expected {n}: {r[:3]}"
            )
        out.append([v.strip() for v in r])
        i += 1
    if joined:
        repairs.append(dict(year=year, kind=kind, repair="split record joined", rows=joined))
    return pd.DataFrame(out, columns=header, dtype=str), repairs


def read(year: int, kind: str) -> tuple[pd.DataFrame, list[dict]]:
    """The export for ``year`` and ``kind`` as strings, plus the repairs made."""
    path = config.EXPORTS / f"{year}-{kind}.csv"
    text = path.read_bytes().decode("utf-8-sig")
    return parse_text(text, kind, year)
