from bits.harvest import events
from bits.ids import event_key
from bits.model import errors


def test_normalize_snapshot():
    recs = list(events.normalize())
    assert all(not errors(r) for r in recs)
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))
    assert len(recs) >= 150
    assert all(r["kind"] == "event" for r in recs)
    keys = [event_key(r["event"]) for r in recs]
    assert len(keys) == len(set(keys))


def test_spot_checks():
    by_id = {r["id"]: r for r in events.normalize()}
    bioc = by_id["events:BioC2015"]
    assert event_key(bioc["event"]) == "event:bioc2015"
    assert (bioc["start_date"], bioc["end_date"]) == ("2015-07-20", "2015-07-22")
    assert bioc["url"] == "https://bioconductor.org/help/course-materials/2015/BioC2015/"
    # repeated runs of one external course page must not share a url (dedup would merge them)
    runs = [
        r for r in by_id.values() if r.get("extra", {}).get("link_url", "").endswith("/course19/")
    ]
    assert len(runs) >= 2
    assert len({r["url"] for r in runs}) == len(runs)
    assert "end_date" not in by_id["events:CSAMA2024"]  # source has end before start
