"""bioconductor.org course-materials table: etc/course_descriptions.tsv (#6).

Columns: Date, Course, Keyword, Title, Instructor, Material, Bioc version, R version;
Course and Material hold markdown links. One observation per row. Rows sharing a Course name
are grouped under an extra observation (kind event for names with a year, so it is keyed
event:<slug> and joins the events source; course-run if the rows span a year or less; else
collection). Single-row groups get no group observation.

Material links are relative to https://bioconductor.org/help/course-materials/. The hosted
files themselves are only listed (course-materials-files.json), never downloaded.
"""

import csv
import html
import io
import re
from collections import Counter, defaultdict
from datetime import date
from urllib.parse import urljoin

from bits.http import get, github_headers
from bits.ids import event_key, github_repo, normalize_url, youtube_id
from bits.io import read_snapshot, rel, snapshot_path, write_snapshot

NAME = "coursetsv"
REPO = "Bioconductor/bioconductor.org"
BRANCH = "devel"
TSV = "etc/course_descriptions.tsv"
BASE = "https://bioconductor.org/help/course-materials/"
MAX_RUN_DAYS = 370
LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
CODE_LABELS = {"r", "rmd", "rnw", "html", "github", "ami", "package", "pkg", "lab", "workflow"}
FILE_URL = re.compile(r"\.(pdf|pptx?|mp4|zip|gz)$", re.I)
SLIDE_LABELS = {"pdf", "slides", "pptx", "pdf slides", "zip"}


