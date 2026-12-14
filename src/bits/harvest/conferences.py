"""Conference website repos in the Bioconductor org (#11).

BioC20xx, EuroBioc/EuroBioC20xx, BiocAsia/BioCAsia20xx and gbcc20xx repos. One
`event` observation per conference, plus one observation per talk, workshop,
package demo, keynote or poster found in the site data:

- Hugo sites (2022+): data/abstracts/*.yaml, one file per schedule slot.
- Older Hugo sites (BioC2021, EuroBioC2022) and BiocAsia2025: content/<section>/*.md
  pages with the abstract written out.
- Quarto sites (EuroBioC2025+): data/sessions.csv (abstracts) and data/program.csv
  or data/schedule.csv (plenary schedule).
- Jekyll sites (2016-2020) and BiocAsia2021/2023: free-form markdown; event only.
"""

import csv
import io
import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from urllib.parse import quote

import httpx
import yaml

from bits.http import get, github_headers
from bits.ids import event_key, github_repo, normalize_url, youtube_id
from bits.io import read_snapshot, rel, snapshot_path, write_snapshot

NAME = "conferences"
ORG = "Bioconductor"
REPO_RE = re.compile(r"^(bioc|eurobioc|biocasia|gbcc)\d{4}$", re.I)
CONTENT_SKIP = {"jobs", "posts", "news", "about", "program", "general_information"}
CSV_FILES = {"sessions.csv", "program.csv", "schedule.csv"}


def _wanted(path: str) -> bool:
    p = PurePosixPath(path)
    if p.parts[:2] == ("data", "abstracts") and p.suffix == ".yaml":
        return True
    if len(p.parts) == 2 and p.parts[0] == "data" and p.name in CSV_FILES:
        return True
    if p.parts[:2] == ("data", "schedule") and p.suffix == ".yaml":  # gbcc2025
        return True
    return (
        len(p.parts) == 3
        and p.parts[0] == "content"
        and p.parts[1].strip() not in CONTENT_SKIP
        and p.suffix == ".md"
        and p.name not in {"_index.md", ".md"}
    )


def extract() -> None:
    repos, page = [], 1
    while True:
        batch = get(
            f"https://api.github.com/orgs/{ORG}/repos",
            params={"per_page": 100, "page": page},
            headers=github_headers(),
        ).json()
        repos += [r for r in batch if REPO_RE.match(r["name"])]
        if len(batch) < 100:
            break
        page += 1
    repos.sort(key=lambda r: r["name"].lower())
    write_snapshot(NAME, "repos.json", repos)

    sites = {}
    for r in repos:
        name, branch = r["name"], r["default_branch"]
        tree = get(
            f"https://api.github.com/repos/{ORG}/{name}/git/trees/{branch}",
            params={"recursive": 1},
            headers=github_headers(),
        ).json()
        write_snapshot(NAME, f"{name}/tree.json", tree)
        for t in tree["tree"]:
            if t["type"] == "blob" and _wanted(t["path"]):
                url = f"https://raw.githubusercontent.com/{ORG}/{name}/{branch}/{quote(t['path'])}"
                write_snapshot(NAME, f"{name}/files/{t['path']}", get(url).text)
        # Which site URL is live: <name>.bioconductor.org, else the repo homepage.
        site = f"https://{name.lower()}.bioconductor.org/"
        try:
            sites[name] = site if get(site, retries=1).status_code == 200 else None
        except httpx.HTTPError:
            sites[name] = None
    write_snapshot(NAME, "sites.json", sites)


# Session types worth an observation; the rest are logistics (breaks, opening,
# dinner) or containers (tracks, poster sessions) whose members have their own files.
KINDS = {
    "keynote": "presentation",
    "short talk": "presentation",
    "lightning talk": "presentation",
    "flash talk": "presentation",
    "workshop": "workshop",
    "long workshop": "workshop",
    "package demo": "workshop",
    "poster": "poster",
    "birds of a feather": "other",
}
# ponytail: placeholder people/abstracts left over from the Hugo site template.
PLACEHOLDER = re.compile(r"lorem ipsum|^(john smith|john citizen|abcd)$", re.I)


