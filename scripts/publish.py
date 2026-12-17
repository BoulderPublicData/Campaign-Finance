"""
Build the Datasette artifacts from the processed CSVs.

    uv run python -m scripts.publish          # → data/processed/campaign-finance.db + metadata.yaml + zip
    datasette serve data/processed/campaign-finance.db -m data/processed/metadata.yaml

Writes to ``data/processed/`` (all gitignored; the publish workflow attaches
them to the rolling "latest" GitHub Release when a push to main changes the tables):

- ``campaign-finance.db`` — one SQLite file with the tables ``contributions``,
  ``expenditures`` (current views), ``contributions_as_filed``,
  ``expenditures_as_filed``, ``committees``, ``statements``,
  ``committee_crosswalk``, ``provenance``, and two views:
  ``contributions_with_committee`` and ``committee_results``;
- ``metadata.yaml`` — Datasette metadata: per-column descriptions read from
  ``docs/data-dictionary.md``, facets, and canned queries;
- ``campaign-finance-excel.zip`` — the CSVs saved as UTF-8 with a byte-order
  mark, so Excel opens them by double-click with accented names intact.

Reads only the committed CSVs, so CI never needs the network or the originals.
"""

from __future__ import annotations

import re
import sys
import zipfile

import pandas as pd
import sqlite_utils
import yaml

from . import config
from .logging_setup import get_logger

log = get_logger(__name__)

DB = config.PROCESSED / "campaign-finance.db"
METADATA = config.PROCESSED / "metadata.yaml"
EXCEL_ZIP = config.PROCESSED / "campaign-finance-excel.zip"
DICTIONARY = config.REPO_ROOT / "docs" / "data-dictionary.md"
REPO_URL = "https://github.com/BoulderPublicData/Campaign-Finance"

TABLES = {
    "contributions": ("contributions.csv", ["contribution_id"]),
    "expenditures": ("expenditures.csv", ["expenditure_id"]),
    "contributions_as_filed": ("contributions-as-filed.csv", ["contribution_id"]),
    "expenditures_as_filed": ("expenditures-as-filed.csv", ["expenditure_id"]),
    "committees": ("committees.csv", ["committee_number"]),
    "statements": ("statements.csv", ["statement_id"]),
    "committee_crosswalk": ("committee-crosswalk.csv", None),
    "provenance": ("provenance.csv", None),
}
INDEXES = {
    "contributions": [
        ["election_year"],
        ["committee_number"],
        ["contributor_name_std"],
        ["contribution_type"],
        ["transaction_date"],
    ],
    "expenditures": [["election_year"], ["committee_number"], ["payee_name"], ["transaction_date"]],
    "committee_crosswalk": [["committee_number"], ["election_year", "measure"]],
    "statements": [["committee_number"]],
}


def column_descriptions() -> dict[str, dict[str, str]]:
    """{csv file name: {column: description}} from the data dictionary's tables."""
    out: dict[str, dict[str, str]] = {}
    current = None
    for line in DICTIONARY.read_text().splitlines():
        h = re.match(r"^#{2,3} .*?`([\w-]+\.csv)`", line)
        if h:
            current = h.group(1)
            out.setdefault(current, {})
            continue
        m = re.match(r"^\|\s*`(\w+)`\s*\|\s*([^|]*)\|\s*(.*?)\s*\|\s*$", line)
        if current and m:
            out[current][m.group(1)] = f"{m.group(3)} ({m.group(2).strip()})"
    return out


# Whole-number columns that are integers by nature; other whole-number columns
# (a money total that happens to have no cents) stay REAL.
INTEGER_COLUMNS = re.compile(r"(^n_|^rows$|_id$|_by$|_year$|_election$|votes$|^rank$|^seats$)")


def sqlite_types(df: pd.DataFrame) -> dict[str, type]:
    """SQLite column types from pandas' nullable dtypes (booleans as integers)."""
    kinds = {"i": float, "u": float, "f": float, "b": int}
    return {
        c: int
        if df[c].dtype.kind in "iu" and INTEGER_COLUMNS.search(c)
        else kinds.get(df[c].dtype.kind, str)
        for c in df
    }


def build_db() -> None:
    DB.unlink(missing_ok=True)
    db = sqlite_utils.Database(DB)
    for table, (csv, pk) in TABLES.items():
        path = config.DATASET / csv
        if not path.exists():
            log.warning("missing table; skipped", file=csv)
            continue
        df = pd.read_csv(path, low_memory=False).convert_dtypes()
        records = df.astype(object).where(df.notna(), None).to_dict("records")
        # Declare every column's type: sqlite-utils otherwise guesses from the first
        # batch, and a column blank there (amends_contribution_id) becomes TEXT.
        db[table].insert_all(records, pk=pk, batch_size=2000, columns=sqlite_types(df))
        for cols in INDEXES.get(table, []):
            db[table].create_index(cols, if_not_exists=True)
        log.info("table", name=table, rows=len(df))
    db.create_view(
        "contributions_with_committee",
        """
        SELECT c.*, k.committee_type_label, x.target_kind, x.office, x.candidate_name_ballot,
               x.measure, x.side, x.side_won
        FROM contributions c
        JOIN committees k USING (committee_number)
        LEFT JOIN committee_crosswalk x
          ON x.committee_number = c.committee_number AND x.target_kind IN ('candidate', 'measure')
         AND (SELECT COUNT(*) FROM committee_crosswalk x2
              WHERE x2.committee_number = c.committee_number) = 1
    """,
        replace=True,
    )
    db.create_view(
        "committee_results",
        """
        SELECT k.election_year, k.committee_number, k.committee_name, k.committee_type_label,
               x.target_kind, x.office, x.candidate_name_ballot, x.measure, x.side, x.votes,
               x.elected, x.passed, x.side_won, k.contributions_total, k.expenditures_total
        FROM committees k LEFT JOIN committee_crosswalk x USING (committee_number)
    """,
        replace=True,
    )
    db.vacuum()


