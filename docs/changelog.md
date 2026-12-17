# Changelog

## 2026-12-17: consistency pass

**Breaking changes** (column renames and removals, approved by the owner):

| Table | Change |
|---|---|
| contributions, expenditures (both views) | `committee_name_as_filed` dropped (it always equaled `committee_name`); `amended_date` moved to `statements.csv`; new `transaction_date_as_filed` |
| contributions, expenditures (current) | `amends_*_id` dropped (it pointed at rows only in the as-filed tables) |
| contributions-as-filed, expenditures-as-filed | `is_superseded` dropped (use `superseded_by` is not blank); `amends_*_id` moved to the end, before `superseded_by` |
| committees | `committee_type_label` dropped (it always equaled `committee_type`) |
| statements | `n_contributions` / `n_expenditures` renamed `n_contribution_rows` / `n_expenditure_rows` (they count as-filed rows); `rows_reconcile` / `totals_reconcile` dropped (always true; kept in `data/audit/statements-reconciliation.csv`); `amended_date` added |
| provenance | `rows` renamed `n_rows` |
| data/lookups/committee-crosswalk.csv | `committee_name` dropped (the build takes it from `committees.csv`) |

**Changed values:**

- **Mistyped transaction dates.** 61 rows (44 contributions, 17 expenditures) dated more
  than 3 years before or 2 years after the election, or more than 180 days after their
  statement was filed (2917, 1923, 2027 on a 2026 report), now have a blank
  `transaction_date` and `days_before_election`; the filed date is in
  `transaction_date_as_filed`. Committee first/last dates no longer show them.
- **Ranked-choice mayor races.** Eliminated candidates' `votes` are their tally in the
  last round they were in (Nicole Speer 6,369 in 2023, not 0), and `rank` follows the
  round they lasted to. Winners and council results are unchanged.

**Non-breaking fixes:**

- **Database types.** `campaign-finance.db` now declares each column's type. Before,
  columns blank in the first rows (`amends_contribution_id`, `superseded_by`, several
  `reported_*` totals) were stored as text, so `WHERE amends_contribution_id = 14774`
  found nothing and comparisons sorted as strings.
- **Crosswalk.** `contest` is now filled for the 129 slate and independent-expenditure
  candidate rows that lacked it.
- **Names.** Ten acronyms (USPS, NGP, CKZ …) stay in capitals when a name typed in all
  caps is re-cased: 55 name cells changed. No amount changed.
- **Checks.** The amendment check in `scripts/reconcile.py` now compares the dropped rows
  with `data/audit/amendments.csv` (it could not fail before), and a new check fails if
  a non-IEO report has no summary. New tests cover amendment chains, amount and date
  parsing, and the database types.
- **Recipes.** The candidate and ballot-measure recipes no longer count a slate or
  multi-measure committee's money once per target; they now match the canned queries.
- **Docs.** Fixed stale counts and claims, documented mistyped transaction years, negative
  amounts, the amendment-chain rule and boolean encoding, and cut repeated passages.

## 2026-12-16: Vacancy to Vitality linked to 2J

- At the owner's call, the crosswalk now links Vacancy to Vitality (2026-BMC-001) to Ballot
  Issue 2J, the homes-only vacancy tax that council referred after the committee dropped its
  own petition, on the support side, so its side is marked as having won. The link is marked
  low confidence: the committee kept its website through the election but reported no other
  spending, and no source confirms it campaigned for 2J. No filing changed.

## 2026-12-15: two late reports

- Two statements dated 2026-12-14 appeared in the city's exports: Jameson "Jamo"
  Goldstein's committee filed its Thursday-before-election report late (statement 4016:
  8 expenditures, $521.84, dated 2026-10-20 to 2026-10-27), and Open Boulder 2026 UCC
  filed a 60th-day-after-election report (4015: one $102.61 expenditure, its final
  balance given to the Open Boulder Foundation). No earlier rows changed. All 1,274
  statements reconcile.

## 2026-12-14: four more post-election reports

- Four 30th-day-after-election reports appeared in the city's exports: Benita for
  Boulder (statement 3998, dated 2026-12-03: one $100.00 contribution and 10
  expenditures, $8,814.00), Jamillah, A New Voice for Boulder (4009, dated 2026-12-03:
  four refunds, -$1,509.86, and 22 expenditures, $5,558.21), Open Boulder 2026 UCC
  (3993, dated 2026-12-03: 3 expenditures, $632.81) and Grateful Fred Instead (4014,
  dated 2026-12-14: one $1.70 expenditure). No earlier rows changed. All 1,272
  statements reconcile.

