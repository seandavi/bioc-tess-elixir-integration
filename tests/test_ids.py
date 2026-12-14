from bits.ids import best_key, doi, event_key, github_repo, normalize_url, strong_keys, youtube_id


def test_youtube_id():
    for u in [
        "https://www.youtube.com/watch?v=uuhmcx9aiVM&t=10s",
        "https://youtu.be/uuhmcx9aiVM?si=abc",
        "https://www.youtube.com/embed/uuhmcx9aiVM",
        "https://youtube.com/live/uuhmcx9aiVM",
    ]:
        assert youtube_id(u) == "uuhmcx9aiVM", u
    assert youtube_id("https://www.youtube.com/playlist?list=PL123") is None
    assert youtube_id("https://example.org/watch?v=uuhmcx9aiVM") is None


def test_normalize_url():
    assert normalize_url("http://WWW.Example.org/a/b/index.html#x") == "https://example.org/a/b"
    assert (
        normalize_url("https://example.org/?utm_source=x&b=2&a=1") == "https://example.org?a=1&b=2"
    )
    assert (
        normalize_url("https://youtu.be/uuhmcx9aiVM") == "https://youtube.com/watch?v=uuhmcx9aiVM"
    )
    assert normalize_url("https://example.org/") == normalize_url("https://example.org")


def test_github_repo():
    assert github_repo("https://github.com/Bioconductor/CSAMA.git") == "bioconductor/csama"
    assert github_repo("https://github.com/Bioconductor/CSAMA/") == "bioconductor/csama"
    assert github_repo("https://carpentries-incubator.github.io/bioc-intro/") == (
        "carpentries-incubator/bioc-intro"
    )
    # pages inside a repo are not the repo
    assert github_repo("https://github.com/Bioconductor/CSAMA/tree/main/lab") is None
    assert github_repo("https://github.com/Bioconductor/CSAMA/tree/main/lab", root_only=False)
    assert github_repo("https://github.com/orgs/Bioconductor") is None
    assert github_repo("https://seandavi.github.io/") == "seandavi/seandavi.github.io"


def test_doi():
    assert doi("https://doi.org/10.5281/ZENODO.123") == "10.5281/zenodo.123"
    assert doi("https://zenodo.org/records/123") == "10.5281/zenodo.123"
    assert doi("https://example.org/x") is None


def test_event_key():
    assert event_key("BioC 2024") == event_key("Bioc2024") == "event:bioc2024"


def test_strong_keys_and_best():
    o = {
        "url": "https://github.com/a/b",
        "urls": ["https://a.github.io/b/", "https://youtu.be/uuhmcx9aiVM", "https://x.org/p"],
        "ids": {"doi": "10.1/X"},
    }
    ks = strong_keys(o)
    assert ks == {"github:a/b", "youtube:uuhmcx9aiVM", "url:https://x.org/p", "doi:10.1/x"}
    assert best_key(ks) == "doi:10.1/x"


def test_event_records_keyed_by_name():
    o = {"kind": "event", "event": "BioC 2024", "url": "https://bioc2024.bioconductor.org/"}
    assert best_key(strong_keys(o)) == "event:bioc2024"
    assert "event:bioc2024" not in strong_keys({**o, "kind": "workshop"})
