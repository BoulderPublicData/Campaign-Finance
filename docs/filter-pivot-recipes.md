# Filter and pivot recipes

Common questions answered from the published tables in pandas, R (tidyverse), SQL
(Datasette or `sqlite3` on `campaign-finance.db`), and spreadsheets. Paths are relative
to the repo root. Read [the data dictionary](data-dictionary.md) for what each column
means.

Two rules apply to every recipe:

1. **Sum `contributions.csv` and `expenditures.csv`**, the current tables. The
   `-as-filed` tables keep amended rows and double-count them.
2. **Decide what "raised" means.** `contribution_type` includes Loan and Reimbursement,
   and `is_from_candidate` marks the candidate's own money. Most questions about donors
   want Monetary and In-Kind gifts from others.

---

## 1. Money raised from others, by committee and year

**pandas**

```python
import pandas as pd

d = "data/processed/campaign-finance/"
c = pd.read_csv(d + "contributions.csv", low_memory=False)

raised = (
    c[c.contribution_type.isin(["Monetary", "In-Kind"]) & ~c.is_from_candidate]
    .groupby(["election_year", "committee_number", "committee_name"], as_index=False)
    .agg(gifts=("amount", "size"), raised=("amount", "sum"))
    .sort_values(["election_year", "raised"], ascending=[True, False])
)
```

**R**

```r
library(tidyverse)

d <- "data/processed/campaign-finance/"
c <- read_csv(paste0(d, "contributions.csv"), guess_max = 50000)

raised <- c |>
  filter(contribution_type %in% c("Monetary", "In-Kind"), !is_from_candidate) |>
  group_by(election_year, committee_number, committee_name) |>
  summarise(gifts = n(), raised = sum(amount), .groups = "drop") |>
  arrange(election_year, desc(raised))
```

**SQL**

```sql
SELECT election_year, committee_number, committee_name,
       COUNT(*) AS gifts, SUM(amount) AS raised
FROM contributions
WHERE contribution_type IN ('Monetary', 'In-Kind') AND NOT is_from_candidate
GROUP BY 1, 2, 3
ORDER BY election_year, raised DESC;
```

## 2. Wide table: committees × contribution type

**pandas**

```python
wide = c.pivot_table(
    index=["election_year", "committee_name"],
    columns="contribution_type",
    values="amount",
    aggfunc="sum",
    fill_value=0,
).reset_index()
```

**R**

```r
wide <- c |>
  group_by(election_year, committee_name, contribution_type) |>
  summarise(amount = sum(amount), .groups = "drop") |>
  pivot_wider(names_from = contribution_type, values_from = amount, values_fill = 0)
```

`committees.csv` already has these columns (`contributions_monetary`,
`contributions_in_kind`, `contributions_loan`, `contributions_reimbursement`).

## 3. Candidates: money and votes

The crosswalk links each committee to what it campaigned on, with results. Keep each
candidate's own committee (`OCC`): a slate or independent-expenditure committee's
totals are shared by every candidate it backed or opposed.

**pandas**

```python
k = pd.read_csv(d + "committees.csv")
x = pd.read_csv(d + "committee-crosswalk.csv")

candidates = (
    x[(x.target_kind == "candidate") & (x.committee_type_code == "OCC")]
    .merge(
        k[["committee_number", "contributions_total", "expenditures_total"]], on="committee_number"
    )
    .assign(spent_per_vote=lambda t: t.expenditures_total / t.votes)[
        [
            "election_year",
            "office",
            "candidate_name_ballot",
            "votes",
            "elected",
            "contributions_total",
            "expenditures_total",
            "spent_per_vote",
        ]
    ]
)
```

**R**

```r
k <- read_csv(paste0(d, "committees.csv"))
x <- read_csv(paste0(d, "committee-crosswalk.csv"))

candidates <- x |>
  filter(target_kind == "candidate", committee_type_code == "OCC") |>
  inner_join(select(k, committee_number, contributions_total, expenditures_total),
             by = "committee_number") |>
  mutate(spent_per_vote = expenditures_total / votes)
```

**SQL:** the canned query `candidate_money_and_votes`, or the view `committee_results`.

## 4. Money for and against each ballot measure