def _clean(s) -> str:
    s = re.sub(r"<style.*?</style>|<[^>]+>", " ", str(s or ""), flags=re.S)
    return " ".join(s.split())


def _title(s) -> str:
    return _clean(s).rstrip("*").strip()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:80]


def _names(s) -> list[str]:
    s = re.sub(r"[*_]|\(contact person\)", "", _clean(s))
    parts = [re.sub(r":.*$", "", p).strip() for p in re.split(r",|;|&|\band\b", s)]  # "Name: Room"
    return [p for p in parts if p and not PLACEHOLDER.search(p)]


def _people(authors, presenters=(), role="author") -> list[dict]:
    pres = [n for p in presenters for n in _names(p)]
    out, seen = [], set()
    for n in [*_names(authors), *pres]:
        if n.lower() not in seen:
            seen.add(n.lower())
            out.append({"name": n, "role": "speaker" if n in pres else role})
    return out


def _links(*vals) -> list[str]:
    return [v.strip() for v in vals if isinstance(v, str) and re.match(r"https?://", v.strip())]


def _frontmatter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    try:
        return yaml.safe_load(m.group(1)) or {}, m.group(2)
    except yaml.YAMLError:
        return {}, m.group(2)


def _repo_files(name: str, sub: str, pattern: str) -> list:
    d = snapshot_path(NAME, f"{name}/files/{sub}")
    return sorted(d.glob(pattern)) if d.exists() else []


def _hugo_yaml(name: str, site: str, pages: dict[str, str], skip: set) -> list[dict]:
    items = []
    for p in _repo_files(name, "data/abstracts", "*.yaml"):
        if (name, p.read_bytes()) in skip:
            continue
        d = yaml.safe_load(p.read_text()) or {}
        stype = _clean(d.get("session_type")).lower().rstrip("s")
        kind = KINDS.get(stype)
        title = _title(d.get("title"))
        abstract = _clean(d.get("abstract"))
        authors = [a.strip() for a in str(d.get("authors") or "").split(",")]
        placeholder = any(PLACEHOLDER.search(x) for x in [abstract, *authors])
        if not kind or not title or placeholder or d.get("talks"):
            continue
        if not abstract and not d.get("authors"):
            continue  # a session header such as "Lightning talks"
        presenters = [d.get(f"presenting_author{i}") for i in ["", 2, 3, 4, 5, 6]]
        page = pages.get(str(d.get("paper")))
        items.append(
            {
                "native": p.stem,
                "file": p,
                "kind": kind,
                "title": title,
                "description": abstract,
                "people": _people(d.get("authors"), [x for x in presenters if x]),
                "url": f"{site}abstracts/{page}/" if page else f"{site}schedule/?session={p.stem}",
                "links": _links(
                    d.get("github"),
                    d.get("details"),
                    d.get("title_link"),
                    *(d.get(f"youtube{i}") for i in ["", 2, 3, 4, 5, 6]),
                ),
                "level": _clean(d.get("level")).lower(),
                "extra": {
                    "session_type": _clean(d.get("session_type")),
                    "affiliation": _clean(d.get("affiliation")),
                    "day": _clean(d.get("day")),
                    "time": _clean(d.get("time")),
                    "orchestra": _clean(d.get("orchestra")),
                },
            }
        )
    return items


