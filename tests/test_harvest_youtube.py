from collections import Counter

from bits.harvest import youtube
from bits.model import errors


def test_youtube_normalize_snapshot():
    obs = list(youtube.normalize())
    assert [e for o in obs for e in errors(o)] == []
    ids = [o["id"] for o in obs]
    assert len(ids) == len(set(ids))
    kinds = Counter(o["kind"] for o in obs)
    assert kinds["collection"] >= 30 and kinds["video"] >= 440

    by_id = {o["id"]: o for o in obs}
    pl = by_id["youtube:playlist-PLdl4u5ZRDMQQCyFMsvG6R3xIAXRWwc6jg"]  # BioC2024
    assert pl["kind"] == "collection" and pl["event"] == "BioC2024"
    # every playlist member is a part-of edge to an existing collection
    targets = {r["target"] for o in obs for r in o.get("relations", []) if r["type"] == "part-of"}
    assert targets <= set(ids)

    v = by_id["youtube:uuhmcx9aiVM"]
    assert v["title"] == "Developers Forum 32" and v["duration"] == "PT52M9S"
    assert v["date_published"] == "2026-10-07"
    assert any(r["target"].startswith("youtube:playlist-") for r in v["relations"])
    assert any(o["extra"].get("multi_talk") for o in obs if o["kind"] == "video")
    assert {"BioC2024", "EuroBioC2025", "GBCC2025"} <= {o.get("event") for o in obs}
