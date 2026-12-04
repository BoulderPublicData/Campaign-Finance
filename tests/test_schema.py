import re

from scripts import config, schema
from scripts.publish import column_descriptions


def _documented():
    return column_descriptions()


def test_dictionary_documents_every_column():
    doc = _documented()
    expected = {
        "contributions.csv": schema.CONTRIBUTION_COLUMNS,
        "expenditures.csv": schema.EXPENDITURE_COLUMNS,
        "committees.csv": schema.COMMITTEE_COLUMNS,
        "statements.csv": schema.STATEMENT_COLUMNS,
    }
    for csv, cols in expected.items():
        assert list(doc[csv]) == cols, f"{csv}: dictionary and schema.py disagree"


def test_dictionary_documents_crosswalk_columns():
    from scripts import crosswalk  # noqa: F401

    doc = _documented()["committee-crosswalk.csv"]
    out = config.DATASET / "committee-crosswalk.csv"
    if out.exists():
        header = out.read_text().splitlines()[0].split(",")
        assert list(doc) == header


def test_processed_headers_match_schema():
    for csv, cols in (
        ("contributions.csv", schema.CONTRIBUTION_COLUMNS),
        ("expenditures.csv", schema.EXPENDITURE_COLUMNS),
        ("committees.csv", schema.COMMITTEE_COLUMNS),
        ("statements.csv", schema.STATEMENT_COLUMNS),
    ):
        p = config.DATASET / csv
        if p.exists():
            assert p.read_text().splitlines()[0].split(",") == cols
    p = config.DATASET / "contributions-as-filed.csv"
    if p.exists():
        assert re.split(",", p.read_text().splitlines()[0])[-2:] == [
            "is_superseded",
            "superseded_by",
        ]
