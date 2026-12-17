# Data dictionary

Every column of every published table in `data/processed/campaign-finance/`. The column
lists are defined once in [`scripts/schema.py`](../scripts/schema.py);
`tests/test_schema.py` fails if this file and the code drift apart. The Datasette
metadata reads its column descriptions from the tables below.

Conventions:

- Dates are ISO `YYYY-MM-DD`. Money is US dollars with cents. Booleans are written
  `True` / `False`. A blank cell is missing.
- `*_as_filed` columns hold exactly what the filer typed, with spaces trimmed.
  Cleaned columns sit beside them; nothing is overwritten.
- `election_year` is the year of the city election the committee registered for
  (the city's `electionID`). The city holds an election every November: odd years
  are coordinated elections, even years general elections.

## 1. Sources

All data comes from the City of Boulder's election finance app, which the city's
[Election Committee Filings](https://bouldercolorado.gov/elections/election-committee-filings)
page embeds:

| Source | What | Where it lands |
|---|---|---|
| Contributions export | `POST electionContributions.php` with `electionID = year − 2001` | `data/original/city-exports/{year}-contributions.csv` |
| Expenditures export | `POST electionExpenditures.php`, same parameters | `data/original/city-exports/{year}-expenditures.csv` |
| Statement reports | `GET report.php?report=CandE&statementID=N`, one page per statement | `data/original/statement-reports/{year}/{N}.html` |

`data/original/manifest.json` records each file's URL, request, size, SHA-256,
`retrieved_at` and `checked_at`. `provenance.csv` repeats that for the exports, with the
row count and any repairs.

**What the sources do not have.** The exports carry no addresses, occupations or
employers for any year. The filed reports may; this dataset does not include them.
Committee officers and contact people (on the Statements of Organization) are not
included either.

## 2. `contributions.csv`

One row per contribution reported, in the **current** view: a row that a later
amendment replaced is dropped, and so is a reversal pair (see §8). Use this table for
totals. `contributions-as-filed.csv` has the same columns plus `is_superseded` and
`superseded_by`, and keeps every row the city publishes.

| Column | Type | Description |
|---|---|---|
| `election_year` | integer | Year of the city election the committee registered for |
| `election_date` | date | That election's date (first Tuesday after the first Monday of November) |
| `committee_number` | text | The city's committee ID, `YYYY-TTT-NNN`; `TTT` is the committee type code (§4). Unique within the dataset |
| `committee_name` | text | One name per committee: the most frequent spelling in the filings |
| `committee_name_as_filed` | text | The committee name on this row, as the export spells it (cleaned as in §7). So far every committee uses one spelling, so it equals `committee_name` |
| `committee_type` | text | Official Candidate Committee, Unofficial Candidate Committee, Issue Committee, Ballot Measure Committee, or Independent Expenditure Only |
| `committee_type_code` | text | OCC, UCC, ISC, BMC or IEO, from the committee number |
| `candidate_name` | text | For candidate committees, the candidate's legal name as the city records it. Ballot spellings are in the crosswalk |
| `statement_id` | integer | The city's ID for the filed statement (report) this row is on; joins to `statements.csv` |
| `report` | text | Which required report the statement is, e.g. "42nd day before election", "Additional Matching Funds", "30th day after election" |
| `filing_date` | date | Date the statement was filed |
| `amended_date` | date | Date the statement was amended, when the city records one |
| `transaction_date` | date | Date of the contribution, as filed. About 40 rows carry a mistyped year (2115, 1993) and are kept as filed |
| `days_before_election` | integer | `election_date` minus `transaction_date`; negative after the election |
| `contribution_id` | integer | The city's ID for this row; unique. Contribution and expenditure IDs are separate sequences that share values |
| `amends_contribution_id` | integer | When this row amends an earlier one, that row's ID. The amended row is only in the as-filed table |
| `contributor_last_name_as_filed` | text | Last-name field as filed. Organizations are often typed here, or split across both fields |
| `contributor_first_name_as_filed` | text | First-name field as filed |
| `contributor_name` | text | Cleaned display name: "First Last" for a person; the organization's name, joined from both fields without repetition; "Anonymous" |
| `contributor_name_std` | text | Standardized name: `contributor_first_name_std` + `contributor_last_name_std` for a person; the shorter form of an organization's name. Not a person ID (§7) |
| `contributor_first_name_std` | text | Formal given name: nickname mapped (Jim → James), initials and suffixes dropped (§7). Blank for organizations |
| `contributor_last_name_std` | text | Last name, cleaned, suffixes (Jr, Sr, III …) dropped. Blank for organizations |
| `is_organization` | boolean | Heuristic: the name looks like a business, group or government (§7) |
| `is_anonymous` | boolean | The filer marked the gift anonymous. A few unmarked rows are named "Anonymous" in `contributor_name` |
| `is_from_candidate` | boolean | The filer marked the gift as from the candidate (own money) |
| `contribution_type` | text | Monetary, In-Kind, Loan, or Reimbursement |
| `amount` | number | Amount in dollars. Negative amounts are refunds or corrections as filed |
| `match_submitted_amount` | number | Part of the gift the committee submitted for city matching funds (the report's "To Be Matched"). Not the match paid; matching applies to candidate committees in odd-year elections and 2026 |
| `ytd_amount` | number | The contributor's year-to-date total to this committee, as filed |

### 2a. `contributions-as-filed.csv`

The columns of `contributions.csv`, then:

| Column | Type | Description |
|---|---|---|
| `is_superseded` | boolean | A later row amends this one |
| `superseded_by` | integer | The amending row's `contribution_id` |

## 3. `expenditures.csv`

One row per expenditure reported, in the current view (§8). `expenditures-as-filed.csv`
keeps every row, with `is_superseded` and `superseded_by` (the amending row's
`expenditure_id`). The first 14 columns are as in §2.

| Column | Type | Description |
|---|---|---|
| `election_year` | integer | As in §2 |
| `election_date` | date | As in §2 |
| `committee_number` | text | As in §2 |
| `committee_name` | text | As in §2 |
| `committee_name_as_filed` | text | As in §2 |
| `committee_type` | text | As in §2 |
| `committee_type_code` | text | As in §2 |
| `candidate_name` | text | As in §2 |
| `statement_id` | integer | As in §2 |
| `report` | text | As in §2; independent expenditures are filed as "Independent Expenditure" |
| `filing_date` | date | As in §2 |
| `amended_date` | date | As in §2 (the expenditure export writes "Invalid Date" when there is none; it becomes blank) |
| `transaction_date` | date | Date of the expenditure, as filed; about 15 rows carry a mistyped year (2917, 1923) |
| `days_before_election` | integer | As in §2 |
| `expenditure_id` | integer | The city's ID for this row; unique |
| `amends_expenditure_id` | integer | As `amends_contribution_id` |
| `payee_last_name_as_filed` | text | Last-name field as filed; most payees are businesses typed here |
| `payee_first_name_as_filed` | text | First-name field as filed |
| `payee_name` | text | Cleaned payee name, both fields joined without repetition |
| `purpose` | text | Purpose as filed, cleaned of extra spaces |
| `amount` | number | Amount in dollars. Negative amounts are refunds or corrections as filed |

### 3a. `expenditures-as-filed.csv`

The columns of `expenditures.csv`, then:

| Column | Type | Description |
|---|---|---|
| `is_superseded` | boolean | A later row amends this one |
| `superseded_by` | integer | The amending row's `expenditure_id` |

## 4. `committees.csv`

One row per committee, with totals from the current tables.

| Column | Type | Description |
|---|---|---|
| `election_year` | integer | As in §2 |
| `election_date` | date | As in §2 |
| `committee_number` | text | As in §2; the key |
| `committee_name` | text | As in §2 |
| `committee_type` | text | As in §2 |
| `committee_type_code` | text | OCC official candidate; UCC unofficial candidate (a slate or endorsing group spending for several candidates); ISC issue committee (through 2018); BMC ballot measure committee (from 2019; the city's new name for issue committees); IEO independent expenditure only |
| `committee_type_label` | text | The committee type spelled out from the code; the same as `committee_type` |
| `candidate_name` | text | As in §2 |
| `n_contributions` | integer | Rows in `contributions.csv` |
| `contributions_total` | number | Sum of all contribution rows, every type |
| `contributions_monetary` | number | Sum of Monetary rows |
| `contributions_in_kind` | number | Sum of In-Kind rows |
| `contributions_loan` | number | Sum of Loan rows |
| `contributions_reimbursement` | number | Sum of Reimbursement rows |
| `match_submitted_total` | number | Sum of `match_submitted_amount` |
| `n_statements_with_contributions` | integer | Statements with at least one contribution row |
| `first_contribution_date` | date | Earliest `transaction_date` among contributions. A mistyped year on one row shows here (§2) |
| `last_contribution_date` | date | Latest `transaction_date` among contributions |
| `n_expenditures` | integer | Rows in `expenditures.csv` |
| `expenditures_total` | number | Sum of expenditure rows |
| `first_expenditure_date` | date | Earliest expenditure date |
| `last_expenditure_date` | date | Latest expenditure date |

## 5. `committee-crosswalk.csv`

What each committee campaigned on, one row per committee × target, with results joined
from [BoulderPublicData/Election-Results](https://github.com/BoulderPublicData/Election-Results)
at a pinned commit. Hand-maintained in `data/lookups/committee-crosswalk.csv`; every
committee appears at least once. A committee that took positions on three measures has
three rows.

Slate (UCC) and independent-expenditure (IEO) committees get one `candidate` (or
`measure`) row per target that a cited source confirms, with a note saying it is a slate
endorsement or an independent expenditure. Where no source confirms the targets, the
committee keeps a single `slate`, `independent_expenditure` or `none` row with status
`unknown`. `scripts/crosswalk.py` rejects a lookup row that breaks these rules (see
`row_problems` there).

**Summing money by target double-counts.** A committee's totals belong to the committee,
not to any one of its targets. Adding `committees.csv` totals over crosswalk rows counts a
multi-target committee once per target (for example a slate that backed four candidates).
Divide by the committee's number of rows, or keep to committees with one row, when you
need money per candidate or measure.

| Column | Type | Description |
|---|---|---|
| `election_year` | integer | As in §2 |
| `committee_number` | text | Joins to `committees.csv` |
| `committee_name` | text | As in §2 |
| `committee_type_code` | text | As in §4 |
| `target_kind` | text | candidate, measure, slate (backs several candidates), independent_expenditure, or none |
| `office` | text | council or mayor, for candidates |
| `candidate_name_ballot` | text | The candidate's name as printed on the ballot (the Statement of Votes spelling) |
| `measure` | text | Ballot measure letter or number, e.g. 2K or 300. Letters repeat across years: join on `election_year` too |
| `contest` | text | The contest's title in the Statement of Votes, as printed there |
| `side` | text | support, oppose, or multiple/unknown |
| `status` | text | on_ballot; did_not_qualify (an initiative that never made the ballot); not_on_ballot (a candidate committee with no candidate on the ballot); unknown |
| `votes` | integer | The candidate's votes: the precinct total for council, the final round for mayor (ranked-choice) |
| `rank` | integer | The candidate's place in that contest by `votes` |
| `seats` | integer | Seats up in that contest (`data/lookups/council-seats.csv`) |
| `elected` | boolean | The candidate won a seat |
| `yes_votes` | integer | Yes votes on the measure |
| `no_votes` | integer | No votes on the measure |
| `passed` | boolean | More yes than no votes |
| `side_won` | boolean | The committee's side won: a supported candidate was elected or an opposed one was not; a supported measure passed or an opposed one failed |
| `confidence` | text | high (the committee's name says it, or a cited source states it), medium (strong circumstantial evidence), low |
| `evidence_url` | text | A source for the row; blank when the committee's name alone is the evidence |
| `note` | text | One short note |

## 6. `statements.csv`

One row per filed statement that has at least one row in the exports, with the city's
own summary beside the sums of the rows. Statements with no rows ("no activity") are
not in the exports and so are not here.

| Column | Type | Description |
|---|---|---|
| `statement_id` | integer | The city's statement ID; the key |
| `election_year` | integer | As in §2 |
| `committee_number` | text | As in §2 |
| `committee_name` | text | As in §2 |
| `report` | text | As in §2 |
| `filing_date` | date | As in §2 |
| `date_submitted` | text | Submission date and time printed on the report page. The date is `filing_date`; the time reads 00:00:00 where the page gives none (every report before 2021) |
| `n_contributions` | integer | Contribution rows on the statement, as filed |
| `n_expenditures` | integer | Expenditure rows on the statement, as filed |
| `contributions_rows_total` | number | Sum of the statement's contribution rows, as filed |
| `expenditures_rows_total` | number | Sum of the statement's expenditure rows, as filed |
| `reported_contributions` | number | The report's "This Statement" contributions |
| `reported_expenditures` | number | The report's "This Statement" expenditures |
| `reported_to_be_matched` | number | The report's "To Be Matched" (candidate committees in matching years) |
| `reported_match_qualify` | number | The report's "Match Qualify Amount" |
| `reported_from_candidate` | number | The report's "From Candidate" |
| `reported_in_kind` | number | The report's in-kind total (Balance section) |
| `reported_matching_funds_received` | number | The report's "Total Matching Funds Received" (Balance section) |
| `reported_new_total_contributions` | number | The report's running "New Total" of contributions |
| `reported_new_total_expenditures` | number | The report's running "New Total" of expenditures |
| `has_summary` | boolean | The report has a "This Statement" summary. Reports from independent-expenditure-only (IEO) committees do not |
| `rows_reconcile` | boolean | The report lists exactly the statement's (ID, amount) pairs in the exports |
| `totals_reconcile` | boolean | "This Statement" equals the as-filed row sums; blank without a summary |

## 7. Names: what was cleaned, and what was not

- **Cleaning.** Spaces are trimmed and collapsed. The app's `;` in names is turned back
  into `,` (`Foundry Group; LLC` → `Foundry Group, LLC`). A name typed in all lower or all
  upper case is title-cased (`marsh` → `Marsh`); mixed case is kept as typed.
- **Organizations.** `is_organization` is true when the name contains an organization
  word (LLC, Inc, Association, Committee, Colorado, Boulder, Properties …, listed in
  `scripts/names.py`), when both fields hold the same text (`Airbnb`/`Airbnb`), or when
  the first-name field is empty and the last-name field has several words. Hand-checked
  exceptions are in `data/lookups/organization-overrides.csv`. It is a heuristic: a person
  whose surname is an organization word can be flagged wrongly (`Peter Arts` was), and an
  organization with an unusual one-word name can be missed. About 3 percent of rows are
  flagged.
- **Formal first names.** With initials and suffixes dropped, a one-word given name is
  looked up in `data/lookups/nicknames.csv`, a hand-curated table (Bob, Rob, Bobby →
  Robert; Matt → Matthew; Peggy → Margaret …). A nickname with more than one plausible
  formal name (Chris, Steve, Sam, Alex, Pat, Kate …) is left as filed, and the table lists
  each one with the reason. Compound given names (`Sue Ellen`) and joint gifts
  (`John and Jane`) are left as filed.
- **No person IDs.** The dataset does not decide that two rows are the same person.
  `contributor_name_std` makes `Jim Smith` and `James Smith` read alike, but two people who
  share a name also read alike, and one person who files as `J. Smith` and `James Smith`
  does not. Treat any grouping by name as an estimate.

## 8. Amendments

An amending row carries the ID of the row it amends. The current tables drop the
amended (superseded) row and keep the amending row, with one exception: when the
amending amount is the exact negative of the amended amount, the filer was canceling
the row, so both are dropped. An amending row that is itself amended is dropped too, so
in a chain only the last row can remain. `data/audit/amendments.csv` lists every
amendment and its treatment. There are 9 in all, 2015-2026.

The city's report summaries add amended and amending rows alike, so the statement
checks in `statements.csv` compare the reports with the **as-filed** tables.

Most corrections never appear as amendments: the city's app lets filers edit rows in
place, and the export then shows only the edited row. A later fetch can therefore
change earlier numbers. `data/original/manifest.json` and the git history keep each
fetch.

## 9. Known source defects, repaired

Counted in `data/audit/source-repairs.csv`:

- **Split records** (2026). A committee name with a line break in it is not quoted, so the
  record is split over two lines. The parser joins them.
- **Trailing empty header** (expenditure exports, every year). Dropped.

Any other malformed record fails the build (`scripts/parsers/city_export.py`).

## 10. `provenance.csv`

One row per source export (two per election year). Join to the data tables on
`election_year` and the table name in `dataset`.

| Column | Type | Description |
|---|---|---|
| `dataset` | text | contributions or expenditures |
| `election_year` | integer | As in §2 |
| `source_file` | text | Path of the original under `data/original/` |
| `source_url` | text | Endpoint the export was requested from |
| `request` | text | The form fields posted, as JSON |
| `retrieved_at` | datetime | When the file's current content was first downloaded (UTC) |
| `checked_at` | datetime | When the file was last re-downloaded and compared (UTC) |
| `sha256` | text | SHA-256 of the original file |
| `rows` | integer | Records parsed from the file |
| `repairs` | text | Repairs made (§9), each with its count in parentheses; blank when none |
