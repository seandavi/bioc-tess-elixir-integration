from bits.render import profile_errors, render


def ent(id_, kind, url, **kw):
    return {
        "id": id_,
        "kind": kind,
        "title": kw.pop("title", id_),
        "url": url,
        "keywords": kw.pop("keywords", []),
        "same_as": [],
        **kw,
    }


ENTS = [
    ent(
        "github:a/ws",
        "workshop",
        "https://a.github.io/ws/",
        description="A workshop.",
        people=[{"name": "Ada", "orcid": "0000-0002-1825-0097", "role": "author"}],
        packages=["DESeq2"],
        event="BioC2024",
        relations=[{"type": "part-of", "target": "event:bioc2024-workshops"}],
    ),
    ent("event:bioc2024-workshops", "collection", "https://bioc2024.bioconductor.org/workshops"),
    ent(
        "youtube:uuhmcx9aiVM",
        "video",
        "https://youtube.com/watch?v=uuhmcx9aiVM",
        relations=[{"type": "recorded-at", "target": "github:a/ws"}],
    ),
    ent("github:x/course", "course", "https://x.org/course", description="Course."),
    ent(
        "url:run1",
        "course-run",
        "https://x.org/course/2024",
        course_mode="onsite",
        location="Bressanone",
        start_date="2024-06-01",
        relations=[{"type": "run-of", "target": "github:x/course"}],
    ),
    ent("doi:10.1/ds", "dataset", "https://doi.org/10.1/ds"),
    ent("github:h/h", "workshop", "https://h.org", hidden="out of scope"),
]


def test_render_materials_and_courses():
    materials, courses, rejected = render(ENTS)
    assert rejected == []
    by = {m["@id"]: m for m in materials}
    assert set(by) == {
        "https://a.github.io/ws/",
        "https://bioc2024.bioconductor.org/workshops",
        "https://youtube.com/watch?v=uuhmcx9aiVM",
    }  # dataset, hidden, course-run excluded
    ws = by["https://a.github.io/ws/"]
    assert ws["keywords"] == ["BioC2024", "Bioconductor"]
    assert ws["author"][0]["@id"] == "https://orcid.org/0000-0002-1825-0097"
    assert ws["isPartOf"][0]["@id"] == "https://bioc2024.bioconductor.org/workshops"
    assert by["https://bioc2024.bioconductor.org/workshops"]["hasPart"][0]["@id"] == ws["@id"]
    vid = by["https://youtube.com/watch?v=uuhmcx9aiVM"]
    assert vid["description"].startswith("Video: ")  # assembled when the source has none
    assert vid["recordedAt"][0]["@id"] == ws["@id"]
    (c,) = courses
    assert c["hasCourseInstance"][0]["location"] == "Bressanone"


def test_profile_schema_enforces_minimum():
    assert profile_errors({"name": "x"}, "TrainingMaterial")
    assert profile_errors({"courseMode": "onsite"}, "CourseInstance")


def test_course_run_without_location_is_rejected():
    ents = [ENTS[3], {**ENTS[4], "location": None, "course_mode": "onsite"}]
    _, courses, rejected = render(ents)
    assert courses == [] and rejected[0]["profile"] == "Course"


def test_license_url():
    from bits.render import license_url

    assert license_url("MIT + file LICENSE") == "https://spdx.org/licenses/MIT"
    assert license_url("cc-by-4.0") == "https://spdx.org/licenses/CC-BY-4.0"
    assert license_url("GPL (>= 3)") == "https://spdx.org/licenses/GPL-3.0-or-later"
    assert license_url("file LICENSE") is None