Measure letters repeat across years: always join and group on `election_year` too. A
committee that campaigned on several targets has its totals split evenly across them,
so no dollar is counted twice (data dictionary §5).

**pandas**

```python
targets = x.committee_number.value_counts()  # crosswalk rows per committee
measures = (
    x[x.target_kind == "measure"]
    .merge(
        k[["committee_number", "contributions_total", "expenditures_total"]], on="committee_number"
    )
    .assign(
        contributions_total=lambda t: t.contributions_total / t.committee_number.map(targets),
        expenditures_total=lambda t: t.expenditures_total / t.committee_number.map(targets),
    )
    .groupby(["election_year", "measure", "side", "passed"], as_index=False)[
        ["contributions_total", "expenditures_total"]
    ]
    .sum()
)
side_by_side = measures.pivot_table(
    index=["election_year", "measure", "passed"],
    columns="side",
    values="contributions_total",
    aggfunc="sum",
    fill_value=0,
).reset_index()
```

**R**

```r
measures <- x |>
  add_count(committee_number, name = "targets") |>
  filter(target_kind == "measure") |>
  inner_join(select(k, committee_number, contributions_total), by = "committee_number") |>
  group_by(election_year, measure, passed, side) |>
  summarise(raised = sum(contributions_total / targets), .groups = "drop") |>
  pivot_wider(names_from = side, values_from = raised, values_fill = 0)
```

**SQL:** the canned query `measure_money`.

## 5. Largest contributors across committees

`contributor_name_std` is not a person ID (data dictionary §7); check large totals by
hand.

**pandas**

```python
gifts = c[
    ~c.is_anonymous & ~c.is_from_candidate & c.contribution_type.isin(["Monetary", "In-Kind"])
]
top = (
    gifts.groupby(["contributor_name_std", "is_organization"], as_index=False)
    .agg(
        total=("amount", "sum"),
        gifts=("amount", "size"),
        committees=("committee_number", "nunique"),
        years=("election_year", "nunique"),
    )
    .sort_values("total", ascending=False)
    .head(50)
)
```

**SQL:** the canned query `top_contributors`.

## 6. Timing: money by week before the election

```python
c["weeks_before"] = c.days_before_election // 7
timing = c.pivot_table(
    index="weeks_before", columns="election_year", values="amount", aggfunc="sum", fill_value=0
)
```

```r
c |>
  mutate(weeks_before = days_before_election %/% 7) |>
  group_by(election_year, weeks_before) |>
  summarise(amount = sum(amount), .groups = "drop") |>
  pivot_wider(names_from = election_year, values_from = amount, values_fill = 0)
```

## 7. Spending by payee

```python
e = pd.read_csv(d + "expenditures.csv", low_memory=False)
payees = (
    e.groupby("payee_name", as_index=False)
    .agg(total=("amount", "sum"), committees=("committee_number", "nunique"))
    .sort_values("total", ascending=False)
)
```

`purpose` is free text as filed; search it with `str.contains(..., case=False)` rather
than grouping on it.

## 8. Check a number against the city's report

Every statement's "This Statement" totals are in `statements.csv`, beside the sums of
its rows **as filed** (`contributions_rows_total`, `expenditures_rows_total`). To match a
city report page, filter the as-filed table by `statement_id`:

```python
cf = pd.read_csv(d + "contributions-as-filed.csv", low_memory=False)
cf[cf.statement_id == 1234].amount.sum()
```

## 9. Spreadsheets (Excel, Google Sheets, LibreOffice)

1. Download `campaign-finance-excel.zip` from the
   [latest release](https://github.com/BoulderPublicData/Campaign-Finance/releases/tag/latest)
   and open `contributions.csv` (saved so Excel reads accented names correctly).
2. Select any cell, then **Insert → PivotTable** (Sheets: **Insert → Pivot table**).
3. Rows: `committee_name`. Columns: `contribution_type`. Values: `amount` (SUM).
   Filter: `election_year`.
4. For money raised from others, filter `is_from_candidate` to FALSE and
   `contribution_type` to Monetary and In-Kind.
5. To add votes or measure results, open `committee-crosswalk.csv` and use
   `XLOOKUP` on `committee_number`. It returns only the first match, and about 50
   committees (slates, multi-measure committees) have several rows.
