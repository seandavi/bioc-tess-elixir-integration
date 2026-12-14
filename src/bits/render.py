"""Render entities to Bioschemas JSON-LD for TeSS (#17).

normalize/entities.jsonl -> render/bioschemas/{materials,courses}.jsonld
                            render/rejected.jsonl (failed the profile schema)

Every emitted object validates against the vendored official profile JSON Schema
(schemas/bioschemas/). The schemas are permissive (they check only the minimum
fields and loose types), so they set a floor, not a quality bar.
"""

import json
from functools import cache

from jsonschema import Draft7Validator

from bits import NORMALIZE, RENDER, SCHEMAS
from bits.io import read_jsonl, write_jsonl

PROFILES = {
    "TrainingMaterial": "https://bioschemas.org/profiles/TrainingMaterial/1.0-RELEASE",
    "Course": "https://bioschemas.org/profiles/Course/1.0-RELEASE",
    "CourseInstance": "https://bioschemas.org/profiles/CourseInstance/1.0-RELEASE",
}
# Kinds rendered as TrainingMaterial. Events and course runs go elsewhere
# (events: later scope; runs: inside their Course). Datasets/software are kept
# in entities but are not training material by default (#5).
MATERIAL_KINDS = {
    "video",
    "slides",
    "workshop",
    "lesson",
    "book",
    "tutorial",
    "workflow",
    "poster",
    "presentation",
    "document",
    "collection",
    "webpage",
    "other",
}
KIND_LABEL = {"workflow": "Bioconductor workflow", "collection": "Collection"}
DEFAULT_KEYWORDS = ["Bioconductor"]


@cache
def _validator(profile: str) -> Draft7Validator:
    schema = json.loads((SCHEMAS / "bioschemas" / f"{profile}_1.0-RELEASE.json").read_text())
    # Upstream quirk: the profiles define Duration and DateTime as objects only,
    # but schema.org (and the profile's own examples, e.g. 'PT30M') use ISO 8601
    # text. Accept both; the text forms stay disjoint from sibling 'date' strings
    # in oneOf.
    text = {
        "duration": {"type": "string", "pattern": "^P"},
        "datetime": {"type": "string", "format": "date-time"},
    }
    for name, alt in text.items():
        if name in schema.get("definitions", {}):
            schema["definitions"][name] = {"anyOf": [schema["definitions"][name], alt]}
    # Format checking matters: e.g. Course keywords is oneOf[string, string+uri],
    # which only discriminates when 'uri' is actually checked.
    return Draft7Validator(schema, format_checker=Draft7Validator.FORMAT_CHECKER)


def profile_errors(obj: dict, profile: str) -> list[str]:
    return [
        f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
        for e in _validator(profile).iter_errors(obj)
    ]


def _person(p: dict) -> dict:
    out = {"@type": "Person", "name": p["name"]}
    if p.get("orcid"):
        out["@id"] = f"https://orcid.org/{p['orcid']}"
    return out


def _description(e: dict) -> str:
    """The source's description, or a factual one assembled from known fields
    (the Bioschemas minimum requires a description)."""
    if e.get("description", "").strip():
        return e["description"].strip()
    label = KIND_LABEL.get(e["kind"], e["kind"].replace("-", " ").capitalize())
    parts = [f"{label}: {e['title']}."]
    if e.get("event"):
        parts.append(f"From {e['event']}.")
    names = [p["name"] for p in e.get("people", [])][:5]
    if names:
        parts.append(f"By {', '.join(names)}.")
    return " ".join(parts)


def _keywords(e: dict) -> list[str]:
    kws = list(e.get("keywords", []))
    if e.get("event"):
        kws.append(e["event"])
    return list(dict.fromkeys(kws + DEFAULT_KEYWORDS))


# R/SPDX-ish license strings seen in sources -> SPDX ids. The profile wants a URL.
_LICENSES = {
    "ccby40": "CC-BY-4.0",
    "ccbysa40": "CC-BY-SA-4.0",
    "cc040": "CC0-1.0",
    "cc0": "CC0-1.0",
    "ccbync40": "CC-BY-NC-4.0",
    "ccbyncsa40": "CC-BY-NC-SA-4.0",
    "mit": "MIT",
    "artistic20": "Artistic-2.0",
    "gpl3": "GPL-3.0-only",
    "gpl2": "GPL-2.0-only",
    "gpl>=3": "GPL-3.0-or-later",
    "gpl>=2": "GPL-2.0-or-later",
    "apache20": "Apache-2.0",
    "bsd3clause": "BSD-3-Clause",
    "bsd2clause": "BSD-2-Clause",
    "lgpl3": "LGPL-3.0-only",
}


def license_url(s: str) -> str | None:
    """'MIT + file LICENSE' -> https://spdx.org/licenses/MIT; URLs pass through;
    unknown strings ('file LICENSE', 'other') -> None."""
    s = s.strip()
    if s.startswith(("http://", "https://")):
        return s
    first = s.split("|")[0].split("+")[0]
    key = first.lower().replace("license", "").replace("version", "")
    key = "".join(c for c in key if c.isalnum() or c in ">=")
    key = key.replace("gpl>=30", "gpl>=3").replace("gpl30", "gpl3")
    spdx = _LICENSES.get(key)
    return f"https://spdx.org/licenses/{spdx}" if spdx else None


def _date(s: str | None) -> str | None:
    """Profile wants a full date: truncate datetimes, drop year-only/year-month."""
    return s[:10] if s and len(s) >= 10 else None


def _ref(target: str, entities: dict) -> dict | None:
    """A {'@id': url, 'name': ...} reference to another entity, if we know it."""
    t = entities.get(target)
    if not t:
        return None
    return {"@id": t["url"], "name": t["title"]}


