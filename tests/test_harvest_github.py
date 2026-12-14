from collections import Counter

from bits.harvest import github
from bits.model import errors


def test_github_normalize():
    recs = list(github.normalize())
    assert all(not errors(r) for r in recs), [(r["id"], errors(r)) for r in recs if errors(r)]
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids))
    assert len(recs) >= 150
    assert not any(i.startswith("github:bioc/") for i in ids)
    kinds = Counter(r["kind"] for r in recs)
    assert kinds["workshop"] >= 100 and kinds["course-run"] >= 8

    by_id = {r["id"]: r for r in recs}
    run = by_id["github:bioconductor/2024-09-02-biocintro-eurobioc"]
    assert run["kind"] == "course-run" and run["start_date"] == "2024-09-02"
    assert {"type": "run-of", "target": "github:carpentries-incubator/bioc-intro"} in run[
        "relations"
    ]
    assert {"type": "part-of", "target": "event:eurobioc2024"} in run["relations"]

    osca = by_id["github:bioconductor/ismb.osca"]
    assert osca["url"] == "https://bioconductor.github.io/ISMB.OSCA/"
    assert {"type": "based-on", "target": github.TEMPLATE} in osca["relations"]
    assert any(p["name"] == "Ludwig Geistlinger" for p in osca["people"])


def test_parse_authors_r():
    expr = """c(person("Sean", "Davis", role = c("aut", "cre"),
                comment = c(ORCID = "0000-0002-8991-6458")),
              person(given = c("Ann", "B."), family = "Lee", role = "ctb"))"""
    assert github.parse_authors_r(expr) == [
        {"name": "Sean Davis", "orcid": "0000-0002-8991-6458", "role": "author"},
        {"name": "Ann B. Lee", "role": "contributor"},
    ]