def extract() -> None:
    h = github_headers()
    api = f"https://api.github.com/repos/{REPO}"
    tsv = get(f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{TSV}").text
    write_snapshot(NAME, "course_descriptions.tsv", tsv)
    sha = get(f"{api}/commits/{BRANCH}", headers=h).json()["sha"]
    write_snapshot(
        NAME, "source.json", {"repo": REPO, "branch": BRANCH, "commit": sha, "path": TSV}
    )
    listing = {}
    for key, path in {
        "assets": "assets/help/course-materials",
        "pages": "content/help/course-materials",
    }.items():
        t = get(f"{api}/git/trees/{BRANCH}:{path}", params={"recursive": 1}, headers=h).json()
        listing[key] = {
            "path": path,
            "truncated": t["truncated"],
            "files": sorted(
                ({"path": e["path"], "size": e["size"]} for e in t["tree"] if e["type"] == "blob"),
                key=lambda e: e["path"],
            ),
        }
    write_snapshot(NAME, "course-materials-files.json", listing)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def text(s: str) -> str:
    """Cell text without HTML entities and markdown emphasis underscores."""
    s = html.unescape(s)
    return " ".join(re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", s).split())


def iso(d: str) -> str:
    y, m, day = d.split("-")
    return f"{y}-{int(m):02d}-{int(day):02d}"


def link_cell(cell: str) -> tuple[str, str | None]:
    """(text, absolute url) of a Course cell, which is '[name](url)' or plain text."""
    m = LINK.fullmatch(cell.strip())
    if not m:
        return text(cell), None
    return text(m[1]), urljoin(BASE, m[2].strip())


def material_links(cell: str) -> list[dict]:
    seen, out = set(), []
    for label, u in LINK.findall(cell):
        url = urljoin(BASE, u.strip())
        if url.startswith(("http://", "https://")) and url not in seen:
            seen.add(url)
            out.append({"label": text(label), "url": url})
    return out


def dated_name(name: str, year: str) -> tuple[bool, str]:
    """(is a dated occurrence, name). A name with a year (BioC2015, CSAMA 2016) is one;
    BiocAsia/BiocEurope get the row's year so they key like the events source's BioCAsia2019."""
    k = re.sub(r"\s", "", name.lower())
    if k in {"biocasia", "bioceurope"}:
        return True, f"{name}{year}"
    return bool(re.search(r"(19|20)\d{2}", k)), name


def is_video(link: dict) -> bool:
    return link["label"].lower().startswith("video") or bool(youtube_id(link["url"]))


def row_kind(links: list[dict]) -> str:
    labels = {link["label"].lower() for link in links}
    if any(is_video(link) for link in links):
        return "video"
    if labels & CODE_LABELS:
        return "lesson"
    if labels & SLIDE_LABELS:
        return "slides"
    return "webpage"


def people(cell: str) -> list[dict]:
    names = re.split(r"\s*(?:,|;|&|\band\b)\s*", text(cell))
    return [
        {"name": n, "role": "instructor"}
        for n in names
        if n and not n.lower().startswith("various")
    ]


def parse_rows(tsv: str) -> list[dict]:
    rows = []
    for r in csv.DictReader(io.StringIO(tsv), delimiter="\t"):
        start, _, end = r["Date"].partition(" - ")
        course, course_url = link_cell(r["Course"])
        dated, name = dated_name(course, iso(start)[:4]) if course else (False, "")
        rows.append(
            {
                "raw": r,
                "start": iso(start),
                "end": iso(end or start),
                "course": name,
                "key": event_key(name).removeprefix("event:") if name else "",
                "course_url": course_url,
                "dated": dated,
                "links": material_links(r["Material"]),
            }
        )
    return rows


def landing_pages(listing: dict) -> dict[str, str]:
    """group key -> bioconductor.org page, from content/help/course-materials/<year>/<name>.md."""
    out = {}
    for f in listing["pages"]["files"]:
        m = re.fullmatch(r"(\d{4}/[^/]+)\.(?:md|html)", f["path"])
        if m:
            out.setdefault(event_key(m[1].split("/")[1]).removeprefix("event:"), f"{BASE}{m[1]}/")
    return out


def normalize():
    p = snapshot_path(NAME, "course_descriptions.tsv")
    snap = rel(p)
    rows = parse_rows(p.read_text())
    pages = landing_pages(read_snapshot(NAME, "course-materials-files.json"))
    members = defaultdict(list)
    for row in rows:
        if row["key"]:
            members[row["key"]].append(row)

    shared = {
        u
        for u, n in Counter(
            normalize_url(u) for row in rows for u in {x["url"] for x in row["links"]}
        ).items()
        if n > 1
    }
    used, out = Counter(), []
    for row in rows:
        r = row["raw"]
        title = text(r["Title"])
        native = f"{row['start']}-{row['key'] or 'none'}-{slug(title)[:50]}"
        used[native] += 1
        if used[native] > 1:
            native += f"-{used[native]}"
        links = row["links"]
        if links:
            kind = row_kind(links)
            # Links shared by several rows (course page, AMI anchor, a common PDF) are kept in
            # extra.materials only: as url/urls they would merge the rows into one entity.
            own = [x for x in links if normalize_url(x["url"]) not in shared] or links
            first = next((x for x in own if kind == "video" and is_video(x)), own[0])
            url, urls = first["url"], [x["url"] for x in own if x is not first]
        else:
            # no materials: the row is the course/conference entry itself
            kind = "event" if row["dated"] else "webpage"
            url, urls = row["course_url"] or BASE, []
        rec = {
            "id": f"{NAME}:{native}",
            "source": {"name": NAME, "native_id": native, "snapshot": snap},
            "kind": kind,
            "title": title,
            "url": url,
            "keywords": [k for k in [text(r["Keyword"])] if k],
            "start_date": row["start"],
        }
        if urls:
            rec["urls"] = urls
        ids = {}
        if yt := youtube_id(url):
            ids["youtube"] = yt
        if gh := github_repo(url):
            ids["github"] = gh
        if ids:
            rec["ids"] = ids
        extra = {"bioc_version": r["Bioc version"], "r_version": r["R version"]}
        if row["end"] >= row["start"]:
            rec["end_date"] = row["end"]
        else:
            extra["date_raw"] = r["Date"]  # ends before it starts; not guessing which is the typo
        if ppl := people(r["Instructor"]):
            rec["people"] = ppl
        if row["dated"]:
            rec["event"] = row["course"]
        if len(members.get(row["key"], [])) > 1:
            rec["relations"] = [{"type": "part-of", "target": f"{NAME}:course-{row['key']}"}]
        elif row["dated"] and kind != "event":
            rec["relations"] = [{"type": "part-of", "target": event_key(row["course"])}]
        if row["course"]:
            extra["course"] = {
                k: v for k, v in [("name", row["course"]), ("url", row["course_url"])] if v
            }
        extra["materials"] = links
        rec["extra"] = {k: v for k, v in extra.items() if v}
        out.append(rec)

    for key, group in sorted(members.items()):
        if len(group) < 2:
            continue
        name = Counter(r["course"] for r in group).most_common(1)[0][0]
        starts = [r["start"] for r in group]
        ends = [r["end"] for r in group if r["end"] >= r["start"]] or starts
        start, end = min(starts), max(ends)
        span = (date.fromisoformat(end) - date.fromisoformat(start)).days
        dated = group[0]["dated"]
        # A Course link that is a talk video or also someone's material is not the group's page.
        materials = {normalize_url(x["url"]) for r in group for x in r["links"]}
        pages_here = Counter(
            r["course_url"]
            for r in group
            if r["course_url"]
            and not youtube_id(r["course_url"])
            and not FILE_URL.search(r["course_url"])
            and normalize_url(r["course_url"]) not in materials
        )
        own = pages_here.most_common(1)[0][0] if pages_here else None
        url = own or pages.get(key)
        if not url:
            # no page of its own in the table or the site listing; a shared URL would merge groups
            url = f"{BASE}?course={key}"
        native = f"course-{key}"
        rec = {
            "id": f"{NAME}:{native}",
            "source": {"name": NAME, "native_id": native, "snapshot": snap},
            "kind": "event" if dated else ("course-run" if span <= MAX_RUN_DAYS else "collection"),
            "title": name,
            "url": url,
            "keywords": [],
            "start_date": start,
            "end_date": end,
            "extra": {"rows": len(group)},
        }
        if dated:
            rec["event"] = name
        out.append(rec)
    return out
