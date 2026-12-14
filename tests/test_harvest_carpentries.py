from bits.harvest import carpentries
from bits.model import errors


def test_carpentries_normalize():
    recs = list(carpentries.normalize())
    assert all(not errors(r) for r in recs), [(r["id"], errors(r)) for r in recs if errors(r)]
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))
    lessons = [r for r in recs if "/" not in r["source"]["native_id"]]
    assert len(lessons) == 4 and len(recs) >= 25

    by_id = {r["id"]: r for r in recs}
    intro = by_id["carpentries:bioc-intro"]
    assert intro["url"] == "https://carpentries-incubator.github.io/bioc-intro/"
    assert intro["ids"]["github"] == "carpentries-incubator/bioc-intro"
    ep = by_id["carpentries:bioc-intro/10-data-organisation"]
    assert (
        ep["url"] == "https://carpentries-incubator.github.io/bioc-intro/10-data-organisation.html"
    )
    assert ep["relations"] == [{"type": "part-of", "target": "carpentries:bioc-intro"}]
