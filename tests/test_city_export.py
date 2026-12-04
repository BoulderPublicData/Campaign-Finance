import pytest

from scripts.parsers import city_export

C_HEADER = ",".join(city_export.CONTRIBUTION_COLUMNS)
E_HEADER = ",".join(city_export.EXPENDITURE_COLUMNS) + ","  # the city's trailing empty column


def c_row(committee="Friends of Example", cid="1"):
    return (
        f"10,{committee},Official Candidate Committee,2026-OCC-001,Pat Example,09/01/2026,,"
        f"42nd day before election,08/30/2026,Doe,Jim,$100.00,Monetary,False,False,$100.00,$100.00,,{cid}"
    )


def test_split_record_is_joined_and_counted():
    split = c_row('"Committee For Example";\r\n"C.F.E"', "2")
    text = "\n".join([C_HEADER, c_row(), split, c_row(cid="3")]) + "\n"
    df, repairs = city_export.parse_text(text, "contributions", 2026)
    assert len(df) == 3
    assert df.loc[1, "Committee"] == "Committee For Example; C.F.E"
    assert df.loc[1, "ContributionID"] == "2"
    assert df.loc[1, "Contribution"] == "$100.00"
    assert repairs == [dict(year=2026, kind="contributions", repair="split record joined", rows=1)]


def test_expenditure_trailing_header_column_dropped():
    row = (
        "11,Friends of Example,Official Candidate Committee,2015-OCC-001,Pat Example,09/01/2015,"
        'Invalid Date,42nd day before election,08/30/2015,Print Shop,,$5.00,Print "bookmark" cards,,7'
    )
    df, repairs = city_export.parse_text(E_HEADER + "\n" + row + "\n", "expenditures", 2015)
    assert list(df.columns) == city_export.EXPENDITURE_COLUMNS
    assert df.loc[0, "Purpose"] == 'Print "bookmark" cards'
    assert repairs[0]["repair"] == "empty last header column dropped"


def test_unexpected_shape_fails_loudly():
    text = C_HEADER + "\n" + "10,too,few,fields\n"
    with pytest.raises(city_export.ExportFormatError):
        city_export.parse_text(text, "contributions", 2026)


def test_unexpected_header_fails_loudly():
    with pytest.raises(city_export.ExportFormatError):
        city_export.parse_text("A,B,C\n1,2,3\n", "contributions", 2026)
