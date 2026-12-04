import pandas as pd
import pytest

from scripts import config
from scripts.parsers import city_export
from scripts.sources import Export, election_id


def test_election_id_and_dates():
    assert election_id(2015) == 14 and election_id(2026) == 25
    assert config.election_date(2025).isoformat() == "2025-11-04"
    assert config.election_date(2026).isoformat() == "2026-11-03"
    assert config.election_date(2015).isoformat() == "2015-11-03"
    assert config.election_key(2023) == "2023-coordinated"
    assert Export(2026, "contributions").form == {
        "exportType": "Contribution",
        "electionID": "25",
        "committeeID": "-1",
    }


@pytest.mark.parametrize("year", config.YEARS)
def test_committee_numbers_match_election_year(year):
    """The electionID = year - 2001 mapping is right: every committee number starts with the year."""
    p = config.EXPORTS / f"{year}-contributions.csv"
    if not p.exists():
        pytest.skip("exports not fetched")
    for kind in ("contributions", "expenditures"):
        df, _ = city_export.read(year, kind)
        assert df.CommitteeNumber.str[:4].eq(str(year)).all()


def test_manifest_lists_every_original():
    if not config.MANIFEST.exists():
        pytest.skip("no manifest")
    import json

    m = json.loads(config.MANIFEST.read_text())["files"]
    on_disk = {
        str(p.relative_to(config.ORIGINAL))
        for p in config.ORIGINAL.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    }
    assert on_disk == set(m)
    assert all(pd.notna(e["sha256"]) for e in m.values())
