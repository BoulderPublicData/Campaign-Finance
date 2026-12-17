"""SQLite column types are declared, not guessed from the first rows."""

import io

import pandas as pd

from scripts import publish

CSV = """statement_id,amends_contribution_id,amount,total,is_anonymous,votes,note
1,,10.5,100.0,False,,a
2,14774,2.0,200.0,True,10810,
"""


def test_sqlite_types():
    df = pd.read_csv(io.StringIO(CSV)).convert_dtypes()
    assert publish.sqlite_types(df) == {
        "statement_id": int,
        "amends_contribution_id": int,  # blank in the first rows: still INTEGER
        "amount": float,
        "total": float,  # whole dollars: still REAL, so division is not truncated
        "is_anonymous": int,
        "votes": int,
        "note": str,
    }
