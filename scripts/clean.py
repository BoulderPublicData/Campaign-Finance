"""
Build the published tables from the city exports.

    uv run python -m scripts.clean            # every year
    uv run python -m scripts.clean --year 2026

Writes to ``data/processed/campaign-finance/``:

- ``contributions-as-filed.csv`` / ``expenditures-as-filed.csv`` — every row
  the city publishes, typed and cleaned, with the amendment links
  (``amends_*_id``, ``superseded_by``);
- ``contributions.csv`` / ``expenditures.csv`` — the current view: rows
  replaced by an amendment are dropped, and so are reversal pairs (an
  amendment whose amount is the exact negative of the row it amends; both
  rows are dropped). Use these for totals;
- ``committees.csv`` — one row per committee with totals from the current view;
- ``provenance.csv`` — one row per source file.

and ``data/audit/source-repairs.csv`` and ``data/audit/amendments.csv``.
Statement-level tables are built by ``scripts/statements.py``.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import pandas as pd

from . import config, names, schema
from .fetch import add_year_args, select_years
from .logging_setup import get_logger
from .parsers import city_export

log = get_logger(__name__)

# A transaction dated outside this window around election day, or long after the
# statement it is on was filed, has a mistyped year (2917, 1923, 2027 on a 2026
# report): its date is kept in transaction_date_as_filed and blanked in
# transaction_date and days_before_election.
MAX_DAYS_BEFORE_ELECTION = 3 * 365
MAX_DAYS_AFTER_ELECTION = 2 * 365
MAX_DAYS_AFTER_FILING = 180


def money(s: pd.Series) -> pd.Series:
    t = s.fillna("").str.replace(r"[$,\s]", "", regex=True)
    t = t.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
    return pd.to_numeric(t.replace("", np.nan)).round(2)


def iso_date(s: pd.Series) -> pd.Series:
    """MM/DD/YYYY or YYYY-MM-DD[ hh:mm:ss] → YYYY-MM-DD; 'Invalid Date' and blanks → NA."""
    t = s.fillna("").str.strip().replace({"Invalid Date": ""})
    a = pd.to_datetime(t, format="%m/%d/%Y", errors="coerce")
    b = pd.to_datetime(t.str[:10], format="%Y-%m-%d", errors="coerce")
    return a.fillna(b).dt.strftime("%Y-%m-%d").astype("string")


def boolean(s: pd.Series) -> pd.Series:
    return (
        s.fillna("").str.strip().str.lower().map({"true": True, "false": False}).astype("boolean")
    )


def as_int(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.fillna("").replace("", np.nan)).astype("Int64")


def _common(df: pd.DataFrame, year: int) -> pd.DataFrame:
    out = pd.DataFrame(
        {
            "election_year": year,
            "election_date": config.election_date(year).isoformat(),
            "committee_number": df.CommitteeNumber.str.strip(),
            "committee_name_as_filed": df.Committee.map(names.clean_part),
            "committee_type": df.Type.str.strip(),
            "candidate_name": df.Candidate.map(names.clean_part),
            "statement_id": as_int(df.StatementID),
            "report": df.OfficialFiling.str.strip(),
            "filing_date": iso_date(df.FilingDate),
            "transaction_date_as_filed": iso_date(df.TransactionDate),
        }
    )
    out["committee_type_code"] = out.committee_number.str.extract(r"^\d{4}-([A-Z]{3})-")[0]
    filed = pd.to_datetime(out.transaction_date_as_filed)
    days = (pd.Timestamp(config.election_date(year)) - filed).dt.days
    late = (filed - pd.to_datetime(out.filing_date)).dt.days > MAX_DAYS_AFTER_FILING
    ok = days.between(-MAX_DAYS_AFTER_ELECTION, MAX_DAYS_BEFORE_ELECTION) & ~late
    out["transaction_date"] = out.transaction_date_as_filed.where(ok)
    out["days_before_election"] = days.where(ok).astype("Int64")
    return out


def statement_amended_dates(years: list[int]) -> pd.Series:
    """statement_id → the date the city records the statement as amended (rarely set)."""
    parts = []
    for y in years:
        for kind in city_export.COLUMNS:
            raw, _ = city_export.read(y, kind)
            parts.append(
                pd.DataFrame(
                    {"statement_id": as_int(raw.StatementID), "d": iso_date(raw.AmendedDate)}
                )
            )
    return pd.concat(parts).dropna().groupby("statement_id").d.max().rename("amended_date")


def contributions_frame(raw: pd.DataFrame, year: int) -> pd.DataFrame:
    out = _common(raw, year)
    anon = boolean(raw.Anonymous).fillna(False)
    nm = pd.DataFrame(
        [
            names.person_or_org(f, la, a)
            for f, la, a in zip(raw.FirstName, raw.LastName, anon, strict=True)
        ]
    )
    out = out.assign(
        contribution_id=as_int(raw.ContributionID),
        amends_contribution_id=as_int(raw.AmendsContributionID),
        contributor_last_name_as_filed=raw.LastName,
        contributor_first_name_as_filed=raw.FirstName,
        contributor_name=nm.name.values,
        contributor_name_std=nm.name_std.values,
        contributor_first_name_std=nm.first_name_std.values,
        contributor_last_name_std=nm.last_name_std.values,
        is_organization=nm.is_organization.astype("boolean").values,
        is_anonymous=anon,
        is_from_candidate=boolean(raw.FromCandidate),
        contribution_type=raw.ContributionType.str.strip(),
        amount=money(raw.Contribution),
        match_submitted_amount=money(raw.MatchAmount),
        ytd_amount=money(raw.YTDAmount),
    )
    return out


def expenditures_frame(raw: pd.DataFrame, year: int) -> pd.DataFrame:
    out = _common(raw, year)
    out = out.assign(
        expenditure_id=as_int(raw.ExpenditureID),
        amends_expenditure_id=as_int(raw.AmendsExpenditureID),
        payee_last_name_as_filed=raw.LastName,
        payee_first_name_as_filed=raw.FirstName,
        payee_name=[
            names.payee_name(f, la) for f, la in zip(raw.FirstName, raw.LastName, strict=True)
        ],
        purpose=raw.Purpose.map(names.clean_part),
        amount=money(raw.Expenditure),
    )
    return out


def resolve_amendments(df: pd.DataFrame, id_col: str, amends_col: str, kind: str):
    """Flag superseded rows and drop them (and reversal pairs) for the current view.

    Every amended row is dropped. The amending row is kept, unless it is the exact
    negative of the row it amends (a reversal: both go) or is itself amended. So in
    a chain A <- B <- C only C can remain, and A <- B <- -B leaves nothing.

    Returns (as_filed, current, log rows)."""
    df = df.copy()
    links = df.loc[df[amends_col].notna(), [id_col, amends_col, "amount"]]
    rows = df.set_index(id_col)
    superseded_by = dict(zip(links[amends_col], links[id_col], strict=True))
    df["is_superseded"] = df[id_col].isin(superseded_by.keys())
    df["superseded_by"] = df[id_col].map(superseded_by).astype("Int64")
    reversal_ids, log_rows = set(), []
    for new_id, old_id, amt in links.itertuples(index=False):
        old_amt = rows.amount.get(old_id, np.nan)
        is_rev = bool(pd.notna(old_amt) and old_amt != 0 and round(amt + old_amt, 2) == 0)
        if is_rev:
            reversal_ids.add(new_id)
        row = rows.loc[new_id]
        log_rows.append(
            dict(
                kind=kind,
                election_year=row.election_year,
                committee_number=row.committee_number,
                statement_id=row.statement_id,
                amended_id=old_id,
                amending_id=new_id,
                amended_amount=old_amt,
                amending_amount=amt,
                treatment="reversal: both rows dropped"
                if is_rev
                else ("deletion: amendment of 0 replaces the row" if amt == 0 else "replacement"),
            )
        )
    current = df[~df.is_superseded & ~df[id_col].isin(reversal_ids)].drop(
        columns=["is_superseded", "superseded_by"]
    )
    return df, current, log_rows


def canonical_committee_names(*frames: pd.DataFrame) -> dict[str, str]:
    """One name per committee number: the most frequent spelling, ties to the latest filing."""
    allf = pd.concat(
        [f[["committee_number", "committee_name_as_filed", "filing_date"]] for f in frames]
    )
    g = (
        allf.groupby(["committee_number", "committee_name_as_filed"])
        .agg(n=("filing_date", "size"), last=("filing_date", "max"))
        .reset_index()
        .sort_values(["committee_number", "n", "last"], ascending=[True, False, False])
    )
    return dict(
        g.drop_duplicates("committee_number")[
            ["committee_number", "committee_name_as_filed"]
        ].values
    )


def committees_table(c: pd.DataFrame, e: pd.DataFrame, names_map: dict[str, str]) -> pd.DataFrame:
    keys = ["election_year", "committee_number"]
    meta = (
        pd.concat([c, e])[keys + ["committee_type", "committee_type_code", "candidate_name"]]
        .assign(candidate_name=lambda d: d.candidate_name.replace("", np.nan))
        .groupby(keys)
        .agg(
            committee_type=("committee_type", "first"),
            committee_type_code=("committee_type_code", "first"),
            candidate_name=("candidate_name", "first"),
        )
        .reset_index()
    )
    ct = c.pivot_table(
        index=keys, columns="contribution_type", values="amount", aggfunc="sum", fill_value=0
    )
    ct.columns = [f"contributions_{t.lower().replace('-', '_')}" for t in ct.columns]
    agg_c = c.groupby(keys).agg(
        n_contributions=("amount", "size"),
        contributions_total=("amount", "sum"),
        match_submitted_total=("match_submitted_amount", "sum"),
        n_statements_with_contributions=("statement_id", "nunique"),
        first_contribution_date=("transaction_date", "min"),
        last_contribution_date=("transaction_date", "max"),
    )
    agg_e = e.groupby(keys).agg(
        n_expenditures=("amount", "size"),
        expenditures_total=("amount", "sum"),
        first_expenditure_date=("transaction_date", "min"),
        last_expenditure_date=("transaction_date", "max"),
    )
    t = meta.set_index(keys).join(agg_c).join(ct).join(agg_e).reset_index()
    t["committee_name"] = t.committee_number.map(names_map)
    for col in (
        "contributions_monetary",
        "contributions_in_kind",
        "contributions_loan",
        "contributions_reimbursement",
    ):
        if col not in t:
            t[col] = 0.0
    for col in t.columns:
        if col.startswith(("contributions_", "expenditures_total", "match_submitted")):
            t[col] = t[col].fillna(0).round(2)
        if col.startswith("n_"):
            t[col] = t[col].fillna(0).astype(int)
    t["election_date"] = t.election_year.map(lambda y: config.election_date(y).isoformat())
    return t[schema.COMMITTEE_COLUMNS].sort_values(keys).reset_index(drop=True)


def build(years: list[int]) -> dict[str, pd.DataFrame]:
    manifest = (
        json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {"files": {}}
    )
    cs, es, repairs, prov = [], [], [], []
    for y in years:
        for kind, frame, bucket in (
            ("contributions", contributions_frame, cs),
            ("expenditures", expenditures_frame, es),
        ):
            raw, rep = city_export.read(y, kind)
            repairs += rep
            bucket.append(frame(raw, y))
            key = f"city-exports/{y}-{kind}.csv"
            m = manifest["files"].get(key, {})
            prov.append(
                dict(
                    dataset=kind,
                    election_year=y,
                    source_file=key,
                    source_url=m.get("url"),
                    request=json.dumps(m.get("form")) if m.get("form") else None,
                    retrieved_at=m.get("retrieved_at"),
                    checked_at=m.get("checked_at"),
                    sha256=m.get("sha256"),
                    n_rows=len(raw),
                    repairs="; ".join(f"{r['repair']} ({r['rows']})" for r in rep) or None,
                )
            )
    c_all, e_all = pd.concat(cs, ignore_index=True), pd.concat(es, ignore_index=True)
    names_map = canonical_committee_names(c_all, e_all)
    for f in (c_all, e_all):
        f.insert(3, "committee_name", f.committee_number.map(names_map))
    c_filed, c_cur, c_log = resolve_amendments(
        c_all, "contribution_id", "amends_contribution_id", "contributions"
    )
    e_filed, e_cur, e_log = resolve_amendments(
        e_all, "expenditure_id", "amends_expenditure_id", "expenditures"
    )
    out = {
        "contributions-as-filed": c_filed[schema.CONTRIBUTION_FILED_COLUMNS],
        "contributions": c_cur[schema.CONTRIBUTION_COLUMNS],
        "expenditures-as-filed": e_filed[schema.EXPENDITURE_FILED_COLUMNS],
        "expenditures": e_cur[schema.EXPENDITURE_COLUMNS],
        "committees": committees_table(c_cur, e_cur, names_map),
        "provenance": pd.DataFrame(prov),
    }
    sort = {
        "contributions": ["election_year", "committee_number", "statement_id", "contribution_id"],
        "expenditures": ["election_year", "committee_number", "statement_id", "expenditure_id"],
    }
    for k in list(out):
        base = k.replace("-as-filed", "")
        if base in sort:
            out[k] = out[k].sort_values(sort[base]).reset_index(drop=True)
    schema.validate(out)
    audit_tables = {
        "source-repairs": pd.DataFrame(repairs, columns=["year", "kind", "repair", "rows"]),
        "amendments": pd.DataFrame(c_log + e_log),
    }
    return out | {"_audit": audit_tables}


def write(tables: dict[str, pd.DataFrame]) -> None:
    config.DATASET.mkdir(parents=True, exist_ok=True)
    config.AUDIT.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        if name == "_audit":
            for an, adf in df.items():
                adf.to_csv(config.AUDIT / f"{an}.csv", index=False, lineterminator="\n")
            continue
        df.to_csv(config.DATASET / f"{name}.csv", index=False, lineterminator="\n")
        log.info(
            "wrote", file=str(config.display_path(config.DATASET / f"{name}.csv")), rows=len(df)
        )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    add_year_args(p)
    args = p.parse_args(argv)
    years = select_years(args)
    if years != config.YEARS:
        log.warning(
            "partial build: the published tables cover only the selected years", years=years
        )
    write(build(years))
    return 0


if __name__ == "__main__":
    sys.exit(main())
