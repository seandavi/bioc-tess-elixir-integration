from bits.harvest import tess
from bits.model import errors


def test_tess_normalize():
    recs = list(tess.normalize())
    assert len(recs) >= 100
    assert [e for r in recs for e in errors(r)] == []
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))

    by_id = {r["id"]: r for r in recs}
    lesson = by_id[
        "tess:hub/materials/bioconductor-carpentry-introduction-to-data-analysis-with-r-and-bioconductor"
    ]
    assert lesson["kind"] == "lesson"
    assert (
        lesson["url"] == "https://carpentries-incubator.github.io/bioc-intro/"
    )  # the resource, not the TeSS page
    assert lesson["extra"]["tess_url"].startswith("https://bioconductor.tesshub.org/materials/")
    assert (
        lesson["ids"]["tess"]
        == "bioconductor-carpentry-introduction-to-data-analysis-with-r-and-bioconductor"
    )

    playlist = by_id["tess:hub/materials/eurobioc2026-videos"]
    assert playlist["kind"] == "collection"
    assert playlist["url"].startswith("https://www.youtube.com/playlist?list=")

    assert {r["extra"]["instance"] for r in recs} == {"hub", "elixir"}
    assert any(r["kind"] in {"event", "course-run"} for r in recs)
