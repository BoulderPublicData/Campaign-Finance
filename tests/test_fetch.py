"""The fetch step never stores the city's database-error page."""

import pytest

from scripts import fetch

OUTAGE = (
    b"<html>City of Boulder Election Report Connection could not be established."
    b" Array ( [0] => Array ( [SQLSTATE] => 28000 ) )</html>"
)


class Src:
    key = "test-file"
    url = "https://example.invalid/election/report.php"

    def __init__(self, path):
        self.path = path


def test_outage_page_is_not_stored(tmp_path):
    src = Src(tmp_path / "f.html")
    src.path.write_bytes(b"old")
    m = {"files": {}}
    with pytest.raises(fetch.CitySiteDown):
        fetch._store(m, src, OUTAGE, {})
    assert src.path.read_bytes() == b"old"
    assert m == {"files": {}}


def test_normal_body_is_stored(tmp_path):
    src = Src(tmp_path / "f.csv")
    m = {"files": {}}
    assert fetch._store(m, src, b"StatementID,Amount\n1,2\n", {}) == "new"
    assert src.path.exists() and m["files"]["test-file"]["bytes"] == 23
