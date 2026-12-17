"""
Link each committee to what it campaigned on, with results from
BoulderPublicData/Election-Results.

    uv run python -m scripts.crosswalk                    # validate + join → processed table
    uv run python -m scripts.crosswalk --refresh-results  # re-extract contest results (network)

Inputs (hand-maintained, in ``data/lookups/``):

- ``committee-crosswalk.csv`` — one row per committee × target: the candidate
  (as spelled on the ballot) and office, or the ballot measure and side, or
  ``slate`` / ``independent_expenditure`` / ``none``, with status,
  confidence, evidence URL and a note. Every committee in ``committees.csv``
  must appear. See docs/data-dictionary.md §5 for the vocabulary.
- ``council-seats.csv`` — seats up per election and office, from cited
  sources. The top N by votes are elected.

Derived (committed, small):

- ``election-results-city-contests.csv`` — City of Boulder council, mayor and
  measure totals from Election-Results' Statements of Votes, at the commit in
  ``ELECTION_RESULTS_COMMIT``. ``--refresh-results`` rebuilds it.

Output: ``data/processed/campaign-finance/committee-crosswalk.csv`` with
votes, rank, elected, yes/no votes and passed joined on.
"""

from __future__ import annotations

import argparse
import io
import re
import sys

import pandas as pd

from . import config
from .http import request
from .logging_setup import get_logger

log = get_logger(__name__)

ELECTION_RESULTS_REPO = "BoulderPublicData/Election-Results"
ELECTION_RESULTS_COMMIT = "9d459ce5664c0f21c4531f47ea9b42fe2a120e4b"
RESULTS = config.LOOKUPS / "election-results-city-contests.csv"
XWALK = config.LOOKUPS / "committee-crosswalk.csv"
SEATS = config.LOOKUPS / "council-seats.csv"
OUT = config.DATASET / "committee-crosswalk.csv"

TARGET_KINDS = {"candidate", "measure", "slate", "independent_expenditure", "none"}
SIDES = {"support", "oppose", "multiple/unknown", ""}
STATUSES = {"on_ballot", "did_not_qualify", "not_on_ballot", "unknown"}
CONFIDENCE = {"high", "medium", "low"}


def refresh_results() -> pd.DataFrame:
    rows = []
    for y in config.YEARS:
        name = f"{config.election_key(y)}-boulder-county.csv"
        url = (
            f"https://raw.githubusercontent.com/{ELECTION_RESULTS_REPO}/{ELECTION_RESULTS_COMMIT}/"
            f"data/processed/statements-of-votes/{name}"
        )
        s = pd.read_csv(io.StringIO(request("GET", url).text), dtype=str)
        s = s[s.contest.str.contains(r"(?i)^\s*city of boulder", regex=True)].copy()
        s["votes"] = pd.to_numeric(s.votes)
        is_measure = s.contest_type.isin(
            ["measure", "recall"]
        ) | s.candidate_or_option.str.lower().isin(["yes", "no"])
        cand = s[~is_measure & s.contest.str.contains(r"(?i)council|mayor", regex=True)].copy()
        # Ranked-choice rows are "Name | Round k" (votes moved in round k) and
        # "Name | Final"; the running tally after round k is the sum of rounds 1..k.
        cand["round"] = pd.to_numeric(cand.candidate_or_option.str.extract(r"\| Round (\d+)$")[0])
        rcv = cand.contest_type.eq("ranked_choice")
        cand = cand[~rcv | cand["round"].notna()]
        cand["option"] = (
            cand.candidate_or_option.str.replace(r" \| (Final|Round \d+)$", "", regex=True)
            .str.replace(" ", " ")
            .str.strip()
        )
        for (contest, opt), g in cand.groupby(["contest", "option"]):
            last_round = None
            if g["round"].notna().any():
                tally = g.groupby("round").votes.sum().sort_index().cumsum()
                votes, last_round = tally.max(), int(tally[tally > 0].index.max())
            else:
                votes = g.votes.sum()
            rows.append(
                dict(
                    election_year=y,
                    contest=contest,
                    office="mayor" if "mayor" in contest.lower() else "council",
                    option=opt,
                    votes=int(votes),
                    last_round=last_round,
                    source_file=name,
                )
            )
        meas = s[is_measure].copy()
        for (contest, opt), g in meas.groupby(["contest", meas.candidate_or_option.str.title()]):
            m = re.search(r"(?i)(?:issue|question)\s+(?:no\.\s*)?(\w+)", contest)
            rows.append(
                dict(
                    election_year=y,
                    contest=contest,
                    office="measure",
                    measure=m.group(1).upper() if m else "",
                    option=opt,
                    votes=int(g.votes.sum()),
                    source_file=name,
                )
            )
    out = pd.DataFrame(rows).astype({"last_round": "Int64"})
    out.insert(len(out.columns), "election_results_commit", ELECTION_RESULTS_COMMIT)
    out.to_csv(RESULTS, index=False, lineterminator="\n")
    log.info("wrote", file=str(config.display_path(RESULTS)), rows=len(out))
    return out


