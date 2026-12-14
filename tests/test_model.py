import json

from bits.io import write_jsonl
from bits.model import errors, validate_file

GOOD = {
    "id": "youtube:uuhmcx9aiVM",
    "source": {"name": "youtube", "native_id": "uuhmcx9aiVM"},
    "kind": "video",
    "title": "anvl: Accelerated Array Computing",
    "url": "https://www.youtube.com/watch?v=uuhmcx9aiVM",
    "keywords": [],
    "ids": {"youtube": "uuhmcx9aiVM"},
    "date_published": "2026-08-27",
    "people": [{"name": "Sebastian Fischer", "role": "speaker"}],
    "relations": [{"type": "part-of", "target": "youtube_playlist:PLxyz"}],
}


def test_good_record_validates():
    assert errors(GOOD) == []


def test_bad_records_rejected():
    assert errors({**GOOD, "kind": "podcast"})
    assert errors({**GOOD, "url": "not a url"})
    assert errors({**GOOD, "surprise": 1})  # no unknown top-level fields; use extra
    assert errors({k: v for k, v in GOOD.items() if k != "title"})
    assert errors({**GOOD, "people": [{"name": "X", "orcid": "nope"}]})
    assert errors({**GOOD, "ids": {"github": "Owner/Repo"}})  # must be lowercase


def test_validate_file_flags_duplicates_and_id_mismatch(tmp_path):
    p = tmp_path / "x.jsonl"
    write_jsonl(p, [GOOD, GOOD, {**GOOD, "id": "youtube:other"}])
    probs = validate_file(p)
    assert any("duplicate id" in x for x in probs)
    assert any("id != source" in x for x in probs)
    assert json.loads(p.read_text().splitlines()[0])["id"] == "youtube:other"  # sorted
