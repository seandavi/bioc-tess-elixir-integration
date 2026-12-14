from bits.harvest import coursetsv
from bits.model import errors


def test_normalize_snapshot():
    recs = list(coursetsv.normalize())
    assert all(not errors(r) for r in recs)
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))
    rows = [r for r in recs if not r["id"].startswith("coursetsv:course-")]
    assert len(rows) >= 400
    assert sum(r["kind"] == "collection" for r in recs) >= 2


def test_row_and_group_spot_checks():
    by_id = {r["id"]: r for r in coursetsv.normalize()}
    talk = by_id[
        "coursetsv:2026-08-27-biocdevelforum-anvl-accelerated-array-computing-and-code-transfor"
    ]
    assert talk["kind"] == "video"
    assert talk["ids"] == {"youtube": "uuhmcx9aiVM"}
    assert talk["people"] == [{"name": "Sebastian Fischer", "role": "instructor"}]
    assert talk["relations"] == [{"type": "part-of", "target": "coursetsv:course-biocdevelforum"}]

    csama = by_id["coursetsv:course-csama2016"]
    assert csama["kind"] == "event"
    assert csama["event"] == "CSAMA2016"
    assert csama["end_date"] >= csama["start_date"]
    members = [
        r
        for r in by_id.values()
        if {"type": "part-of", "target": csama["id"]} in r.get("relations", [])
    ]
    assert len(members) == 30


def test_reversed_dates_are_not_guessed():
    reversed_row = next(
        r
        for r in coursetsv.normalize()
        if r.get("extra", {}).get("date_raw", "").endswith("2013-06-28")
    )
    assert "end_date" not in reversed_row
