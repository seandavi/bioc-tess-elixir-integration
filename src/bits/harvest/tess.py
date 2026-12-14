"""Existing TeSS content: the Bioconductor TeSS hub and main TeSS (#16).

Two instances, snapshotted per instance:
  hub    https://bioconductor.tesshub.org   everything it holds
  elixir https://tess.elixir-europe.org     only records matching q=bioconductor

Files: <instance>-materials.json (JSON:API; its `url` is the resource's own URL,
unlike the plain materials.json list whose `url` is the TeSS page), <instance>-events.json
(plain JSON), <instance>-content_providers.json, <instance>-collections.json.

The tesshub Cloudflare rule 403s multi-parameter queries unless the request
asks for JSON via an Accept header, so every request sends one.
"""

import re

from bits import EXTRACT
from bits.http import get
from bits.ids import doi, youtube_id
from bits.io import read_snapshot, rel, write_snapshot

NAME = "tess"
INSTANCES = {
    "hub": {"base": "https://bioconductor.tesshub.org", "params": {}},
    "elixir": {"base": "https://tess.elixir-europe.org", "params": {"q": "bioconductor"}},
}
JSON = {"Accept": "application/json"}
PAGE = 100

# TeSS resource-type (lowercased) -> kind; first mapped type of a material wins.
KINDS = {
    "video": "video",
    "recorded webinar": "video",
    "book": "book",
    "lesson": "lesson",
    "e-learning": "lesson",
    "course materials": "lesson",
    "training materials": "lesson",
    "slides": "slides",
    "talk": "presentation",
    "poster": "poster",
    "online tutorial": "tutorial",
    "tutorial": "tutorial",
    "exercise": "tutorial",
    "workflow": "workflow",
    "dataset": "dataset",
    "r shiny application": "software",
    "scripts": "software",
    "software": "software",
    "documentation": "document",
    "handout": "document",
    "vignette": "document",
}


def _all_pages(url: str, params: dict) -> list:
    """Plain-JSON list endpoints (events, providers, collections), paged until short."""
    out, page = [], 1
    while True:
        batch = get(url, params={**params, "per_page": PAGE, "page": page}, headers=JSON).json()
        out += batch
        if len(batch) < PAGE:
            return out
        page += 1


def extract() -> None:
    for inst, cfg in INSTANCES.items():
        base, q = cfg["base"], cfg["params"]
        materials = get(
            f"{base}/materials.json_api",
            params={**q, "page_size": PAGE, "include_archived": "true"},
            headers=JSON,
        ).json()
        if materials["meta"]["results-count"] > len(materials["data"]):
            raise RuntimeError(f"{inst}: materials exceed one page of {PAGE}; add paging")
        write_snapshot(NAME, f"{inst}-materials.json", materials)
        write_snapshot(
            NAME,
            f"{inst}-events.json",
            _all_pages(f"{base}/events.json", {**q, "include_expired": "true"}),
        )
        write_snapshot(
            NAME, f"{inst}-content_providers.json", _all_pages(f"{base}/content_providers.json", {})
        )
        write_snapshot(NAME, f"{inst}-collections.json", _all_pages(f"{base}/collections.json", {}))


def _clean(d: dict) -> dict:
    """Drop empty values; keywords is required by the schema, so it stays."""
    return {k: v for k, v in d.items() if k == "keywords" or v not in (None, "", [], {})}


def _people(names: list[str], role: str) -> list[dict]:
    return [{"name": n.strip(), "role": role} for n in dict.fromkeys(names) if n and n.strip()]


def _topics(scientific_topics: list[dict]) -> list[str]:
    """EDAM topic URIs only; operations, formats etc. stay in extra."""
    return sorted(
        {
            t["uri"]
            for t in scientific_topics
            if re.fullmatch(r"http://edamontology\.org/topic_\d+", t["uri"])
        }
    )


def _material_kind(types: list[str]) -> str:
    return next((KINDS[t.lower()] for t in types if t.lower() in KINDS), "other")


