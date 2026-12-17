"""Invariants of the committed tables. Skipped when they are not on disk."""

import pandas as pd
import pytest

from scripts import config

D = config.DATASET


def load(name):
    p = D / f"{name}.csv"
    if not p.exists():
        pytest.skip(f"{name}.csv not built")
    return pd.read_csv(p, low_memory=False)


def test_ids_unique_and_current_is_subset_of_as_filed():
    for kind, idc in (("contributions", "contribution_id"), ("expenditures", "expenditure_id")):
        cur, filed = load(kind), load(f"{kind}-as-filed")
        assert cur[idc].is_unique and filed[idc].is_unique
        assert set(cur[idc]) <= set(filed[idc])
        assert not filed[filed.superseded_by.notna()][idc].isin(cur[idc]).any()


def test_committee_totals_equal_row_sums():
    k = load("committees").set_index("committee_number")
    c = load("contributions").groupby("committee_number").amount.sum()
    e = load("expenditures").groupby("committee_number").amount.sum()
    assert (k.contributions_total.sub(c.reindex(k.index).fillna(0)).abs() < 0.01).all()
    assert (k.expenditures_total.sub(e.reindex(k.index).fillna(0)).abs() < 0.01).all()


def test_every_year_present():
    c = load("contributions")
    assert set(c.election_year) == set(config.YEARS)


def test_statements_reconcile():
    s = pd.read_csv(config.AUDIT / "statements-reconciliation.csv")
    assert s.rows_reconcile.dropna().astype(bool).all()
    assert s.totals_reconcile.dropna().astype(bool).all()


def test_mistyped_dates_are_blank_but_kept_as_filed():
    for kind in ("contributions", "expenditures"):
        f = load(kind)
        assert f.transaction_date_as_filed.notna().all()
        kept = f.transaction_date.notna()
        assert (f.transaction_date[kept] == f.transaction_date_as_filed[kept]).all()
        assert f.days_before_election.isna().eq(~kept).all()
        assert f.days_before_election.dropna().between(-2 * 365, 3 * 365).all()


def test_crosswalk_covers_every_committee():
    x, k = load("committee-crosswalk"), load("committees")
    assert set(x.committee_number) == set(k.committee_number)
