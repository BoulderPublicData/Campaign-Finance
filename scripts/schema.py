"""
The published tables' columns, defined once, and their validation.

Every column is described in ``docs/data-dictionary.md``; ``tests/test_schema.py``
fails if the two drift apart. Validation (pandera) runs at the end of
``scripts/clean.py``, so a malformed table is never written.
"""

from __future__ import annotations

import pandera.pandas as pa

COMMON = [
    "election_year",
    "election_date",
    "committee_number",
    "committee_name",
    "committee_type",
    "committee_type_code",
    "candidate_name",
    "statement_id",
    "report",
    "filing_date",
    "transaction_date",
    "transaction_date_as_filed",
    "days_before_election",
]

CONTRIBUTION_COLUMNS = COMMON + [
    "contribution_id",
    "contributor_last_name_as_filed",
    "contributor_first_name_as_filed",
    "contributor_name",
    "contributor_name_std",
    "contributor_first_name_std",
    "contributor_last_name_std",
    "is_organization",
    "is_anonymous",
    "is_from_candidate",
    "contribution_type",
    "amount",
    "match_submitted_amount",
    "ytd_amount",
]

EXPENDITURE_COLUMNS = COMMON + [
    "expenditure_id",
    "payee_last_name_as_filed",
    "payee_first_name_as_filed",
    "payee_name",
    "purpose",
    "amount",
]

COMMITTEE_COLUMNS = [
    "election_year",
    "election_date",
    "committee_number",
    "committee_name",
    "committee_type",
    "committee_type_code",
    "candidate_name",
    "n_contributions",
    "contributions_total",
    "contributions_monetary",
    "contributions_in_kind",
    "contributions_loan",
    "contributions_reimbursement",
    "match_submitted_total",
    "n_statements_with_contributions",
    "first_contribution_date",
    "last_contribution_date",
    "n_expenditures",
    "expenditures_total",
    "first_expenditure_date",
    "last_expenditure_date",
]

STATEMENT_COLUMNS = [
    "statement_id",
    "election_year",
    "committee_number",
    "committee_name",
    "report",
    "filing_date",
    "amended_date",
    "date_submitted",
    "n_contribution_rows",
    "n_expenditure_rows",
    "contributions_rows_total",
    "expenditures_rows_total",
    "reported_contributions",
    "reported_expenditures",
    "reported_to_be_matched",
    "reported_match_qualify",
    "reported_from_candidate",
    "reported_in_kind",
    "reported_matching_funds_received",
    "reported_new_total_contributions",
    "reported_new_total_expenditures",
    "has_summary",
]

# The as-filed tables add the amendment links to the current tables' columns.
CONTRIBUTION_FILED_COLUMNS = CONTRIBUTION_COLUMNS + ["amends_contribution_id", "superseded_by"]
EXPENDITURE_FILED_COLUMNS = EXPENDITURE_COLUMNS + ["amends_expenditure_id", "superseded_by"]

CONTRIBUTION_TYPES = ["Monetary", "In-Kind", "Loan", "Reimbursement"]
TYPE_CODES = {
    "OCC": "Official Candidate Committee",
    "UCC": "Unofficial Candidate Committee",
    "ISC": "Issue Committee",
    "BMC": "Ballot Measure Committee",
    "IEO": "Independent Expenditure Only",
}
COMMITTEE_TYPES = list(TYPE_CODES.values())
_YEAR = pa.Column(int, pa.Check.in_range(2014, 2100))
_DATE = pa.Column("string", pa.Check.str_matches(r"^\d{4}-\d{2}-\d{2}$"), nullable=True)
_CNUM = pa.Column(str, pa.Check.str_matches(r"^\d{4}-(OCC|UCC|ISC|BMC|IEO)-\d{3}$"))


def _common_checks() -> dict:
    return {
        "election_year": _YEAR,
        "committee_number": _CNUM,
        "committee_name": pa.Column(str, pa.Check.str_length(min_value=1)),
        "committee_type": pa.Column(str, pa.Check.isin(COMMITTEE_TYPES)),
        "statement_id": pa.Column("Int64", nullable=False),
        "filing_date": _DATE,
        "transaction_date": _DATE,
        "amount": pa.Column(float, nullable=False),
    }


CONTRIBUTIONS = pa.DataFrameSchema(
    {
        **_common_checks(),
        "contribution_id": pa.Column("Int64", unique=True),
        "contribution_type": pa.Column(str, pa.Check.isin(CONTRIBUTION_TYPES)),
        "match_submitted_amount": pa.Column(float, nullable=True),
    },
)
EXPENDITURES = pa.DataFrameSchema(
    {**_common_checks(), "expenditure_id": pa.Column("Int64", unique=True)},
)
COMMITTEES = pa.DataFrameSchema(
    {
        "election_year": _YEAR,
        "committee_number": pa.Column(str, unique=True),
        "committee_name": pa.Column(str),
    },
)


def validate(tables: dict) -> None:
    for name, sch in (
        ("contributions", CONTRIBUTIONS),
        ("contributions-as-filed", CONTRIBUTIONS),
        ("expenditures", EXPENDITURES),
        ("expenditures-as-filed", EXPENDITURES),
        ("committees", COMMITTEES),
    ):
        if name in tables:
            sch.validate(tables[name], lazy=True)
