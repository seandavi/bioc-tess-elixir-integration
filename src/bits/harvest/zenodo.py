"""Zenodo: the `bioconductor` community plus a keyword search outside it (#9).

Two raw views, both paged 25 per page (the unauthenticated maximum):
  community-NNN.json  /api/communities/bioconductor/records
  search-NNN.json     /api/records?q=bioconductor AND (workshop OR tutorial OR ...)

Records found by both are one observation; extra.found_via says which.
Each Zenodo version is its own record and DOI; the concept DOI goes in extra.
"""

import re
from html.parser import HTMLParser
from urllib.parse import quote

from bits import EXTRACT
from bits.http import get
from bits.ids import doi, event_key, github_repo, normalize_url
from bits.io import read_snapshot, rel, write_snapshot

NAME = "zenodo"
API = "https://zenodo.org/api"
COMMUNITY = "bioconductor"
QUERY = "bioconductor AND (workshop OR tutorial OR course OR training OR lecture OR slides)"
PAGE_SIZE = 25

# Zenodo resource_type.type -> observation kind (publication subtype 'book' is a book)
KINDS = {
    "poster": "poster",
    "presentation": "presentation",
    "dataset": "dataset",
    "software": "software",
    "lesson": "lesson",
    "video": "video",
    "publication": "document",
    "image": "other",
    "other": "other",
}
# Related-identifier relations that say "this record belongs with/supplements that one".
RELATION_TYPES = {"isSupplementTo": "part-of", "isPartOf": "part-of", "isIdenticalTo": "same-as"}
# Kinds whose GitHub 'isSupplementTo' repo is the thing itself (Zenodo GitHub-release snapshot).
SNAPSHOT_KINDS = {"software", "lesson", "book"}
MAX_FILE_URLS = 10


def _fetch_pages(prefix: str, url: str, params: dict) -> int:
    """Write every page as <prefix>-NNN.json; returns the hit total."""
    for stale in (EXTRACT / NAME).glob(f"{prefix}-*.json"):
        stale.unlink()
    page, total = 1, 0
    while True:
        data = get(url, params={**params, "size": PAGE_SIZE, "page": page, "sort": "newest"}).json()
        write_snapshot(NAME, f"{prefix}-{page:03d}.json", data)
        total = data["hits"]["total"]
        if page * PAGE_SIZE >= total or not data["hits"]["hits"]:
            return total
        page += 1


def extract() -> None:
    _fetch_pages("community", f"{API}/communities/{COMMUNITY}/records", {})
    _fetch_pages("search", f"{API}/records", {"q": QUERY})


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in {"br", "p", "li", "div", "h1", "h2", "h3", "h4"}:
            self.out.append("\n")

    def handle_data(self, data):
        self.out.append(data)


def _plain(html: str) -> str:
    p = _Text()
    p.feed(html)
    return re.sub(r"\n{3,}", "\n\n", "".join(p.out)).strip()


def _kind(meta: dict) -> str:
    rt = meta["resource_type"]
    if rt.get("type") == "publication" and rt.get("subtype") == "book":
        return "book"
    if rt.get("type") == "other" and meta["title"].upper().startswith("WORKSHOP:"):
        return "workshop"
    return KINDS.get(rt.get("type"), "other")


def _target(identifier: str) -> str:
    if d := doi(identifier):
        return f"doi:{d}"
    if r := github_repo(identifier, root_only=False):
        return f"github:{r}"
    return f"url:{normalize_url(identifier)}"


def _people(meta: dict) -> list[dict]:
    people = []
    for key, role in (("creators", "author"), ("contributors", "contributor")):
        for p in meta.get(key, []):
            person = {"name": p["name"], "role": role}
            if p.get("orcid"):
                person["orcid"] = p["orcid"]
            people.append(person)
    return people


def _observation(rec: dict, found_via: list[str], snapshot: str) -> dict:
    meta = rec["metadata"]
    kind = _kind(meta)
    rid = str(rec["id"])
    own_doi = doi(rec.get("doi") or meta.get("doi") or "")
    ids = {"zenodo": rid}
    if own_doi:
        ids["doi"] = own_doi

    urls = []
    relations = []
    for r in meta.get("related_identifiers", []):
        rtype = RELATION_TYPES.get(r["relation"])
        if r["scheme"] not in {"doi", "url"}:  # handle, isbn, arxiv ...: kept in extra only
            continue
        target = _target(r["identifier"])
        repo = github_repo(r["identifier"], root_only=False)
        if rtype == "part-of" and repo and kind in SNAPSHOT_KINDS and "github" not in ids:
            ids["github"] = repo
            urls.append(f"https://github.com/{repo}")
        elif rtype and target != f"doi:{own_doi}":
            relations.append({"type": rtype, "target": target})

    files = [{"key": f["key"], "size": f["size"]} for f in rec.get("files", [])]
    if kind not in {"dataset", "software"} and 0 < len(files) <= MAX_FILE_URLS:
        urls += [f"https://zenodo.org/records/{rid}/files/{quote(f['key'])}" for f in files]

    keywords = list(
        dict.fromkeys([*meta.get("keywords", []), *(s["term"] for s in meta.get("subjects", []))])
    )
    topics = sorted(
        {
            s["identifier"]
            for s in meta.get("subjects", [])
            if re.fullmatch(r"http://edamontology\.org/topic_\d+", s.get("identifier", ""))
        }
    )

    obs = {
        "id": f"{NAME}:{rid}",
        "source": {"name": NAME, "native_id": rid, "snapshot": snapshot},
        "kind": kind,
        "title": meta["title"].strip(),
        "description": _plain(meta.get("description", "")),
        "keywords": keywords,
        "url": rec["links"]["self_html"],
        "urls": urls,
        "ids": ids,
        "date_published": meta["publication_date"],
        "people": _people(meta),
        "extra": {
            "found_via": found_via,
            "resource_type": meta["resource_type"],
            "access_right": meta.get("access_right"),
            "communities": [c["id"] for c in meta.get("communities", [])],
            "concept_doi": rec.get("conceptdoi"),
            "files": files,
            "related_identifiers": meta.get("related_identifiers", []),
            "grants": meta.get("grants", []),
        },
    }
    if rec.get("modified"):
        obs["date_modified"] = rec["modified"]
    if topics:
        obs["topics"] = topics
    if lic := meta.get("license", {}).get("id"):
        obs["license"] = lic
    if meta.get("language"):
        obs["language"] = meta["language"]
    if meta.get("version"):
        obs["version"] = meta["version"]
    if meeting := meta.get("meeting"):
        name = meeting.get("acronym") or meeting.get("title")
        if name:
            obs["event"] = name
            relations.append({"type": "part-of", "target": event_key(name)})
        obs["extra"]["meeting"] = meeting
    if relations:
        obs["relations"] = relations
    obs["extra"] = {k: v for k, v in obs["extra"].items() if v not in (None, [], {})}
    return obs


def normalize():
    seen: dict[str, tuple[dict, list[str], str]] = {}
    for via in ("community", "search"):
        for path in sorted((EXTRACT / NAME).glob(f"{via}-*.json")):
            snap = rel(path)
            for rec in read_snapshot(NAME, path.name)["hits"]["hits"]:
                rid = str(rec["id"])
                if rid in seen:
                    seen[rid][1].append(via)
                else:
                    seen[rid] = (rec, [via], snap)
    for rec, found_via, snap in seen.values():
        yield _observation(rec, found_via, snap)
