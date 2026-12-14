"""Glittr.org (#15): curated GitHub repositories for learning data science.

The whole catalog (~850 repositories) is snapshotted. Only the Bioconductor-related
ones are normalized: a repository matches when `bioc` (which also covers
`bioconductor`) appears, case-insensitively, in its name, description or any tag name.
The rule is a plain substring, so `biocorecrg/...` (CRG's core facility) and
`biocommons-r-intro` match too; they are kept (recall over precision).
"""

import re

from bits.http import get
from bits.io import read_snapshot, rel, snapshot_path, write_snapshot

NAME = "glittr"
API_URL = "https://glittr.org/api/repositories"
MATCH = re.compile(r"bioc", re.I)
_KINDS = [  # first match on the repository name, then on name + description
    (re.compile(r"docker", re.I), "software", "name"),
    (re.compile(r"/(OSCA|OSTA)$"), "book", "name"),
    (re.compile(r"^carpentries-incubator/", re.I), "lesson", "name"),
    (re.compile(r"course|training|summer school", re.I), "course", "text"),
]


def extract() -> None:
    write_snapshot(NAME, "repositories.json", get(API_URL).json())


def is_bioconductor_related(repo: dict) -> bool:
    fields = [repo["name"], repo.get("description") or "", *(t["name"] for t in repo["tags"])]
    return any(MATCH.search(f) for f in fields)


def _kind(repo: dict) -> str:
    text = f"{repo['name']} {repo.get('description') or ''}"
    for rx, kind, field in _KINDS:
        if rx.search(repo["name"] if field == "name" else text):
            return kind
    return "workshop"


def normalize():
    snap = rel(snapshot_path(NAME, "repositories.json"))
    for repo in read_snapshot(NAME, "repositories.json")["data"]:
        if not is_bioconductor_related(repo):
            continue
        slug = repo["name"]
        website = (repo.get("website") or "").strip()
        github = f"https://github.com/{slug}"
        author = repo.get("author") or {}
        obs = {
            "id": f"{NAME}:{slug.lower()}",
            "source": {"name": NAME, "native_id": slug.lower(), "snapshot": snap},
            "kind": _kind(repo),
            "title": slug,
            "url": website if website.startswith("http") else github,
            "keywords": sorted({t["name"] for t in repo["tags"]}),
            "ids": {"github": slug.lower()},
            "metrics": {"stars": repo["stargazers"]},
            "extra": {
                "glittr_match_rule": "substring 'bioc' in name, description or tag names",
                "days_since_last_push": repo.get("days_since_last_push"),
                "author": author.get("name"),
                "tag_categories": sorted({t["category"] for t in repo["tags"]}),
            },
        }
        if repo.get("description"):
            obs["description"] = repo["description"].strip()
        if website.startswith("http"):
            obs["urls"] = [github]  # the repo is the same resource as its website
        if repo.get("license"):
            obs["license"] = repo["license"]
        yield obs
