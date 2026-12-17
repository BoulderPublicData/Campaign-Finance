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
    doc = _documented()["committee-crosswalk.csv"]
    header = (config.DATASET / "committee-crosswalk.csv").read_text().splitlines()[0]
    assert list(doc) == header.split(",")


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
    for csv, cols in (
        ("contributions-as-filed.csv", schema.CONTRIBUTION_COLUMNS),
        ("expenditures-as-filed.csv", schema.EXPENDITURE_COLUMNS),
    ):
        header = (config.DATASET / csv).read_text().splitlines()[0].split(",")
        assert header == cols + ["is_superseded", "superseded_by"]
