from bits.harvest import workflows
from bits.model import errors


def test_workflows_snapshot_normalizes():
    recs = list(workflows.normalize())
    assert all(not errors(r) for r in recs)
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))
    assert len(recs) >= 25
    assert "workflows:SingscoreAMLMutations" not in ids  # VIEWS placeholder, Title: ERROR
    rnaseq = next(r for r in recs if r["id"] == "workflows:rnaseqGene")
    assert rnaseq["kind"] == "workflow"
    assert rnaseq["url"] == "https://bioconductor.org/packages/rnaseqGene"
    assert rnaseq["ids"]["package"] == "rnaseqGene"


def test_people_roles_and_splitting():
    people = workflows._people(
        "Ann Lee [aut, cre], Bo Ng and Cy Wu [ctb] (<https://orcid.org/0000-0002-1825-0097>)"
    )
    assert [p["name"] for p in people] == ["Ann Lee", "Bo Ng", "Cy Wu"]
    assert people[0]["role"] == "author" and people[2]["role"] == "contributor"
    assert people[2]["orcid"] == "0000-0002-1825-0097"
