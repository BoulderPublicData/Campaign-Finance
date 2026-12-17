"""Rules for the committee crosswalk: the hand-maintained lookup and the built table."""

import pandas as pd
import pytest

from scripts import config, crosswalk

OUT = config.DATASET / "committee-crosswalk.csv"


def lookup():
    return pd.read_csv(crosswalk.XWALK, dtype=str, keep_default_na=False)


def built():
    if not OUT.exists():
        pytest.skip("committee-crosswalk.csv not built")
    return pd.read_csv(OUT, low_memory=False)


def test_lookup_rows_meet_the_rules():
    assert crosswalk.row_problems(lookup()) == []


def test_lookup_vocabularies():
    x = lookup()
    assert set(x.target_kind) <= crosswalk.TARGET_KINDS
    assert set(x.side) <= crosswalk.SIDES
    assert set(x.status) <= crosswalk.STATUSES
    assert set(x.confidence) <= crosswalk.CONFIDENCE


@pytest.mark.parametrize(
    "change, message",
    [
        ({"side": ""}, "side support/oppose"),
        ({"candidate_name_ballot": ""}, "office and ballot name"),
        ({"confidence": "low", "note": ""}, "need a note"),
        ({"evidence_url": "boulderbeat.news/x"}, "must be a URL"),
    ],
)
def test_row_problems_catch_bad_candidate_rows(change, message):
    row = {
        "committee_number": "2099-OCC-001",
        "election_year": "2099",
        "committee_name": "Test",
        "target_kind": "candidate",
        "office": "council",
        "candidate_name_ballot": "Pat Example",
        "measure": "",
        "contest": "",
        "side": "support",
        "status": "on_ballot",
        "confidence": "high",
        "evidence_url": "",
        "note": "",
    }
    assert crosswalk.row_problems(pd.DataFrame([row])) == []
    bad = pd.DataFrame([row | change])
    assert any(message in p for p in crosswalk.row_problems(bad))


def test_row_problems_catch_duplicates_and_targetless_status():
    base = {
        "committee_number": "2099-UCC-001",
        "election_year": "2099",
        "committee_name": "Test",
        "target_kind": "slate",
        "office": "",
        "candidate_name_ballot": "",
        "measure": "",
        "contest": "",
        "side": "support",
        "status": "unknown",
        "confidence": "low",
        "evidence_url": "",
        "note": "Slate; candidates not confirmed.",
    }
    assert any("duplicate" in p for p in crosswalk.row_problems(pd.DataFrame([base, base])))
    assert any(
        "status unknown" in p
        for p in crosswalk.row_problems(pd.DataFrame([base | {"status": "on_ballot"}]))
    )


def test_seats_cover_every_candidate_contest():
    r = pd.read_csv(crosswalk.RESULTS)
    seats = pd.read_csv(crosswalk.SEATS)
    contests = set(
        map(tuple, r[r.office.isin(["council", "mayor"])][["election_year", "office"]].values)
    )
    assert contests == set(map(tuple, seats[["election_year", "office"]].values))


def test_winners_fill_every_seat():
    cand, _ = crosswalk.outcomes()
    won = cand[cand.elected].groupby(["election_year", "office"]).size()
    seats = cand.groupby(["election_year", "office"]).seats.first()
    assert (won == seats.reindex(won.index)).all()
    assert set(won.index) == set(seats.index)


def test_built_table_joins_results():
    x = built()
    on = x.status.eq("on_ballot")
    assert x[on & x.target_kind.eq("candidate")].votes.notna().all()
    assert x[on & x.target_kind.eq("measure")].passed.notna().all()


def test_side_won_follows_side():
    x = built()
    sided = x.side.isin(["support", "oppose"])
    for kind, col in (("candidate", "elected"), ("measure", "passed")):
        r = x[x.target_kind.eq(kind) & x[col].notna() & sided]
        won = r[col].astype(bool)
        assert (r.side_won == won.where(r.side.eq("support"), ~won)).all()
    assert x.side_won[~sided].isna().all()


def test_ranked_choice_mayors_keep_their_last_round_votes():
    cand, _ = crosswalk.outcomes()
    m = cand[(cand.office == "mayor") & (cand.election_year == 2023)].set_index("option")
    assert m.loc["Nicole Speer", "votes"] == 6369  # eliminated in round 2, not 0
    assert m["rank"].to_dict() == {
        "Aaron Brockett": 1,
        "Bob Yates": 2,
        "Nicole Speer": 3,
        "Paul Tweedlie": 4,
    }
