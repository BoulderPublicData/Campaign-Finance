"""
Central configuration: paths, years, and HTTP settings.

Every module that needs a path or an HTTP setting imports it from here, so
"where do I look up X" has one answer. Read this file first when adding a
module: the constant you need probably exists already.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
# CAMPAIGN_FINANCE_DATA_DIR points every data path at a copy of data/ outside
# the working tree, so a long run can be committed once at the end (AGENTS.md §3a).
DATA = Path(os.environ.get("CAMPAIGN_FINANCE_DATA_DIR", REPO_ROOT / "data")).resolve()

ORIGINAL = DATA / "original"  # immutable raw downloads + manifest.json
EXPORTS = ORIGINAL / "city-exports"  # {year}-{contributions|expenditures}.csv
STATEMENTS = ORIGINAL / "statement-reports"  # {year}/{statement_id}.html
MANIFEST = ORIGINAL / "manifest.json"

PROCESSED = DATA / "processed"
DATASET = PROCESSED / "campaign-finance"  # the published tables
AUDIT = DATA / "audit"
LOOKUPS = DATA / "lookups"  # hand-maintained reference tables

CERTS = REPO_ROOT / "scripts" / "certs"


def display_path(path: Path) -> Path:
    """``path`` as shown to people: repo-relative, or ``data/...`` when
    ``CAMPAIGN_FINANCE_DATA_DIR`` puts it outside the repo."""
    path = Path(path)
    try:
        return path.relative_to(REPO_ROOT)
    except ValueError:
        pass
    try:
        return Path("data") / path.relative_to(DATA)
    except ValueError:
        return path


# ---------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------

FIRST_YEAR = 2015
LAST_YEAR = 2026
YEARS = list(range(FIRST_YEAR, LAST_YEAR + 1))


def election_date(year: int) -> date:
    """Boulder's city elections fall on the first Tuesday after the first
    Monday of November, in odd years (coordinated) and even years (general)."""
    d = date(year, 11, 1)
    while d.weekday() != 0:  # Monday
        d += timedelta(days=1)
    return d + timedelta(days=1)


def election_type(year: int) -> str:
    """``general`` in even years, ``coordinated`` in odd years — the same
    vocabulary as BoulderPublicData/Election-Results."""
    return "general" if year % 2 == 0 else "coordinated"


def election_key(year: int) -> str:
    """Election-Results' key, e.g. ``2025-coordinated``."""
    return f"{year}-{election_type(year)}"


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

CITY_APP = "https://webapps.bouldercolorado.gov/election/"
HTTP_TIMEOUT = 120  # seconds
HTTP_RETRY_ATTEMPTS = 5
HTTP_DELAY = float(os.environ.get("CAMPAIGN_FINANCE_HTTP_DELAY", "0.5"))  # between report pages
HTTP_USER_AGENT = (
    "Campaign-Finance-Pipeline/0.1 "
    "(+https://github.com/BoulderPublicData/Campaign-Finance) "
    "research/civic-data"
)
# The city's server sends an incomplete certificate chain (no intermediate).
# The missing public intermediate is vendored here and appended to the
# system/certifi trust store; verification is never turned off.
CITY_INTERMEDIATE_CERT = CERTS / "digicert-global-g2-tls-rsa-sha256-2020-ca1.pem"