## 2026-12-11: guard against city site outages

- On 2026-12-10 the city's election app briefly lost its database. Its pages still
  answer HTTP 200 during an outage, with an error message where the data should be.
  `scripts/fetch.py` now refuses to store such a page (`CitySiteDown`), and
  `scripts/pipeline.py` stops before rebuilding, so an outage can no longer replace an
  export or statement report. No data changed.

## 2026-12-10: four more post-election reports

- Four 30th-day-after-election reports appeared in the city's exports: Aaron Brockett
  for Mayor (statement 4001, dated 2026-12-01: 14 expenditures, $8,035.40), Tara Winer
  for Council (4003, dated 2026-12-03: one -$189.00 contribution and 10 expenditures,
  $5,266.92) and Rachel Rose for Boulder (4005, dated 2026-12-03: 5 expenditures,
  $1,344.19), and, in a later recheck the same day, Together with Taishya Adams (4000,
  dated 2026-12-04: 34 expenditures, $10,826.42). No earlier rows changed. All 1,268
  statements reconcile.

## 2026-12-10: committee crosswalk research

- Slate and independent-expenditure committees now have one candidate (or measure) row
  per confirmed target, from news coverage and the groups' own endorsement pages: 28
  of the 36 researched were confirmed, and 9 committees in all still have no confirmed
  target. The crosswalk grew from 285 to 386 rows.
- Ballot-measure rows re-sourced: rows resting only on a personal blog fell from 34 to
  10, and those 10 are now medium or low confidence. End the Muni (2020) is recorded as
  a failed petition, with its 2C row kept at low confidence.
- Fixed `side_won` for committees that opposed a candidate: an opposed candidate who
  lost is now a win (WFP National PAC vs. Bob Yates, 2023).
- `scripts/crosswalk.py` validates every lookup row, with new tests in
  `tests/test_crosswalk.py`. The `measure_money` canned query splits a multi-target
  committee's totals across its targets.

## 2026-12-09: Aquiles La Grave post-election report

- Aquiles La Grave for Mayor's 30th-day-after-election report (statement 4010, dated
  2026-12-03) appeared on the city's site: 7 contributions, $3,650.13 (including a
  $3,050.13 loan), and 22 expenditures, $23,132.42. No earlier rows changed. All 1,264
  statements reconcile.

## 2026-12-08: more late 2026 reports

- Five statements appeared on the city's site, all expenditures only (16 rows,
  $23,065.63): 30th-day-after-election reports from Boulder Firefighters for a Stronger
  Boulder (statement 4011, $5,254.55), Jamieson for Boulder (4012, $5,981.27) and
  Boulder Progressives UCC (4013, $1,126.24), and independent expenditure reports from
  Open Boulder (3996, $2,503.57) and Dan Caruso (3966, $8,200.00). No earlier rows
  changed. All 1,263 statements reconcile.

## 2026-12-07: late 2026 post-election reports

- Two 30th-day-after-election reports dated 2026-12-03 appeared on the city's site after
  the first fetch: Lee4Boulder (statement 4007: one $80 contribution) and Rendleman for
  Boulder (statement 4002: $1,445.70 in one contribution, $4,175.55 in four
  expenditures). No earlier rows changed. All 1,258 statements reconcile.

## 2026-12-04: first release

- Every contributions and expenditures export for the 2015-2026 city elections, and the
  report page of every one of the 1,256 filed statements, fetched from the city's
  election finance app (`data/original/`, with SHA-256 hashes in `manifest.json`).
- Published tables: contributions and expenditures (current and as filed), committees,
  statements, the committee crosswalk, and provenance.
- Every statement reconciles with its report page: rows, totals, and "To Be Matched".
- Names cleaned, organizations flagged, and nicknames mapped to formal given names with
  a curated table. No street addresses (the exports have none) and no person IDs.
- Committee crosswalk to candidates and ballot measures, with results from
  BoulderPublicData/Election-Results.
- SQLite database and Datasette metadata published to the rolling "latest" release.
- The 2026 data include the 30th-day-after-election reports filed by the fetch date.