def outcomes() -> tuple[pd.DataFrame, pd.DataFrame]:
    r = pd.read_csv(RESULTS, dtype={"measure": str})
    seats = pd.read_csv(SEATS, keep_default_na=False)
    cand = r[r.office.isin(["council", "mayor"])].copy()
    # Ranked-choice: a candidate who lasted more rounds places higher; then by votes.
    key = cand.last_round.fillna(0) * 10**9 + cand.votes
    cand["rank"] = (
        key.groupby([cand.election_year, cand.office])
        .rank(ascending=False, method="min")
        .astype(int)
    )
    cand = cand.merge(
        seats[["election_year", "office", "seats"]], on=["election_year", "office"], how="left"
    )
    cand["elected"] = cand["rank"] <= cand.seats
    meas = (
        r[r.office == "measure"]
        .pivot_table(
            index=["election_year", "contest", "measure"],
            columns="option",
            values="votes",
            aggfunc="sum",
        )
        .reset_index()
    )
    meas = meas.rename(columns={"Yes": "yes_votes", "No": "no_votes"})
    meas["passed"] = meas.yes_votes > meas.no_votes
    return cand, meas


KEY = ["committee_number", "target_kind", "office", "candidate_name_ballot", "measure"]


def row_problems(x: pd.DataFrame) -> list[str]:
    """Rules every hand-maintained row must meet (the lookup is read as strings)."""
    out = []
    dup = x[x.duplicated(KEY, keep=False)]
    if len(dup):
        out.append(f"duplicate targets: {sorted(set(dup.committee_number))}")
    cand = x.target_kind.eq("candidate")
    on = cand & x.status.eq("on_ballot")
    bad = x[on & (~x.office.isin(["council", "mayor"]) | x.candidate_name_ballot.eq(""))]
    if len(bad):
        out.append(
            f"on-ballot candidate rows need office and ballot name: {sorted(set(bad.committee_number))}"
        )
    bad = x[cand & ~x.side.isin(["support", "oppose"])]
    if len(bad):
        out.append(f"candidate rows need side support/oppose: {sorted(set(bad.committee_number))}")
    bad = x[x.target_kind.eq("measure") & x.status.eq("on_ballot") & x.measure.eq("")]
    if len(bad):
        out.append(f"on-ballot measure rows need a measure: {sorted(set(bad.committee_number))}")
    bad = x[~x.target_kind.isin(["candidate", "measure"]) & x.status.ne("unknown")]
    if len(bad):
        out.append(
            f"rows without a target must be status unknown: {sorted(set(bad.committee_number))}"
        )
    bad = x[x.confidence.ne("high") & x.note.str.strip().eq("")]
    if len(bad):
        out.append(f"medium/low rows need a note: {sorted(set(bad.committee_number))}")
    bad = x[x.evidence_url.ne("") & ~x.evidence_url.str.match(r"https?://")]
    if len(bad):
        out.append(f"evidence_url must be a URL: {sorted(set(bad.committee_number))}")
    return out


