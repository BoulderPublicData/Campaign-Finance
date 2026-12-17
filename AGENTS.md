# Agent handbook

Read this first if you are an LLM agent (or a person) extending or maintaining this
repo: the architecture, the design choices and why, where to be careful, and what
counts as done. It follows the layout of
[BoulderPublicData/Election-Results](https://github.com/BoulderPublicData/Election-Results).

---

## 0. One-paragraph summary

City exports (one contributions and one expenditures CSV per year, 2015-2026) and one
report page per statement → `data/original/` (never edited) → `scripts/pipeline.py` →
`data/processed/campaign-finance/`. Every statement reconciles with its report page; a
hand-checked crosswalk links committees to the candidates and measures they campaigned
on, with results from Election-Results.

---

## 1. Architecture

```
scripts/sources.py   registry: exports by (year, kind); statement report pages
        │
scripts/fetch.py     POST exports, GET reports → data/original/ + manifest.json
        │
scripts/parsers/city_export.py      CSV export → strings (two repairs, else fail)
scripts/parsers/statement_report.py report page → summary + listed rows
        │
scripts/clean.py     typed, cleaned rows; names (scripts/names.py); amendments
        │            → contributions[-as-filed].csv, expenditures[-as-filed].csv,
        │              committees.csv, provenance.csv; audit/source-repairs.csv,
        │              audit/amendments.csv
scripts/statements.py  statements.csv; audit/statements-reconciliation.csv,
                       audit/statement-row-differences.csv
scripts/crosswalk.py   lookups/committee-crosswalk.csv + Election-Results → committee-crosswalk.csv
scripts/audit.py       audit/summary.md
scripts/reconcile.py   audit/reconciliation.md; --check fails on any mismatch
scripts/publish.py     campaign-finance.db + metadata.yaml + Excel zip (released by CI)
```

`uv run python -m scripts.pipeline` runs fetch → clean → statements → crosswalk →
audit → reconcile. `--skip-fetch` runs without the network.

---

## 2. Design choices and why

### 2.1 One row per transaction; current and as-filed views

The unit is the row the filer entered: one contribution or one expenditure. Two views
are published. The **as-filed** tables keep every row the city publishes and flag
amended rows. The **current** tables drop amended rows (and reversal pairs) so that sums
are right. The city's own statement summaries add amended and amending rows alike, so
reconciliation uses the as-filed view (docs/data-dictionary.md §8).

### 2.2 No person IDs

The owner chose cleaned names plus a formal first name (Jim → James), not cross-year
donor IDs: a wrong merge of two people is worse in a public dataset than a missed
match. `contributor_name_std` is a reading aid, not an identity. Do not add a donor ID
column without the owner's decision.

### 2.3 Hand-curated lookups, not third-party name lists

`data/lookups/nicknames.csv` maps a nickname only where one formal name clearly
dominates, and lists the ambiguous ones it leaves alone. Third-party lists were tried
and rejected: carltonnorthern/nicknames has no license and maps loosely (Bob → Bert,
Jill → Julia); philipperemy/name-dataset has no nickname relations and was built from
the 2021 Facebook breach. Extend the curated table by hand, with a note for anything
debatable.

### 2.4 `data/original/` is immutable, except by refresh

Files are written only by `scripts/fetch.py`. Without `--refresh` an existing file is
skipped. With `--refresh`, a changed file is replaced and its manifest entry updated in
the same commit; git history keeps every earlier copy. The city edits filings in place,
so refreshing is how corrections arrive. `uv run python -m scripts.fetch --verify` checks
every hash offline. **Never edit an original by hand**; fix the parser.

### 2.5 Check at the grain you publish

Every statement must reconcile with its report page at 0 differences: the same (ID,
amount) rows, the same "This Statement" totals, the same "To Be Matched". A new year or
parser change is not done until `uv run python -m scripts.reconcile --check` passes.
CI also rebuilds from the originals and fails if any committed table changes.

### 2.6 Shared conventions with Election-Results

| Convention | Value |
|---|---|
| Election key | `{year}-{type}`, `type` ∈ `coordinated` (odd years) / `general` (even years) — `config.election_key()` |
| Layout | `data/{original,processed,audit,lookups}`; one subfolder per dataset under `processed/` |
| Packaging | uv + `uv.lock` + hatchling; `[dependency-groups] dev` has pytest + ruff; `.python-version` = 3.11 |
| Python | `requires-python >= 3.11`; CI tests 3.11 and 3.13 |
| Lint | ruff, configured in `pyproject.toml` |
| CLI filters | `--year`, `--since` |
| Names | kebab-case files and folders; snake_case Python modules |
| Publishing | SQLite + metadata.yaml + Excel zip on a rolling "latest" Release; Datasette Lite link in README |

### 2.7 Election-Results is pinned

`scripts/crosswalk.py` reads candidate and measure results from Election-Results at
the commit in its `ELECTION_RESULTS_COMMIT` and commits a small extract
(`data/lookups/election-results-city-contests.csv`). To update: change the commit, run
`uv run python -m scripts.crosswalk --refresh-results`, and review the diff.

---

## 3. Where to be careful

| Area | Hazard | What to do |
|---|---|---|
| **The city's TLS chain** | The server omits its intermediate certificate, so verification fails. | The public intermediate is vendored in `scripts/certs/` and appended to the trust store per request (`scripts/http.py`). Never turn verification off. |
| **Malformed exports** | Unquoted line breaks split records (2026); expenditure headers end with an empty column. | Both are repaired and counted (`data/audit/source-repairs.csv`). Anything else raises `ExportFormatError`: add a counted repair, never a silent one. |
| **Summing as-filed tables** | Double-counts amended rows. | Sum `contributions.csv` / `expenditures.csv`. Use the as-filed tables only to compare with the city's reports. |
| **Loans, reimbursements, own money** | `contributions_total` includes every type; loans and candidate money are not "raised from donors". | Filter `contribution_type` and `is_from_candidate`. The committees table splits totals by type. |
| **`match_submitted_amount`** | It is what was submitted for matching ("To Be Matched"), not the match paid. | Matching funds received are on the statement reports (`statements.csv`). |
| **Measure letters repeat** | 2K in 2021 and 2K in 2026 are different measures. | Join on `election_year` and `measure`. |
| **Slates and independent-expenditure (IEO) committees** | Most have one `candidate` row per confirmed endorsee; 8 (and one issue committee) still have no confirmed target. Their totals are shared by all their targets. | Do not infer targets from spending alone; add rows only with a cited source and a note saying "Slate endorsement:" or "Independent expenditure:". Never sum committee totals over targets without splitting them. |
| **Committee crosswalk** | Hand-checked, with a confidence per row. Ten rows still rest only on one blog (coloradoandboulderballotissues.blogspot.com) and are marked medium or low. | Prefer news or official sources when revising: high means a page you read names the committee (or its campaign), the target and the side. `scripts/crosswalk.py` and `tests/test_crosswalk.py` fail on a missing committee, a value outside the vocabulary, or a row that breaks the rules in the data dictionary §5. |
| **Report fetch** | ~1,300 pages; the city's server is slow. | `scripts/fetch.py` waits `CAMPAIGN_FINANCE_HTTP_DELAY` seconds (0.5) between pages and fetches only missing ones unless `--refresh`. |
| **City site outages** | When its database is down, the city's app answers HTTP 200 with "Connection could not be established" and an SQLSTATE dump. | `scripts/fetch.py` raises `CitySiteDown` and stores nothing; the pipeline exits 2 without rebuilding. Wait and rerun. |

### 3a. Long runs and the working tree

`CAMPAIGN_FINANCE_DATA_DIR` points every data path at a copy of `data/`, so a long
refresh can run outside the working tree and be committed once at the end.

---

## 4. Limitations

- **No addresses, occupations or employers** (data dictionary §1). The filed reports in
  the city's document archive may have them; they are not used.
- **No "no activity" statements.** Statements with no rows are not in the exports.
- **2014 and earlier** are in the app (2014 is small) but outside the requested scope.
  Adding 2014 means changing `FIRST_YEAR` and adding its crosswalk rows.

---

## 5. Adding a new election year

1. Raise `LAST_YEAR` in `scripts/config.py`.
2. `uv run python -m scripts.fetch --year YYYY` (exports, then statement reports).
3. `uv run python -m scripts.pipeline --skip-fetch`. If the parser raises, the export's
   shape changed: add a counted repair in `scripts/parsers/city_export.py` with a test.
4. Add every new committee to `data/lookups/committee-crosswalk.csv` (the build lists the
   missing ones), and the seats to `data/lookups/council-seats.csv`.
5. After the Statement of Votes is in Election-Results, bump `ELECTION_RESULTS_COMMIT`
   in `scripts/crosswalk.py` and run `scripts.crosswalk --refresh-results`.
6. `uv run pytest` and `uv run python -m scripts.reconcile --check` must pass. Note the
   change in `docs/changelog.md`.

To pick up late filings for a year already present (for example the post-election
report): `uv run python -m scripts.pipeline --refresh --year YYYY`.

---

## 6. Done means

- `uv run ruff check . && uv run ruff format --check .`
- `uv run pytest`
- `uv run python -m scripts.fetch --verify`
- `uv run python -m scripts.pipeline --skip-fetch` leaves no diff, and
  `scripts.reconcile --check` passes.
- New columns are in `scripts/schema.py` **and** `docs/data-dictionary.md`.
