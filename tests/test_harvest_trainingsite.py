from bits.harvest import trainingsite
from bits.model import errors


def test_trainingsite_snapshot_normalizes():
    recs = list(trainingsite.normalize())
    assert all(not errors(r) for r in recs)
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))
    assert len(recs) >= 80
    kinds = {r["kind"] for r in recs}
    assert {"course-run", "course", "video", "collection", "lesson"} <= kinds
    nairobi = next(r for r in recs if r["id"].endswith("2025-03-24-nairobi"))
    assert nairobi["start_date"] == "2025-03-24" and nairobi["end_date"] == "2025-03-28"
    assert nairobi["description"]  # from the page hosted on the site
    video = next(r for r in recs if r["id"] == "trainingsite:bioc-africa/ZbwOvgVTWF8")
    assert video["ids"]["youtube"] == "ZbwOvgVTWF8" and video["start_date"] == "2026-04-15"
    # a run must not share its URL with the course it runs, or dedup would merge them
    urls = [r["url"] for r in recs if r["kind"] in ("course", "course-run")]
    assert any("physalia-courses.org" in u for u in urls)
    runs = [r for r in recs if r["kind"] == "course-run" and "physalia" in r["id"]]
    assert all("physalia-courses.org" not in r["url"] for r in runs)


def test_parse_dates():
    p = trainingsite.parse_dates
    assert p("24-28 March 2025") == ("2025-03-24", "2025-03-28")
    assert p("31 July-1 August 2023") == ("2023-07-31", "2023-08-01")
    assert p("1, 8, 15, 22 June 2022") == ("2022-06-01", "2022-06-22")
    assert p("21-Mar-25") == ("2025-03-21", "2025-03-21")
    assert p("Mar 2024") == ("2024-03", None)
    assert p("2022") == ("2022", None)
    assert p("TBD") == (None, None)
