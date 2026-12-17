"""
Build ``statements.csv``: one row per filed statement, with the city's own
summary totals beside the totals of the export rows. Whether the two agree is
written to ``data/audit/statements-reconciliation.csv``.

    uv run python -m scripts.statements

A statement report lists every row on the statement and, for committees, a
"This Statement" summary. Two checks run per statement:

- ``rows_reconcile``: the report's set of (ID, amount) pairs, contributions and
  expenditures, equals the exports' set for the statement (as filed, amended
  rows included).
- ``totals_reconcile``: the summary's "This Statement" contributions and
  expenditures equal the sums of the export rows (as filed). The city's
  summary counts amended and amending rows alike, so these are compared with
  the as-filed tables, never the current ones. NA when the report has no
  summary (independent-expenditure reports).

``scripts/reconcile.py`` reports the results and fails on any mismatch.
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from . import clean, config, schema
from .logging_setup import get_logger
from .parsers import statement_report
from .sources import StatementReport

log = get_logger(__name__)
TOL = 0.005


def _read_report(year: int, sid: int) -> dict | None:
    p = StatementReport(year, sid).path
    if not p.exists():
        return None
    return statement_report.parse(p.read_bytes().decode("utf-8", errors="replace"))


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(statements table, row-level differences)."""
    c = pd.read_csv(config.DATASET / "contributions-as-filed.csv", dtype={"statement_id": "Int64"})
    e = pd.read_csv(config.DATASET / "expenditures-as-filed.csv", dtype={"statement_id": "Int64"})
    keys = ["statement_id"]
    meta = (
        pd.concat([c, e])[
            [
                "statement_id",
                "election_year",
                "committee_number",
                "committee_name",
                "report",
                "filing_date",
            ]
        ]
        .groupby(keys)
        .first()
        .reset_index()
    )
    ca = c.groupby(keys).agg(
        n_contribution_rows=("amount", "size"),
        contributions_rows_total=("amount", "sum"),
        match_rows_total=("match_submitted_amount", "sum"),
    )
    ea = e.groupby(keys).agg(
        n_expenditure_rows=("amount", "size"), expenditures_rows_total=("amount", "sum")
    )
    amended = clean.statement_amended_dates(sorted(meta.election_year.unique()))
    t = meta.set_index(keys).join(amended).join(ca).join(ea).reset_index()
    for col in ("n_contribution_rows", "n_expenditure_rows"):
        t[col] = t[col].fillna(0).astype(int)
    for col in ("contributions_rows_total", "expenditures_rows_total", "match_rows_total"):
        t[col] = t[col].fillna(0).round(2)

    c_rows = {
        k: set(zip(g.contribution_id.astype(int), g.amount.round(2), strict=True))
        for k, g in c.groupby("statement_id")
    }
    e_rows = {
        k: set(zip(g.expenditure_id.astype(int), g.amount.round(2), strict=True))
        for k, g in e.groupby("statement_id")
    }
    recs, diffs = [], []
    for r in t.itertuples():
        rep = _read_report(int(r.election_year), int(r.statement_id))
        rec = dict(statement_id=r.statement_id)
        if rep is None:
            rec.update(date_submitted=None, has_summary=None, rows_reconcile=None)
            recs.append(rec)
            continue
        this = rep["summary"].get("This Statement", {})
        new = rep["summary"].get("New Total", {})
        rec.update(
            date_submitted=(rep["date_submitted"] or "")[:19] or None,
            has_summary=bool(this),
            reported_contributions=this.get("contributions"),
            reported_expenditures=this.get("expenditures"),
            reported_to_be_matched=this.get("to_be_matched"),
            reported_match_qualify=this.get("match_qualify"),
            reported_from_candidate=this.get("from_candidate"),
            reported_in_kind=rep["in_kind"],
            reported_matching_funds_received=rep["matching_funds_received"],
            reported_new_total_contributions=new.get("contributions"),
            reported_new_total_expenditures=new.get("expenditures"),
        )
        ok = True
        for kind, mine in (
            ("contributions", c_rows.get(r.statement_id, set())),
            ("expenditures", e_rows.get(r.statement_id, set())),
        ):
            theirs = {(x["id"], round(x["amount"], 2)) for x in rep[kind]}
            for side, rows in (("export_only", mine - theirs), ("report_only", theirs - mine)):
                for rid, amt in sorted(rows):
                    ok = False
                    diffs.append(
                        dict(
                            statement_id=r.statement_id,
                            election_year=r.election_year,
                            committee_number=r.committee_number,
                            kind=kind,
                            side=side,
                            row_id=rid,
                            amount=amt,
                        )
                    )
        rec["rows_reconcile"] = ok
        recs.append(rec)
    t = t.merge(pd.DataFrame(recs), on="statement_id", how="left")

    def agree(a, b):
        return (a - b).abs() < TOL

    has = t.has_summary.fillna(False).astype(bool)
    tot = agree(t.contributions_rows_total, t.reported_contributions) & agree(
        t.expenditures_rows_total, t.reported_expenditures
    )
    t["totals_reconcile"] = pd.array(np.where(has, tot, pd.NA), dtype="boolean")
    t["match_reconcile"] = pd.array(
        np.where(
            t.reported_to_be_matched.notna(),
            agree(t.match_rows_total, t.reported_to_be_matched),
            pd.NA,
        ),
        dtype="boolean",
    )
    t = t.sort_values(["election_year", "committee_number", "statement_id"]).reset_index(drop=True)
    return t, pd.DataFrame(
        diffs,
        columns=[
            "statement_id",
            "election_year",
            "committee_number",
            "kind",
            "side",
            "row_id",
            "amount",
        ],
    )


def write(t: pd.DataFrame, diffs: pd.DataFrame) -> None:
    t[schema.STATEMENT_COLUMNS].to_csv(
        config.DATASET / "statements.csv", index=False, lineterminator="\n"
    )
    t.to_csv(config.AUDIT / "statements-reconciliation.csv", index=False, lineterminator="\n")
    diffs.to_csv(config.AUDIT / "statement-row-differences.csv", index=False, lineterminator="\n")
    log.info("wrote statements", rows=len(t), row_differences=len(diffs))


def main(argv=None) -> int:
    write(*build())
    return 0


if __name__ == "__main__":
    sys.exit(main())