def _material(
    inst: str, item: dict, snap: str, providers: dict, collections: dict, events: dict
) -> dict:
    a, rels = item["attributes"], item["relationships"]
    slug = a["slug"]
    base = INSTANCES[inst]["base"]
    url, source_url = a["url"], None
    kind = _material_kind(a["resource-type"])
    ids = {"tess": slug}
    relations = []
    # "watch?v=<first>&list=<id>" with an index names one video inside the playlist; without
    # an index the record is the playlist itself (else its url keys as the first video).
    if youtube_id(url) and (m := re.search(r"[?&]list=([\w-]+)", url)):
        if "index=" in url:
            relations.append({"type": "part-of", "target": f"youtube_playlist:{m.group(1)}"})
        else:
            source_url, kind = url, "collection"
            url, ids["youtube_playlist"] = (
                f"https://www.youtube.com/playlist?list={m.group(1)}",
                m.group(1),
            )
    if a.get("doi") and (d := doi(a["doi"])):
        ids["doi"] = d

    people = _people(a["authors"], "author") + _people(a["contributors"], "contributor")
    prov = (rels["content-provider"]["data"] or {}).get("id")
    obs = {
        "id": f"{NAME}:{inst}/materials/{slug}",
        "source": {"name": NAME, "native_id": f"{inst}/materials/{slug}", "snapshot": snap},
        "kind": kind,
        "title": a["title"].strip(),
        "description": (a["description"] or "").strip(),
        "keywords": list(dict.fromkeys(k.strip() for k in a["keywords"] if k.strip())),
        "url": url,
        "ids": ids,
        "people": people,
        "audience": a["target-audience"],
        "topics": _topics(a["scientific-topics"]),
        "extra": _clean(
            {
                "tess_url": f"{base}/materials/{slug}",
                "instance": inst,
                "tess_id": item["id"],
                "source_url": source_url,
                "resource_type": a["resource-type"],
                "other_types": a["other-types"],
                "content_provider": providers.get(prov),
                "collections": [
                    collections.get(c["id"], c["id"]) for c in rels["collections"]["data"]
                ],
                "events": [events.get(e["id"], e["id"]) for e in rels["events"]["data"]],
                "scraper_record": a["scraper-record"],
                "last_scraped": a["last-scraped"],
                "status": a["status"],
                "prerequisites": a["prerequisites"],
                "learning_objectives": a["learning-objectives"],
                "syllabus": a["syllabus"],
                "fields": a["fields"],
                "operations": a["operations"],
                "scientific_topics": a["scientific-topics"],
            }
        ),
    }
    if relations:
        obs["relations"] = relations
    if a["difficulty-level"] in {"beginner", "intermediate", "advanced"}:
        obs["level"] = a["difficulty-level"]
    if a["licence"] and a["licence"] != "notspecified":
        obs["license"] = a["licence"]
    if a["version"]:
        obs["version"] = a["version"]
    if a["date-published"]:
        obs["date_published"] = a["date-published"]
    if a["date-modified"]:
        obs["date_modified"] = a["date-modified"]
    return _clean(obs)


def _event(inst: str, e: dict, snap: str, providers: dict) -> dict:
    slug = e["slug"]
    base = INSTANCES[inst]["base"]
    courses = "workshops_and_courses" in e["event_types"]
    obs = {
        "id": f"{NAME}:{inst}/events/{slug}",
        "source": {"name": NAME, "native_id": f"{inst}/events/{slug}", "snapshot": snap},
        "kind": "course-run" if courses else "event",
        "title": e["title"].strip(),
        "description": (e["description"] or "").strip(),
        "keywords": list(dict.fromkeys(k.strip() for k in e["keywords"] if k.strip())),
        "url": e["url"],
        "ids": {"tess": slug},
        "event": e["title"].strip(),
        "people": _people([e["organizer"] or ""], "organizer"),
        "audience": e["target_audience"],
        "topics": _topics(e["scientific_topics"]),
        "extra": _clean(
            {
                "tess_url": f"{base}/events/{slug}",
                "instance": inst,
                "tess_id": e["id"],
                "subtitle": e["subtitle"],
                "event_types": e["event_types"],
                "content_provider": providers.get(str(e["content_provider_id"])),
                "host_institutions": e["host_institutions"],
                "sponsors": e["sponsors"],
                "venue": e["venue"],
                "city": e["city"],
                "country": e["country"],
                "cost_basis": e["cost_basis"],
                "cost_value": e["cost_value"],
                "capacity": e["capacity"],
                "eligibility": e["eligibility"],
                "prerequisites": e["prerequisites"],
                "scraper_record": e["scraper_record"],
                "last_scraped": e["last_scraped"],
                "scientific_topics": e["scientific_topics"],
                "operations": e["operations"],
            }
        ),
    }
    if e["start"]:
        obs["start_date"] = e["start"]
    if e["end"]:
        obs["end_date"] = e["end"]
    if e["online"]:
        obs["course_mode"] = "online"
    elif e["venue"] or e["city"]:
        obs["course_mode"] = "onsite"
    if place := ", ".join(p for p in (e["venue"], e["city"], e["country"]) if p):
        obs["location"] = place
    return _clean(obs)


def normalize():
    for inst in INSTANCES:
        providers = {
            str(p["id"]): p["title"] for p in read_snapshot(NAME, f"{inst}-content_providers.json")
        }
        collections = {
            str(c["id"]): c["title"] for c in read_snapshot(NAME, f"{inst}-collections.json")
        }
        events = read_snapshot(NAME, f"{inst}-events.json")
        materials = read_snapshot(NAME, f"{inst}-materials.json")["data"]
        titles = {str(e["id"]): e["title"] for e in events}
        for m in materials:
            yield _material(
                inst,
                m,
                rel(EXTRACT / NAME / f"{inst}-materials.json"),
                providers,
                collections,
                titles,
            )
        for e in events:
            yield _event(inst, e, rel(EXTRACT / NAME / f"{inst}-events.json"), providers)
