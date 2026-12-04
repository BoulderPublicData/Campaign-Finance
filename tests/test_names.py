import pytest

from scripts import names


@pytest.mark.parametrize(
    "first,expected",
    [
        ("Jim", "James"),
        ("jim", "James"),
        ("Bob", "Robert"),
        ("Matt", "Matthew"),
        ("Peggy", "Margaret"),
        ("J Michael", "Michael"),
        ("Edward R.", "Edward"),
        ("Chris", "Chris"),
        ("Steve", "Steve"),
        ("Sam", "Sam"),  # ambiguous: left as filed
        ("Sue Ellen", "Sue Ellen"),
        ("Rachel Rose", "Rachel Rose"),  # compound given names
        ("Bob & Mary", "Bob & Mary"),
        ("John and Jane", "John and Jane"),  # joint gifts
    ],
)
def test_first_name_std(first, expected):
    assert names.first_name_std(first) == expected


@pytest.mark.parametrize(
    "first,last,is_org",
    [
        ("Livable", "Boulder", True),
        ("Airbnb", "Airbnb", True),
        ("", "Healthier Colorado", True),
        ("Allison", "Management LLC", True),
        ("Deanna", "Church", False),
        ("Peter", "Arts", False),
        ("Jim", "Smith", False),
        ("na", "Latino Task Force", True),
        ("Edward", "Jones Jr", False),
    ],
)
def test_is_organization(first, last, is_org):
    assert names.is_organization(first, last) is is_org


def test_clean_part_case_and_semicolons():
    assert names.clean_part("  marsh ") == "Marsh"
    assert names.clean_part("HEALTHIER COLORADO") == "Healthier Colorado"
    assert names.clean_part("McKinnon") == "McKinnon"
    assert names.clean_part("Foundry Group; LLC") == "Foundry Group, LLC"
    assert names.clean_part("O'NEIL") == "O'Neil"
    assert names.clean_part("EFAA") == "EFAA"  # acronym kept
    assert names.clean_part("SMITH LLC") == "Smith LLC"
    assert names.clean_part("JIM") == "Jim"


def test_person_or_org_fields():
    p = names.person_or_org("jim", "SMITH JR")
    assert p == dict(
        name="Jim Smith Jr",
        name_std="James Smith",
        first_name_std="James",
        last_name_std="Smith",
        is_organization=False,
    )
    o = names.person_or_org("Open Boulder - Lit Drop Expense", "Open Boulder")
    assert o["is_organization"] and o["name_std"] == "Open Boulder"
    assert names.person_or_org("", "Anonymous", True)["name"] == "Anonymous"


def test_nickname_table_has_no_conflicts():
    import csv

    from scripts import config

    rows = list(csv.DictReader(open(config.LOOKUPS / "nicknames.csv")))
    nicks = [r["nickname"] for r in rows]
    assert len(nicks) == len(set(nicks)), "a nickname appears twice"
    for r in rows:
        assert r["formal"] or r["note"].startswith("ambiguous"), r