def build_metadata() -> None:
    desc = column_descriptions()
    tables = {}
    facets = {
        "contributions": [
            "election_year",
            "committee_type",
            "contribution_type",
            "report",
            "is_organization",
            "is_from_candidate",
        ],
        "expenditures": ["election_year", "committee_type", "report"],
        "committees": ["election_year", "committee_type_label"],
        "committee_crosswalk": ["election_year", "target_kind", "side", "status", "confidence"],
        "statements": ["election_year", "report", "rows_reconcile", "totals_reconcile"],
    }
    titles = {
        "contributions": "Contributions (current: amended rows resolved)",
        "expenditures": "Expenditures (current: amended rows resolved)",
        "contributions_as_filed": "Contributions as filed (every row, amendments flagged)",
        "expenditures_as_filed": "Expenditures as filed (every row, amendments flagged)",
        "committees": "Committees, with totals",
        "statements": "Filed statements, reconciled with the city's reports",
        "committee_crosswalk": "What each committee campaigned on, with results",
        "provenance": "Source files",
    }
    for table, (csv, _) in TABLES.items():
        cols = desc.get(csv, {})
        if csv.endswith("-as-filed.csv"):
            cols = desc.get(csv.replace("-as-filed", ""), {}) | cols
        tables[table] = {
            "title": titles[table],
            "columns": cols,
            **({"facets": facets[table]} if table in facets else {}),
            "size": 100,
        }
    metadata = {
        "title": "City of Boulder campaign finance, 2015-2026",
        "description_html": (
            "Contributions and expenditures reported to the Boulder City Clerk by candidate, "
            "issue, ballot-measure, slate and independent-expenditure committees, 2015-2026, "
            "cleaned and reconciled with the city's statement reports. Source: "
            f"<a href='{REPO_URL}'>BoulderPublicData/Campaign-Finance</a>. Columns: "
            f"<a href='{REPO_URL}/blob/main/docs/data-dictionary.md'>data-dictionary.md</a>."
        ),
        "license": "MIT (code and harmonized data). The filings are public records.",
        "license_url": f"{REPO_URL}/blob/main/LICENSE",
        "source": "City of Boulder, Election Committee Filings",
        "source_url": "https://bouldercolorado.gov/elections/election-committee-filings",
        "databases": {
            "campaign-finance": {
                "tables": tables,
                "queries": {
                    "raised_by_committee": {
                        "title": "Raised and spent by committee, one election year",
                        "sql": (
                            "SELECT committee_name, committee_type_label, contributions_total, "
                            "expenditures_total FROM committees WHERE election_year = :year "
                            "ORDER BY contributions_total DESC"
                        ),
                    },
                    "top_contributors": {
                        "title": "Largest contributors (standardized names), all years",
                        "description": "Names are not deduplicated across people who share a name.",
                        "sql": (
                            "SELECT contributor_name_std, is_organization, COUNT(*) AS gifts, "
                            "SUM(amount) AS total, COUNT(DISTINCT committee_number) AS committees "
                            "FROM contributions WHERE NOT is_anonymous AND contributor_name <> 'Anonymous' "
                            "AND NOT is_from_candidate "
                            "AND contribution_type IN ('Monetary', 'In-Kind') "
                            "GROUP BY contributor_name_std, is_organization ORDER BY total DESC LIMIT 100"
                        ),
                    },
                    "measure_money": {
                        "title": "Money for and against each ballot measure",
                        "description": (
                            "A committee that campaigned on several targets has its totals "
                            "split evenly across them, so no dollar is counted twice."
                        ),
                        "sql": (
                            "WITH n AS (SELECT committee_number, COUNT(*) AS targets "
                            "FROM committee_crosswalk GROUP BY 1) "
                            "SELECT x.election_year, x.measure, x.side, x.passed, "
                            "COUNT(DISTINCT x.committee_number) AS committees, "
                            "ROUND(SUM(k.contributions_total / n.targets), 2) AS raised, "
                            "ROUND(SUM(k.expenditures_total / n.targets), 2) AS spent "
                            "FROM committee_crosswalk x JOIN committees k USING (committee_number) "
                            "JOIN n USING (committee_number) "
                            "WHERE x.target_kind = 'measure' AND x.measure IS NOT NULL "
                            "GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3"
                        ),
                    },
                    "candidate_money_and_votes": {
                        "title": "Candidates: money raised, votes, and outcome",
                        "description": (
                            "Each candidate's own committee only; slate and independent "
                            "spending is in committee_results."
                        ),
                        "sql": (
                            "SELECT election_year, office, candidate_name_ballot, votes, elected, "
                            "contributions_total, expenditures_total, "
                            "ROUND(expenditures_total / NULLIF(votes, 0), 2) AS spent_per_vote "
                            "FROM committee_results WHERE target_kind = 'candidate' "
                            "AND committee_type_label = 'Official Candidate Committee' "
                            "ORDER BY election_year DESC, office, votes DESC"
                        ),
                    },
                },
            }
        },
    }
    METADATA.write_text(yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True))


def build_excel_zip() -> None:
    with zipfile.ZipFile(EXCEL_ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for csv, _ in TABLES.values():
            p = config.DATASET / csv
            if p.exists():
                z.writestr(csv, "﻿" + p.read_text(encoding="utf-8"))


def main(argv=None) -> int:
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    build_db()
    build_metadata()
    build_excel_zip()
    for p in (DB, METADATA, EXCEL_ZIP):
        log.info("wrote", file=str(config.display_path(p)), bytes=p.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
