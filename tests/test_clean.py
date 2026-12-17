"""Amount and date parsing, and amendment resolution, on small hand-made frames."""

import pandas as pd

from scripts import clean


def test_money_and_dates():
    m = clean.money(pd.Series(["$1,234.50", "($5.00)", "", None, " 7 "]))
    assert m.tolist()[:2] == [1234.5, -5.0] and m.isna().tolist()[2:4] == [True, True]
    assert m.iloc[4] == 7
    d = clean.iso_date(pd.Series(["10/02/2025", "2025-10-02 13:45:00", "Invalid Date", ""]))
    assert d.tolist()[:2] == ["2025-10-02", "2025-10-02"] and d.isna().tolist()[2:] == [True, True]


def _rows(*rows):
    """rows of (id, amends, amount)."""
    return pd.DataFrame(
        [
            dict(id=i, amends=a, amount=x, election_year=2025, committee_number="c", statement_id=1)
            for i, a, x in rows
        ]
    ).astype({"amends": "Int64"})


def _current(*rows):
    filed, cur, log = clean.resolve_amendments(_rows(*rows), "id", "amends", "k")
    return sorted(cur.id), filed.set_index("id").superseded_by.dropna().to_dict(), log


def test_replacement_keeps_the_amending_row():
    cur, sup, log = _current((1, None, 50.0), (2, 1, 75.0))
    assert cur == [2] and sup == {1: 2} and log[0]["treatment"] == "replacement"


def test_reversal_drops_both_rows():
    cur, _, log = _current((1, None, 50.0), (2, 1, -50.0), (3, None, 10.0))
    assert cur == [3] and log[0]["treatment"].startswith("reversal")


def test_amendment_to_zero_deletes():
    cur, _, log = _current((1, None, 50.0), (2, 1, 0.0))
    assert cur == [2] and log[0]["treatment"].startswith("deletion")


def test_chain_keeps_only_the_last_row():
    assert _current((1, None, 5.0), (2, 1, 6.0), (3, 2, 7.0))[0] == [3]
    # filed, re-filed, then reversed: nothing remains (expenditures 2249, 2253, 2254)
    assert _current((1, None, 4.95), (2, 1, 4.95), (3, 2, -4.95))[0] == []
