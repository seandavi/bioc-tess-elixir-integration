from bits.harvest import books
from bits.model import errors


def test_books_snapshot_normalizes():
    recs = list(books.normalize())
    assert all(not errors(r) for r in recs)
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))
    assert len(recs) >= 100
    osca = next(r for r in recs if r["id"] == "books:OSCA")
    assert osca["kind"] == "book"
    assert osca["ids"]["package"] == "OSCA"
    assert any(r["id"] == "books:OSCA.intro" for r in recs)
    # chapters point at their book; external books have no package id
    assert any(
        r["kind"] == "lesson" and {"type": "part-of", "target": "books:OMA"} in r["relations"]
        for r in recs
    )
    msmb = next(r for r in recs if "huber" in r["id"])
    assert "ids" not in msmb
