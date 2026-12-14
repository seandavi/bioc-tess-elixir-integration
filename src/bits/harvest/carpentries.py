"""Carpentries Incubator lessons for Bioconductor (#12).

Per lesson: the GitHub repo record, the workbench config.yaml, and the first
EPISODE_HEAD bytes of each episode (front matter + objectives) via an HTTP
Range request, so episodes become part-of observations without storing the
full lesson text.
"""

import re

import yaml

from bits.http import get, github_headers
from bits.io import read_snapshot, snapshot_path, write_snapshot

NAME = "carpentries"
OWNER = "carpentries-incubator"
LESSONS = ["bioc-intro", "bioc-project", "bioc-rnaseq", "bioc-scrnaseq"]
EPISODE_HEAD = 4096  # bytes; enough for front matter, objectives and questions
_NOISE_TOPICS = {"hacktoberfest"}


def _raw(lesson: str, branch: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{OWNER}/{lesson}/{branch}/{path}"


def extract() -> None:
    for lesson in LESSONS:
        repo = get(
            f"https://api.github.com/repos/{OWNER}/{lesson}", headers=github_headers()
        ).json()
        write_snapshot(NAME, f"{lesson}/repo.json", repo)
        branch = repo["default_branch"]
        config = get(_raw(lesson, branch, "config.yaml")).text
        write_snapshot(NAME, f"{lesson}/config.yaml", config)
        for ep in yaml.safe_load(config).get("episodes") or []:
            head = get(
                _raw(lesson, branch, f"episodes/{ep}"),
                headers={"Range": f"bytes=0-{EPISODE_HEAD - 1}"},
            )
            write_snapshot(NAME, f"{lesson}/episodes/{ep}", head.content.decode("utf-8", "ignore"))


def _front_matter(text: str) -> dict:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    return (yaml.safe_load(m.group(1)) or {}) if m else {}


def _fenced_list(text: str, name: str) -> list[str]:
    """Bullet items of a complete workbench ':::: name' block (absent if truncated)."""
    m = re.search(rf"^:{{3,}}\s*{name}\s*\n(.*?)\n:{{3,}}\s*$", text, re.M | re.S)
    if not m:
        return []
    return [ln[2:].strip() for ln in m.group(1).splitlines() if ln.startswith("- ")]


def _minutes(fm: dict) -> str | None:
    total = sum(v for k in ("teaching", "exercises") if isinstance(v := fm.get(k), int))
    return f"PT{total}M" if total else None


def normalize():
    for lesson in LESSONS:
        repo = read_snapshot(NAME, f"{lesson}/repo.json")
        config = yaml.safe_load(read_snapshot(NAME, f"{lesson}/config.yaml", as_json=False))
        site = (config.get("url") or repo.get("homepage") or repo["html_url"]).rstrip("/") + "/"
        keywords = [k.strip() for k in (config.get("keywords") or "").split(",") if k.strip()]
        keywords += [t for t in repo.get("topics", []) if t not in _NOISE_TOPICS]
        lesson_id = f"{NAME}:{lesson}"
        rec = {
            "id": lesson_id,
            "source": {
                "name": NAME,
                "native_id": lesson,
                "snapshot": f"extract/{NAME}/{lesson}/repo.json",
            },
            "kind": "lesson",
            "title": config.get("title") or repo["name"],
            "description": (repo.get("description") or "").strip(),
            "keywords": list(dict.fromkeys(keywords)),
            "url": site,
            "urls": [repo["html_url"]],
            "ids": {"github": repo["full_name"].lower()},
            "date_published": str(config.get("created") or repo["created_at"]),
            "date_modified": repo["pushed_at"],
            "metrics": {"stars": repo["stargazers_count"], "forks": repo["forks_count"]},
            "extra": {"life_cycle": config.get("life_cycle"), "carpentry": config.get("carpentry")},
        }
        if config.get("license"):
            rec["license"] = config["license"]
        yield {k: v for k, v in rec.items() if v not in (None, "")}

        for n, ep in enumerate(config.get("episodes") or [], 1):
            path = snapshot_path(NAME, f"{lesson}/episodes/{ep}")
            text = path.read_text()
            fm = _front_matter(text)
            slug = ep.rsplit(".", 1)[0]
            objectives = _fenced_list(text, "objectives")
            ep_rec = {
                "id": f"{lesson_id}/{slug}",
                "source": {
                    "name": NAME,
                    "native_id": f"{lesson}/{slug}",
                    "snapshot": f"extract/{NAME}/{lesson}/episodes/{ep}",
                },
                "kind": "lesson",
                "title": str(fm.get("title") or slug),
                "description": "\n".join(f"- {o}" for o in objectives),
                "keywords": [],
                "url": f"{site}{slug}.html",
                "duration": _minutes(fm),
                "relations": [{"type": "part-of", "target": lesson_id}],
                "extra": {"episode_number": n, "questions": _fenced_list(text, "questions")},
            }
            yield {k: v for k, v in ep_rec.items() if v not in (None, "")}
