from bits.harvest import glittr
from bits.io import read_snapshot
from bits.model import errors


def test_glittr_snapshot_normalizes():
    catalog = read_snapshot("glittr", "repositories.json")["data"]
    assert len(catalog) > 800  # the whole catalog is snapshotted
    recs = list(glittr.normalize())
    assert all(not errors(r) for r in recs)
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))
    assert len(recs) >= 30
    assert len(recs) == sum(glittr.is_bioconductor_related(r) for r in catalog)
    osta = next(r for r in recs if r["id"] == "glittr:lmweber/osta")
    assert osta["ids"]["github"] == "lmweber/osta"
    assert osta["kind"] == "book" and osta["metrics"]["stars"] > 0
