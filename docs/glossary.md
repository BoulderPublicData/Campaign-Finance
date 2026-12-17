# Glossary

Plain-language meanings of the terms used in this dataset. Column-level definitions are
in [the data dictionary](data-dictionary.md).

**Amendment.** A row that corrects an earlier row. The city keeps both and links them
(`amends_contribution_id`, `amends_expenditure_id`). The current tables keep only the
latest version (or neither, when the amendment cancels the row); the as-filed tables
keep both (data dictionary §8).

**Ballot measure committee (BMC).** A committee that raises or spends money to support or
oppose a city ballot measure. The city's name for issue committees from 2019 on.

**Candidate committee (OCC).** A candidate's official committee: the only committee that
can raise money for that candidate directly. One per candidate per election.

**Contribution.** Money or something of value given to a committee. The city records four
types: **Monetary** (cash, check, card), **In-Kind** (goods or services, at their value),
**Loan**, and **Reimbursement** (a committee repaying someone who paid an expense for it).

**Coordinated election.** The November election in odd years, run by Boulder County with
other local governments. Boulder elected its council in odd years through 2025 (and the
mayor in 2023).

**Crosswalk.** A table that links two lists. Here, `committee-crosswalk.csv` links each
committee to the candidate or measure it campaigned on, with the result.

**Expenditure.** A payment a committee made: ads, printing, consultants, fees, refunds.

**General election.** The November election in even years. City ballot measures appear on
it, and from 2026 the council and mayor elections do too (2026 is the first such year in
this dataset).

**Independent expenditure (IEO).** Spending to support or oppose a candidate or measure
that is not coordinated with the candidate or campaign. Independent-expenditure-only
committees file reports with no contributions summary.

**Issue committee (ISC).** The city's name, through 2018, for a ballot measure committee.

**Matching funds.** Boulder matches part of small contributions to candidates who opt
in; this dataset has matching requests in every odd year 2015-2025, and 2026.
`match_submitted_amount` is the part of a gift a committee asked to be matched; the match the city paid is on the
statement reports (`reported_matching_funds_received`).

**Ranked-choice voting.** Used for Boulder's mayor (2023 and 2026). Voters rank
candidates; the lowest is eliminated and their votes move to the next choice until one
candidate has a majority. Mayor `votes` in the crosswalk are the final round.

**Slate committee (UCC).** The city calls these unofficial candidate committees: groups
that raise and spend money for several candidates at once, often as an endorsed slate.

**Statement.** One filed report: the rows a committee filed by one deadline (for example
"21st day before election"). Each has a `statement_id` and a report page on the city's
site.

**Standardized name.** `contributor_name_std`: the cleaned name with a formal given name
(Jim → James), so that variant spellings of one person read alike. It does not decide
that two rows are the same person.