def build() -> pd.DataFrame:
    x = pd.read_csv(XWALK, dtype=str, keep_default_na=False)
    k = pd.read_csv(config.DATASET / "committees.csv")
    problems = []
    missing = set(k.committee_number) - set(x.committee_number)
    extra = set(x.committee_number) - set(k.committee_number)
    if missing:
        problems.append(f"committees missing from the crosswalk: {sorted(missing)}")
    if extra:
        problems.append(f"crosswalk rows for unknown committees: {sorted(extra)}")
    for col, allowed in (
        ("target_kind", TARGET_KINDS),
        ("side", SIDES),
        ("status", STATUSES),
        ("confidence", CONFIDENCE),
    ):
        bad = set(x[col]) - allowed
        if bad:
            problems.append(f"{col}: unexpected values {sorted(bad)}")
    problems += row_problems(x)
    cand, meas = outcomes()
    x["election_year"] = x.election_year.astype(int)
    c = x[x.target_kind == "candidate"].merge(
        cand[["election_year", "office", "option", "contest", "votes", "rank", "seats", "elected"]],
        left_on=["election_year", "office", "candidate_name_ballot"],
        right_on=["election_year", "office", "option"],
        how="left",
        suffixes=("", "_sov"),
    )
    unmatched = c[(c.status == "on_ballot") & c.votes.isna()]
    if len(unmatched):
        problems.append(
            "candidates marked on_ballot but not in the results: "
            + "; ".join(
                f"{r.election_year} {r.candidate_name_ballot}" for r in unmatched.itertuples()
            )
        )
    m = x[x.target_kind == "measure"].merge(
        meas, on=["election_year", "measure"], how="left", suffixes=("", "_sov")
    )
    unmatched = m[(m.status == "on_ballot") & m.yes_votes.isna()]
    if len(unmatched):
        problems.append(
            "measures marked on_ballot but not in the results: "
            + "; ".join(f"{r.election_year} {r.measure}" for r in unmatched.itertuples())
        )
    for f in (c, m):  # the contest as named in the Statement of Votes, when on the ballot
        f["contest"] = f.contest_sov.where(f.contest_sov.notna(), f.contest)
    other = x[~x.target_kind.isin(["candidate", "measure"])]
    out = pd.concat(
        [c.drop(columns=["option", "contest_sov"]), m.drop(columns=["contest_sov"]), other],
        ignore_index=True,
    )
    names = dict(zip(k.committee_number, k.committee_name, strict=True))
    types = dict(zip(k.committee_number, k.committee_type_code, strict=True))
    out["committee_name"] = out.committee_number.map(names)
    out["committee_type_code"] = out.committee_number.map(types)
    # the target's outcome (measure passed / candidate elected), flipped for "oppose"
    outcome = out.passed.where(out.target_kind.eq("measure"), out.elected).astype("boolean")
    out["side_won"] = outcome.where(out.side.eq("support"), ~outcome).where(
        out.side.isin(["support", "oppose"])
    )
    cols = [
        "election_year",
        "committee_number",
        "committee_name",
        "committee_type_code",
        "target_kind",
        "office",
        "candidate_name_ballot",
        "measure",
        "contest",
        "side",
        "status",
        "votes",
        "rank",
        "seats",
        "elected",
        "yes_votes",
        "no_votes",
        "passed",
        "side_won",
        "confidence",
        "evidence_url",
        "note",
    ]
    for col in cols:
        if col not in out:
            out[col] = pd.NA
    for col in ("votes", "rank", "seats", "yes_votes", "no_votes"):
        out[col] = pd.to_numeric(out[col]).astype("Int64")
    out = (
        out[cols]
        .sort_values(
            ["election_year", "committee_number", "target_kind", "measure", "candidate_name_ballot"]
        )
        .reset_index(drop=True)
    )
    if problems:
        for p in problems:
            log.error("crosswalk", problem=p)
        raise SystemExit("committee crosswalk failed validation (see errors above)")
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--refresh-results",
        action="store_true",
        help=f"re-extract city contests from {ELECTION_RESULTS_REPO}@{ELECTION_RESULTS_COMMIT[:7]}",
    )
    args = p.parse_args(argv)
    if args.refresh_results or not RESULTS.exists():
        refresh_results()
    out = build()
    out.to_csv(OUT, index=False, lineterminator="\n")
    log.info(
        "wrote",
        file=str(config.display_path(OUT)),
        rows=len(out),
        committees=out.committee_number.nunique(),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