def _hugo_pages(name: str, site: str) -> tuple[dict[str, str], list[dict]]:
    """Content pages: paper id -> page slug for shortcode stubs, plus items for
    pages that carry the abstract themselves (BioC2021, EuroBioC2022, BiocAsia2025)."""
    pages, items = {}, []
    for p in _repo_files(name, "content", "*/*.md"):
        fm, body = _frontmatter(p.read_text())
        section = re.sub(r"\s", "-", p.parent.name.lower())
        slug = p.stem.lower()
        if m := re.search(r'{{<\s*abstracts\s+paper="([^"]+)"', body):
            if section == "abstracts":
                pages.setdefault(m.group(1), slug)
            continue
        head = re.search(r"^##[ \t]+(.+)$|<h1>([\s\S]*?)</h1>", body, re.M)
        abst = re.search(
            r"^#+\s*Abstract\s*$(.*?)(?=^#+ |^---\s*$|^\*\*Keywords|\Z)", body, re.M | re.S
        )
        if not head or not abst:
            continue
        ftitle = str(fm.get("title") or "")
        tags = fm.get("tags") or [ftitle.split(":")[0]]
        kind = KINDS.get(str(tags[0]).lower().rstrip("s").strip())
        if not kind:
            continue
        if org := re.search(r"^#+\s*Organi[sz]er.*?$(.*?)(?=^#+ |^---\s*$|\Z)", body, re.M | re.S):
            people = _people(
                ", ".join(re.findall(r"\*\*(.+?)\*\*", org.group(1))), role="instructor"
            )
        else:
            between = body[head.end() : abst.start()].strip().splitlines()
            people = _people(between[0]) if between else []
        kw = re.search(r"^\*\*Keywords:\*\*\s*(.+)$", body, re.M)
        keywords = [k.strip() for k in (kw.group(1) if kw else "").split(",")]
        repos = {
            m.group(0): None for m in re.finditer(r"https?://github\.com/[\w.-]+/[\w.-]+", body)
        }
        repos = {github_repo(u): u for u in repos if github_repo(u)}
        items.append(
            {
                "native": f"{section}/{slug}",
                "file": p,
                "kind": kind,
                "title": _title(head.group(1) or head.group(2)),
                "description": _clean(abst.group(1)),
                "people": people,
                "keywords": [k for k in keywords if k and k != "NA"],
                "url": f"{site}{section}/{slug}/",
                # A workshop page naming exactly one repo is taken to be about that repo.
                "links": list(repos.values()) if kind == "workshop" and len(repos) == 1 else [],
                "extra": {"session_type": str(tags[0]), "page_title": ftitle},
            }
        )
    return pages, items


def _quarto(name: str, site: str) -> list[dict]:
    items = []
    for fname, page in [
        ("sessions.csv", "sessions"),
        ("program.csv", "program"),
        ("schedule.csv", "program"),
    ]:
        p = snapshot_path(NAME, f"{name}/files/data/{fname}")
        if not p.exists():
            continue
        for row in csv.DictReader(io.StringIO(p.read_text())):
            stype = (row.get("type") or "").lower().rstrip("s")
            kind, title = KINDS.get(stype), _title(row.get("title"))
            if not kind or not title:
                continue
            authors = row.get("authors") or row.get("author")
            items.append(
                {
                    "native": f"{page}/{kind}/{_slug(title)}",
                    "file": p,
                    "kind": kind,
                    "title": title,
                    "description": _clean(row.get("abstract")),
                    "people": _people(authors, [row["presenter"]] if row.get("presenter") else []),
                    "url": f"{site}pages/schedule.html?session={kind}-{_slug(title)}",
                    "links": [],
                    "extra": {
                        "session_type": row.get("type"),
                        "day": row.get("day") or row.get("date") or "",
                        "time": row.get("time") or "",
                    },
                }
            )
    return items


def _gbcc_schedule(name: str, site: str) -> list[dict]:
    items = []
    for p in _repo_files(name, "data/schedule", "*.yaml"):
        d = yaml.safe_load(p.read_text()) or {}
        for slot in d.get("slots") or []:
            evs = list((slot.get("events") or {}).values()) + [slot.get("event") or {}]
            for ev in evs:
                stype = str(ev.get("type", "")).removeprefix("session-")
                kind = {"keynote": "presentation", "training": "workshop"}.get(stype)
                title = _title(ev.get("title"))
                if not kind or not title:
                    continue
                items.append(
                    {
                        "native": f"schedule/{_slug(title)}",
                        "file": p,
                        "kind": kind,
                        "title": title,
                        "description": _clean(ev.get("description")),
                        "people": _people(ev.get("speaker"), [ev.get("speaker") or ""]),
                        "url": f"{site}program/scientific_program/?session={_slug(title)}",
                        "links": [],
                        "date": str(d.get("date") or ""),
                        "extra": {"session_type": ev.get("type"), "time": slot.get("time", "")},
                    }
                )
    return items


