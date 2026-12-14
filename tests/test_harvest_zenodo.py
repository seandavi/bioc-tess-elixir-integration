from bits.harvest import zenodo
from bits.model import errors


def test_zenodo_normalize():
    recs = list(zenodo.normalize())
    assert len(recs) >= 100
    assert [e for r in recs for e in errors(r)] == []
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))

    by_id = {r["id"]: r for r in recs}
    talk = by_id["zenodo:15805982"]  # BioC-Africa talk at GBCC2025
    assert talk["kind"] == "presentation"
    assert talk["ids"]["doi"] == "10.5281/zenodo.15805982"
    assert talk["extra"]["concept_doi"].startswith("10.5281/zenodo.")
    assert {"type": "part-of", "target": "event:gbcc2025"} in talk["relations"]
    assert "community" in talk["extra"]["found_via"]

    release = by_id["zenodo:9811"]  # GitHub-release snapshot of a tutorial repo
    assert release["kind"] == "software"
    assert release["ids"]["github"] == "gfinak/opencytotutorial"
    assert "community" not in release["extra"]["found_via"]
