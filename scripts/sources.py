"""
Source registry: what the pipeline downloads, and from where.

The City of Boulder runs one campaign-finance web app for every city election
since 2014 (``webapps.bouldercolorado.gov/election/``). Two kinds of source
come from it:

1. **Exports** — one CSV per election year and kind (contributions,
   expenditures), returned by a POST to ``election{Contributions|Expenditures}.php``
   with ``electionID = year - 2001``. The public filings page
   (https://bouldercolorado.gov/elections/election-committee-filings) embeds
   the app; the app's "export" buttons call these endpoints.
2. **Statement reports** — one HTML page per filed statement
   (``report.php?report=CandE&statementID=N``). Each lists the statement's
   rows and, for committees, the city's own "This Statement" totals. The
   pipeline uses them only to reconcile the exports (``scripts/reconcile.py``).

The statement IDs to fetch are read from the exports, so a statement with no
rows in either export (a "no activity" report) is not fetched.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import config

KINDS = ("contributions", "expenditures")
_EXPORT_ENDPOINT = {
    "contributions": "electionContributions.php",
    "expenditures": "electionExpenditures.php",
}
_EXPORT_TYPE = {"contributions": "Contribution", "expenditures": "Expenditure"}


def election_id(year: int) -> int:
    """The app's electionID. Checked for 2014-2026: every committee number in
    each year's export starts with that year (``tests/test_sources.py``)."""
    return year - 2001


@dataclass(frozen=True)
class Export:
    year: int
    kind: str  # contributions | expenditures

    @property
    def url(self) -> str:
        return config.CITY_APP + _EXPORT_ENDPOINT[self.kind]

    @property
    def form(self) -> dict[str, str]:
        return {
            "exportType": _EXPORT_TYPE[self.kind],
            "electionID": str(election_id(self.year)),
            "committeeID": "-1",  # every committee
        }

    @property
    def path(self):
        return config.EXPORTS / f"{self.year}-{self.kind}.csv"

    @property
    def key(self) -> str:
        """Manifest key: path relative to data/original/."""
        return f"city-exports/{self.year}-{self.kind}.csv"


@dataclass(frozen=True)
class StatementReport:
    year: int
    statement_id: int

    @property
    def url(self) -> str:
        return f"{config.CITY_APP}report.php?report=CandE&statementID={self.statement_id}"

    @property
    def path(self):
        return config.STATEMENTS / str(self.year) / f"{self.statement_id}.html"

    @property
    def key(self) -> str:
        return f"statement-reports/{self.year}/{self.statement_id}.html"


def exports(years=None) -> list[Export]:
    return [Export(y, k) for y in (years or config.YEARS) for k in KINDS]