def _template_skips() -> set[tuple[str, bytes]]:
    """(repo, file bytes) of data/abstracts files copied verbatim from the site template.

    A file found in several repos is kept only in the oldest one, and only if that
    repo also has files of its own (else it is a template leftover everywhere)."""
    holders: dict[bytes, set[str]] = defaultdict(set)
    for p in snapshot_path(NAME, ".").glob("*/files/data/abstracts/*.yaml"):
        holders[p.read_bytes()].add(p.parts[-5])
    own = Counter(next(iter(hs)) for hs in holders.values() if len(hs) == 1)
    skip = set()
    for b, hs in holders.items():
        if len(hs) > 1:
            first = min(hs, key=lambda n: (n[-4:], n.lower()))
            skip |= {(h, b) for h in hs if h != first or not own[first]}
    return skip


def normalize():
    repos = read_snapshot(NAME, "repos.json")
    sites = read_snapshot(NAME, "sites.json")
    skip = _template_skips()
    per_repo = []
    for r in repos:
        name = r["name"]
        site = sites.get(name) or r.get("homepage") or r["html_url"]
        site = site.rstrip("/") + "/"
        pages, items = _hugo_pages(name, site)
        items += (
            _hugo_yaml(name, site, pages, skip) + _quarto(name, site) + _gbcc_schedule(name, site)
        )
        # The same session listed twice (e.g. Quarto rows with and without the room):
        # keep the first, adding any people only the later rows name.
        merged: dict[tuple, dict] = {}
        for it in items:
            if first := merged.get((it["kind"], it["title"].lower())):
                known = {p["name"].lower() for p in first["people"]}
                first["people"] += [p for p in it["people"] if p["name"].lower() not in known]
                if it["url"] != first["url"]:
                    first["links"].append(it["url"])  # same abstract under another section
            else:
                merged[(it["kind"], it["title"].lower())] = it
        per_repo.append((r, site, list(merged.values())))

    # A link on several items (a session recording, a shared demo repo) is not the
    # identity of any one of them: keep it in extra so dedup does not merge them.
    uses = Counter(
        k
        for _, _, items in per_repo
        for it in items
        for k in {normalize_url(u) for u in it["links"]}
    )

    for r, site, items in per_repo:
        name = r["name"]
        ev = {
            "id": f"{NAME}:{name}",
            "source": {
                "name": NAME,
                "native_id": name,
                "snapshot": rel(snapshot_path(NAME, "repos.json")),
            },
            "kind": "event",
            "title": _clean(r.get("description")) or name,
            "url": site,
            "keywords": [],
            "event": name,
            "ids": {"github": r["full_name"].lower()},
        }
        if site.rstrip("/") != r["html_url"]:
            ev["urls"] = [r["html_url"]]
        yield ev
        seen = Counter()
        for it in items:
            native = f"{name}/{it['native']}"
            seen[native] += 1
            if seen[native] > 1:
                native += f"-{seen[native]}"
            own = [u for u in it["links"] if uses[normalize_url(u)] == 1]
            shared = [u for u in it["links"] if uses[normalize_url(u)] > 1]
            extra = {k: v for k, v in it["extra"].items() if v}
            if shared:
                extra["shared_links"] = shared
            rec = {
                "id": f"{NAME}:{native}",
                "source": {"name": NAME, "native_id": native, "snapshot": rel(it["file"])},
                "kind": it["kind"],
                "title": it["title"],
                "url": it["url"],
                "keywords": list(dict.fromkeys(it.get("keywords", []))),
                "event": name,
                "relations": [{"type": "part-of", "target": event_key(name)}],
            }
            if it["description"]:
                rec["description"] = it["description"]
            if urls := list(dict.fromkeys(own)):
                rec["urls"] = urls
            ids = {}
            for u in urls:
                if (g := github_repo(u)) and "github" not in ids:
                    ids["github"] = g
                if (y := youtube_id(u)) and "youtube" not in ids:
                    ids["youtube"] = y
            if ids:
                rec["ids"] = ids
            if it["people"]:
                rec["people"] = it["people"]
            if it.get("level") in {"beginner", "intermediate", "advanced"}:
                rec["level"] = it["level"]
            if it.get("date"):
                rec["start_date"] = it["date"]
            if extra:
                rec["extra"] = extra
            yield rec
