from pathlib import Path

from scripts.parsers import statement_report

FIX = Path(__file__).parent / "fixtures"


def test_candidate_report_summary_and_rows():
    p = statement_report.parse((FIX / "report-candidate.html").read_text())
    assert p["committee_name"] == "Example for Council"
    assert p["committee_number"] == "2026-OCC-099"
    this = p["summary"]["This Statement"]
    assert this == {
        "contributions": 150.0,
        "to_be_matched": 100.0,
        "match_qualify": 25.0,
        "from_candidate": 50.0,
        "expenditures": 1234.56,
    }
    assert p["summary"]["New Total"]["expenditures"] == 1734.56
    assert p["matching_funds_received"] == 1000.0
    assert p["in_kind"] == 0.0
    assert [(r["id"], r["amount"]) for r in p["contributions"]] == [(1001, 100.0), (1002, 50.0)]
    assert [(r["id"], r["amount"]) for r in p["expenditures"]] == [(2001, 1234.56)]


def test_independent_expenditure_report_has_no_summary():
    p = statement_report.parse((FIX / "report-ieo.html").read_text())
    assert p["committee_name"] == "Example Group"
    assert p["summary"] == {}
    assert p["contributions"] == []
    assert [(r["id"], r["amount"], r["amends_id"]) for r in p["expenditures"]] == [
        (5491, 945.0, None),
        (5524, 6150.0, "5490"),
    ]
