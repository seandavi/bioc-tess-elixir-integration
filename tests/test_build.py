from bits.build import build
from bits.io import write_jsonl


def obs(source, native, url, **kw):
    return {
        "id": f"{source}:{native}",
        "source": {"name": source, "native_id": native},
        "kind": kw.pop("kind", "workshop"),
        "title": kw.pop("title", native),
        "url": url,
        "keywords": kw.pop("keywords", []),
        **kw,
    }


def run(tmp_path, records, overrides=""):
    o, v = tmp_path / "obs", tmp_path / "ovr"
    write_jsonl(o / "all.jsonl", records)
    v.mkdir(exist_ok=True)
    if overrides:
        (v / "x.yaml").write_text(overrides)
    ents, xw, warn, probs = build(o, v)
    return {e["id"]: e for e in ents}, dict((r["id"], r["entity"]) for r in xw), warn, probs


def test_links_on_shared_keys_and_picks_canonical(tmp_path):
    recs = [
        obs(
            "orchestra",
            "w1",
            "https://github.com/a/ws",
            title="Orchestra title",
            launch_url="https://workshop.bioconductor.org/x",
        ),
        obs(
            "github",
            "a/ws",
            "https://a.github.io/ws/",
            urls=["https://github.com/a/ws"],
            metrics={"stars": 5},
            keywords=["rnaseq"],
        ),
        obs(
            "youtube",
            "uuhmcx9aiVM",
            "https://youtu.be/uuhmcx9aiVM",
            kind="video",
            relations=[{"type": "recorded-at", "target": "github:a/ws"}],
        ),
    ]
    ents, xw, warn, _ = run(tmp_path, recs)
    assert xw["orchestra:w1"] == xw["github:a/ws"] == "github:a/ws"
    e = ents["github:a/ws"]
    assert e["url"] == "https://a.github.io/ws/"  # site beats repo
    assert e["title"] == "Orchestra title"  # orchestra outranks github
    assert e["keywords"] == ["rnaseq"]
    assert e["metrics"] == {"github_stars": 5}
    assert "https://github.com/a/ws" in e["same_as"]
    # video stays separate; its relation resolves to the entity id
    assert ents["youtube:uuhmcx9aiVM"]["relations"] == [
        {"type": "recorded-at", "target": "github:a/ws"}
    ]
    assert warn == []


def test_overrides_merge_split_hide_set(tmp_path):
    recs = [
        obs("coursetsv", "r1", "https://x.org/a.pdf"),
        obs("coursetsv", "r2", "https://x.org/a.pdf"),  # same-source collision
        obs("zenodo", "9", "https://zenodo.org/records/9"),
        obs("youtube", "uuhmcx9aiVM", "https://youtu.be/uuhmcx9aiVM", kind="video"),
    ]
    ents, xw, warn, _ = run(tmp_path, recs)
    assert xw["coursetsv:r1"] == xw["coursetsv:r2"]
    assert any("same source repeated" in w for w in warn)

    ovr = """
- {op: split, id: "coursetsv:r2", reason: distinct sessions}
- {op: merge, ids: ["zenodo:9", "youtube:uuhmcx9aiVM"], reason: slides + recording}
- {op: hide, id: "coursetsv:r1", reason: out of scope}
- {op: set, id: "doi:10.5281/zenodo.9", fields: {level: beginner}, reason: checked}
- {op: hide, id: "nope:1", reason: stale}
"""
    ents, xw, warn, probs = run(tmp_path, recs, ovr)
    assert probs == []
    assert xw["coursetsv:r1"] != xw["coursetsv:r2"]
    assert xw["zenodo:9"] == xw["youtube:uuhmcx9aiVM"] == "doi:10.5281/zenodo.9"
    assert ents[xw["coursetsv:r1"]]["hidden"] == "out of scope"
    assert ents["doi:10.5281/zenodo.9"]["level"] == "beginner"
    assert any("stale hide" in w for w in warn)


def test_override_problems_reported(tmp_path):
    _, _, _, probs = run(tmp_path, [], "- {op: hide, id: x}\n- {op: nuke, id: x, reason: r}\n")
    assert len(probs) == 2