def _common(e: dict, profile: str, type_: str) -> dict:
    out = {
        "@context": "https://schema.org/",
        "@type": type_,
        "@id": e["url"],
        "http://purl.org/dc/terms/conformsTo": {"@id": PROFILES[profile], "@type": "CreativeWork"},
        "name": e["title"],
        "description": _description(e),
        "keywords": _keywords(e),
        "url": e["url"],
    }
    if e.get("same_as"):
        out["sameAs"] = e["same_as"]
    if e.get("topics"):
        out["about"] = [{"@type": "DefinedTerm", "@id": t} for t in e["topics"]]
    if e.get("level"):
        out["educationalLevel"] = e["level"]
    if e.get("audience"):
        out["audience"] = [{"@type": "Audience", "audienceType": a} for a in e["audience"]]
    if e.get("license") and (lic := license_url(e["license"])):
        out["license"] = lic
    if e.get("duration"):
        out["timeRequired"] = e["duration"]
    if e.get("packages"):
        out["mentions"] = [
            {
                "@type": "SoftwareApplication",
                "name": p,
                "url": f"https://bioconductor.org/packages/{p}",
            }
            for p in e["packages"]
        ]
    return out


def material(e: dict, entities: dict, parts: dict) -> dict:
    out = _common(e, "TrainingMaterial", "LearningResource")
    out["learningResourceType"] = e["kind"]
    if doi := e.get("ids", {}).get("doi"):
        out["identifier"] = f"https://doi.org/{doi}"
    authors = [
        p for p in e.get("people", []) if p.get("role") in (None, "author", "speaker", "instructor")
    ]
    if authors:
        out["author"] = [_person(p) for p in authors]
    contributors = [p for p in e.get("people", []) if p.get("role") in ("contributor", "organizer")]
    if contributors:
        out["contributor"] = [_person(p) for p in contributors]
    for src, dst in (
        ("date_published", "datePublished"),
        ("date_modified", "dateModified"),
        ("language", "inLanguage"),
        ("version", "version"),
    ):
        if e.get(src):
            out[dst] = e[src]
    rels = e.get("relations", [])
    part_of = [
        r for r in (_ref(x["target"], entities) for x in rels if x["type"] == "part-of") if r
    ]
    if part_of:
        out["isPartOf"] = part_of
    recorded = [
        {"@type": "Event", **r}
        for r in (_ref(x["target"], entities) for x in rels if x["type"] == "recorded-at")
        if r
    ]
    if recorded:
        out["recordedAt"] = recorded
    if parts.get(e["id"]):
        out["hasPart"] = [r for r in (_ref(p, entities) for p in parts[e["id"]]) if r]
    return out


def course_instance(run: dict) -> dict:
    out = {"@type": "CourseInstance", "name": run["title"], "url": run["url"]}
    if run.get("course_mode"):
        out["courseMode"] = run["course_mode"]
    if run.get("location"):
        out["location"] = run["location"]
    elif run.get("course_mode") == "online":
        out["location"] = {"@type": "VirtualLocation", "url": run["url"]}
    for src, dst in (("start_date", "startDate"), ("end_date", "endDate")):
        if d := _date(run.get(src)):
            out[dst] = d
    instructors = [p for p in run.get("people", []) if p.get("role") in (None, "instructor")]
    if instructors:
        out["instructor"] = [_person(p) for p in instructors]
    return out


def course(e: dict, runs: list[dict]) -> dict:
    out = _common(e, "Course", "Course")
    out["keywords"] = ", ".join(out["keywords"])  # Course profile: one comma-delimited string
    if runs:
        out["hasCourseInstance"] = [course_instance(r) for r in runs]
    return out


def render(entities_list: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Returns (materials, courses, rejected)."""
    entities = {e["id"]: e for e in entities_list if not e.get("hidden")}
    parts, runs = {}, {}
    for e in entities.values():
        for r in e.get("relations", []):
            if r["type"] == "part-of":
                parts.setdefault(r["target"], []).append(e["id"])
            elif r["type"] == "run-of":
                runs.setdefault(r["target"], []).append(e)
    materials, courses, rejected = [], [], []

    def emit(e, obj, profile, bucket):
        errs = profile_errors(obj, profile)
        if profile == "Course":
            for ci in obj.get("hasCourseInstance", []):
                errs += [f"hasCourseInstance: {x}" for x in profile_errors(ci, "CourseInstance")]
        if errs:
            rejected.append({"id": e["id"], "profile": profile, "errors": errs})
        else:
            bucket.append(obj)

    for e in entities.values():
        if e["kind"] in MATERIAL_KINDS:
            emit(e, material(e, entities, parts), "TrainingMaterial", materials)
        elif e["kind"] == "course":
            emit(
                e,
                course(e, sorted(runs.get(e["id"], []), key=lambda r: r.get("start_date", ""))),
                "Course",
                courses,
            )
    return materials, courses, rejected


def run() -> dict:
    ents = (
        list(read_jsonl(NORMALIZE / "entities.jsonl"))
        if (NORMALIZE / "entities.jsonl").exists()
        else []
    )
    materials, courses, rejected = render(ents)
    out = RENDER / "bioschemas"
    out.mkdir(parents=True, exist_ok=True)
    for name, objs in (("materials", materials), ("courses", courses)):
        objs.sort(key=lambda o: o["@id"])
        (out / f"{name}.jsonld").write_text(json.dumps(objs, indent=1, ensure_ascii=False) + "\n")
    write_jsonl(RENDER / "rejected.jsonl", rejected)
    return {
        "entities": len(ents),
        "materials": len(materials),
        "courses": len(courses),
        "rejected": len(rejected),
    }
