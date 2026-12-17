# Campaign Finance

Contributions and expenditures reported to the Boulder City Clerk by every candidate,
issue, ballot-measure, slate and independent-expenditure committee in the City of
Boulder's elections, **2015-2026**, retrieved from the city, cleaned into tidy tables,
reconciled with the city's own statement reports, and linked to the candidates and
ballot measures they campaigned on.

> **🦆 Datasette Lite (one click, no install):**
> [**Open the dataset in your browser →**](https://lite.datasette.io/?url=https://github.com/BoulderPublicData/Campaign-Finance/releases/download/latest/campaign-finance.db&metadata=https://github.com/BoulderPublicData/Campaign-Finance/releases/download/latest/metadata.yaml)
>
> SQL editor, facets, canned queries and a JSON API. Rebuilt and re-released by
> [`.github/workflows/publish.yml`](.github/workflows/publish.yml) whenever a push to
> `main` changes the tables or the data dictionary.
> Direct downloads from the [latest release](https://github.com/BoulderPublicData/Campaign-Finance/releases/tag/latest):
> `campaign-finance.db`, `metadata.yaml`, and `campaign-finance-excel.zip` (the CSVs
> saved so Excel opens them correctly by double-click).

The city publishes these filings through its
[Election Committee Filings](https://bouldercolorado.gov/elections/election-committee-filings)
page, which embeds an election finance app. The page shows only the current year's
committees, but the app's export endpoints still serve every year since 2014. New to
the terms? See the [glossary](docs/glossary.md).

This repo:

- pulls every year's contributions and expenditures exports, and the report page of
  every filed statement, from the city;
- repairs two known defects in the exports, and fails on any new one;
- cleans names, flags organizations, and adds a formal first name (Jim → James) without
  merging anyone;
- resolves the few amendments into a current view, keeping every row as filed beside it;
- reconciles every statement, row by row and total by total, with the city's report page;
- links every committee to its candidate (with votes and outcome) or ballot measure
  (with side and result), using [BoulderPublicData/Election-Results](https://github.com/BoulderPublicData/Election-Results);
- documents every column and caveat, and publishes a SQLite file for Datasette Lite.

> **Maintaining this repo?** Read [`AGENTS.md`](AGENTS.md) first.

## The data

[`data/processed/campaign-finance/`](data/processed/campaign-finance/):

| File | One row per | Rows |
|---|---|---:|
| `contributions.csv` | contribution, amendments resolved (use for totals) | 18,924 |
| `expenditures.csv` | expenditure, amendments resolved (use for totals) | 6,806 |
| `contributions-as-filed.csv` | contribution row as the city publishes it | 18,926 |
| `expenditures-as-filed.csv` | expenditure row as the city publishes it | 6,814 |
| `committees.csv` | committee, with totals by contribution type | 219 |
| `committee-crosswalk.csv` | committee × candidate or measure it campaigned on, with results | 386 |
| `statements.csv` | filed statement, with the city's summary and reconciliation flags | 1,274 |
| `provenance.csv` | source export: URL, request, retrieval time, SHA-256, repairs | 24 |

Every column is described in the [data dictionary](docs/data-dictionary.md). Recipes for
common questions (pandas, R, SQL, spreadsheets) are in
[`docs/filter-pivot-recipes.md`](docs/filter-pivot-recipes.md).

Committees by year (all types) and money reported (current tables, amendments resolved):

| Year | Election | Committees | Contributions | Expenditures |
|---|---|---:|---:|---:|
| 2015 | coordinated | 34 | $394,120 | $435,741 |
| 2016 | general | 7 | $2,249,536 | $2,016,834 |
| 2017 | coordinated | 29 | $296,410 | $391,515 |
| 2018 | general | 2 | $35,638 | $35,290 |
| 2019 | coordinated | 27 | $177,823 | $297,811 |
| 2020 | general | 10 | $181,787 | $150,279 |
| 2021 | coordinated | 25 | $223,449 | $311,167 |
| 2022 | general | 7 | $161,545 | $288,083 |
| 2023 | coordinated | 27 | $211,013 | $345,554 |
| 2024 | general | 2 | $51,153 | $47,571 |
| 2025 | coordinated | 21 | $135,405 | $227,167 |
| 2026 | general | 28 | $247,568 | $415,333 |

The 2016 total is mostly the sugar-sweetened beverage tax (Issue 2H): about $1.04 million
raised for it and $1.15 million against. Data were last refreshed on 2026-12-15, after the
2026 30th-day-after-election reports were due; the 60th-day reports are due 2027-01-02.

### What to know before using it

- **Sum the current tables**, not the as-filed ones (see the data dictionary, §8).
- **Contributions include loans, reimbursements and the candidate's own money.** Filter
  `contribution_type` and `is_from_candidate` for money raised from others.
- **Names are cleaned, not deduplicated** (data dictionary §7).
- **`is_organization` is a heuristic**, about 3 percent of rows.
- **About 60 transaction dates have a mistyped year** (2917, 1923). `transaction_date` is
  blank for them; the filed date is in `transaction_date_as_filed`.
- **No addresses, occupations or employers.** The city's exports have none for any year.
- **The crosswalk is hand-checked research.** Each row has a confidence and, where it
  is not obvious from the committee's name, a source. Slate and independent-expenditure
  committees have one row per confirmed candidate or measure; 8 of them (and one issue
  committee) still have no confirmed target. A committee's money belongs to the committee: summing committee
  totals over its several targets double-counts (data dictionary §5).
- **The city edits filings in place.** A later refresh can change earlier numbers; the
  manifest and git history keep each fetch.

## Quickstart

```bash
# 1. Install (uv handles Python 3.11, pinned in .python-version, and the dependencies)
uv sync

# 2. Rebuild everything from the committed originals (no network)
uv run python -m scripts.pipeline --skip-fetch

# 3. Fetch anything missing from the city, then rebuild
uv run python -m scripts.pipeline

# 4. Re-download one year (late filings, in-place edits), then rebuild
uv run python -m scripts.pipeline --refresh --year 2026

# 5. Build the SQLite + Datasette metadata, and browse locally
uv run python -m scripts.pipeline publish
uvx datasette serve data/processed/campaign-finance.db -m data/processed/metadata.yaml

# 6. Tests, lint, and hash check
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run python -m scripts.fetch --verify
```

## Checks

- [`data/audit/reconciliation.md`](data/audit/reconciliation.md): every one of the 1,274
  statements matches its report page: the same rows (ID and amount), the same "This
  Statement" totals (1,236 with a summary), and the same "To Be Matched".
- [`data/audit/summary.md`](data/audit/summary.md): counts, totals, committee types,
  null shares and name statistics by year.
- [`data/audit/amendments.csv`](data/audit/amendments.csv): the 9 amendments and how each
  was treated. [`data/audit/source-repairs.csv`](data/audit/source-repairs.csv): the
  repairs made to the city's exports.
- CI runs the tests, verifies the hashes of the originals, rebuilds every table from
  them, and fails if anything changes.

## Layout

```
data/
├── original/              immutable downloads + manifest.json (URL, request, SHA-256, times)
│   ├── city-exports/      {year}-contributions.csv, {year}-expenditures.csv
│   └── statement-reports/ {year}/{statement_id}.html
├── processed/campaign-finance/   the published tables
├── audit/                 reconciliation, summary, statement checks, repairs, amendments
└── lookups/               hand-maintained: committee-crosswalk, council-seats, nicknames,
                           organization-overrides; extracted: election-results-city-contests
scripts/                   the pipeline steps (AGENTS.md §1)
docs/                      data-dictionary, filter-pivot-recipes, glossary, changelog
```

## Lineage

This project is part of [BoulderPublicData](https://github.com/BoulderPublicData), in the
data-liberation tradition of the Sunlight Foundation, MuckRock, and
[PUDL](https://github.com/catalyst-cooperative/pudl): turn what an agency publishes into
a reproducible, documented, reusable dataset. Its structure follows
[Election-Results](https://github.com/BoulderPublicData/Election-Results), whose
Statements of Votes supply the vote counts in the crosswalk.

## License

MIT for the code and the harmonized data. The filings themselves are public records of
the City of Boulder.
