from collections import Counter

from bits.harvest import orchestra
from bits.model import errors


def test_orchestra_normalize():
    recs = list(orchestra.normalize())
    assert [e for r in recs for e in errors(r)] == []
    assert len({r["id"] for r in recs}) == len(recs)
    kinds = Counter(r["kind"] for r in recs)
    assert kinds["workshop"] >= 75 and kinds["software"] >= 6
    by_id = {r["id"]: r for r in recs}

    voyager = by_id["orchestra:bioc2023voyager"]
    assert voyager["url"] == "https://github.com/lambdamoses/VoyagerWorkshop"
    assert voyager["ids"]["github"] == "lambdamoses/voyagerworkshop"
    assert voyager["event"] == "BioC 2023"
    assert {"type": "part-of", "target": "event:bioc2023"} in voyager["relations"]
    assert voyager["launch_url"].endswith("tool_id=interactivetool_biocworkshop_bioc2023voyager")

    # Present only in the live panel; launch counts come from the /stats bot reply.
    makepkg = by_id["orchestra:bioc2024makepkg"]
    assert makepkg["title"] == "Introduction to Package Development"
    assert makepkg["metrics"]["launches"] > 0

    # RStudio environments are software, not part of any event.
    assert by_id["orchestra:biocrstudio320"]["kind"] == "software"
    assert "event" not in by_id["orchestra:biocrstudio320"]
