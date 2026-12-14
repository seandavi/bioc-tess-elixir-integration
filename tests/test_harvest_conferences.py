from collections import Counter

from bits.harvest import conferences
from bits.model import errors


def test_conferences_normalize():
    recs = list(conferences.normalize())
    assert [e for r in recs for e in errors(r)] == []
    assert len({r["id"] for r in recs}) == len(recs)
    kinds = Counter(r["kind"] for r in recs)
    assert kinds["event"] >= 25
    assert kinds["workshop"] >= 80 and kinds["presentation"] >= 250 and kinds["poster"] >= 200
    by_id = {r["id"]: r for r in recs}

    assert by_id["conferences:BioC2023"]["url"] == "https://bioc2023.bioconductor.org/"
    hpc = by_id["conferences:BioC2023/day1_1400_Workshop_paper48"]
    assert hpc["kind"] == "workshop"
    assert hpc["url"] == "https://bioc2023.bioconductor.org/abstracts/paper48/"
    assert hpc["ids"]["youtube"] == "WpwH47x-f7I"
    assert {"type": "part-of", "target": "event:bioc2023"} in hpc["relations"]

    # Older Hugo page with the abstract inline; the single repo named is the workshop's.
    pca = by_id["conferences:BioC2021/workshops/paper27"]
    assert pca["title"] == "Dimension Reduction for Beginners"
    assert pca["urls"] == ["https://github.com/aedin/PCAworkshop"]

    # Hugo template leftovers (identical files copied across repos) are dropped.
    assert not any(r["id"].startswith("conferences:BiocAsia2024/") for r in recs)
    assert not any(r["id"].startswith("conferences:BioCAsia2022/") for r in recs)
