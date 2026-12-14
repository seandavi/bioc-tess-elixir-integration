"""training.bioconductor.org (#14): the Training Committee's Quarto site.

Reads the site's source (Bioconductor/bioconductor-training, `devel`) rather than
the rendered HTML: the workshops table (Carpentries workshops, Physalia courses,
Bioconductor courses), the resources table, the Bioc Africa seminar series page,
the collaboration pages and the workshop pages hosted on the site.

One observation per workshop/course run, Physalia course page, linked resource,
seminar recording, and per site section (a `collection` that groups them).
"""

import csv
import io
import re

import yaml

from bits.http import get, github_headers
from bits.ids import event_key, normalize_url
from bits.io import read_snapshot, rel, snapshot_path, write_snapshot

NAME = "trainingsite"
REPO = "Bioconductor/bioconductor-training"
SITE = "https://training.bioconductor.org"
# Source files read as-is; workshops/**/index.qmd pages are found in the repo tree.
FILES = [
    "data/workshops.tsv",
    "resources/resources-table.tsv",
    "seminars/index.qmd",
    "seminars/bioc-africa/index.qmd",
    "workshops/index.qmd",
    "collaborations/index.qmd",
    "collaborations/carpentries/index.qmd",
    "collaborations/physalia/index.qmd",
]
# Site sections that group other observations: native id, source file, URL path, parent.
SECTIONS = [
    ("collaborations", "collaborations/index.qmd", "/collaborations/", None),
    (
        "carpentries",
        "collaborations/carpentries/index.qmd",
        "/collaborations/carpentries/",
        "collaborations",
    ),
    (
        "physalia",
        "collaborations/physalia/index.qmd",
        "/collaborations/physalia/",
        "collaborations",
    ),
    ("workshops", "workshops/index.qmd", "/workshops/", None),
    ("seminars", "seminars/index.qmd", "/seminars/", None),
    ("bioc-africa", "seminars/bioc-africa/index.qmd", "/seminars/bioc-africa/", "seminars"),
]
_MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_CONFERENCE = re.compile(r"^(Euro)?Bio[Cc](Asia)?\d{4}$")
# Linked resources that are not plain web pages.
_KIND_BY_URL = {
    "https://r4ds.hadley.nz": "book",
    "https://adv-r.hadley.nz": "book",
    "https://contributions.bioconductor.org": "book",
    "https://csama2024.bioconductor.eu": "event",
    "https://bioconductor.org/help/bioconductor-books": "collection",
    "https://bioconductor.org/packages/release/workflows": "collection",
    "https://youtube.com/user/bioconductor": "collection",
}


def extract() -> None:
    api = f"https://api.github.com/repos/{REPO}"
    sha = get(
        f"{api}/commits/devel", headers={**github_headers(), "Accept": "application/vnd.github.sha"}
    ).text.strip()
    tree = get(f"{api}/git/trees/{sha}", params={"recursive": 1}, headers=github_headers()).json()
    pages = sorted(
        t["path"]
        for t in tree["tree"]
        if re.fullmatch(r"workshops/.+/index\.qmd", t["path"]) and t["type"] == "blob"
    )
    write_snapshot(
        NAME, "source.json", {"repo": REPO, "ref": "devel", "commit": sha, "workshop_pages": pages}
    )
    for path in [*FILES, *pages]:
        raw = get(f"https://raw.githubusercontent.com/{REPO}/{sha}/{path}").text
        write_snapshot(NAME, _snapshot_name(path), raw)


def parse_dates(text: str) -> tuple[str | None, str | None]:
    """(start, end) ISO dates from the TSV's free-text dates; None where unparseable."""
    t = text.strip()

    def iso(y, m, d=None):
        return f"{int(y):04d}-{m:02d}" + (f"-{int(d):02d}" if d else "")

    def month(name):
        return _MONTHS.get(name[:3].lower())

    if m := re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})-(\d{2})", t):
        d = iso(2000 + int(m[3]), month(m[2]), m[1])
        return d, d
    if m := re.fullmatch(r"(\d{1,2}) ([A-Za-z]+)\s*-\s*(\d{1,2}) ([A-Za-z]+) (\d{4})", t):
        return iso(m[5], month(m[2]), m[1]), iso(m[5], month(m[4]), m[3])
    if m := re.fullmatch(r"([\d\s,&-]+?)\s+([A-Za-z]+) (\d{4})", t):
        days = re.findall(r"\d+", m[1])
        if mon := month(m[2]):
            return iso(m[3], mon, days[0]), iso(m[3], mon, days[-1])
    if m := re.fullmatch(r"([A-Za-z]+) (\d{4})", t):
        if mon := month(m[1]):
            return iso(m[2], mon), None
    if re.fullmatch(r"\d{4}", t):
        return t, None
    return None, None


def _md_text(s: str) -> str:
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s).strip()


def _body(qmd: str) -> str:
    """Markdown without front matter, style blocks and code chunks."""
    qmd = re.sub(r"\A---\n.*?\n---\n", "", qmd, flags=re.S)
    qmd = re.sub(r"<style>.*?</style>", "", qmd, flags=re.S)
    return re.sub(r"^```.*?^```", "", qmd, flags=re.S | re.M)


def _front_matter(qmd: str) -> dict:
    m = re.match(r"\A---\n(.*?)\n---\n", qmd, re.S)
    return (yaml.safe_load(m[1]) if m else None) or {}


def _paragraph(lines: list[str]) -> str:
    out = []
    for line in lines:
        s = line.strip()
        if not s and out:
            break
        if s and not out and (s[0] in "#!<:`{|-*[" or len(s) < 30):
            continue
        if s:
            out.append(s)
    return _md_text(" ".join(out))


def page_description(qmd: str) -> str:
    """Front-matter description, else the Description/Overview section, else the first paragraph."""
    if d := _front_matter(qmd).get("description"):
        return re.sub(r"\s+", " ", d).strip()
    body = _body(qmd)
    if m := re.search(r"^##\s+(?:Workshop )?(?:Description|Overview)\s*$\n", body, re.M):
        if para := _paragraph(body[m.end() :].splitlines()):
            return para
    return _paragraph(body.splitlines())


def page_title(qmd: str) -> str:
    if t := _front_matter(qmd).get("title"):
        return t
    m = re.search(r"^# (.+?)(?:\s*\{.*\})?$", _body(qmd), re.M)
    return m[1].strip() if m else ""


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _people(names: str, role: str) -> list[dict]:
    out = []
    for n in re.split(r",\s*|\s+and\s+", names):
        n = re.sub(r"^(?:and\s+)?(?:Dr|Prof)\.?\s+", "", n.strip())
        n = re.sub(r"\s*\(.*", "", n)
        if n:
            out.append({"name": n, "role": role})
    return out


def _base(native_id: str, kind: str, title: str, url: str, snapshot: str, **kw) -> dict:
    """An observation; optional fields that are empty are left out."""
    if "extra" in kw:
        kw["extra"] = {k: v for k, v in kw["extra"].items() if v not in ("", [], None)}
    return {
        "id": f"{NAME}:{native_id}",
        "source": {"name": NAME, "native_id": native_id, "snapshot": snapshot},
        "kind": kind,
        "title": title,
        "url": url,
        "keywords": [],
        **{k: v for k, v in kw.items() if v not in ("", [], {}, None)},
    }


def _snapshot_name(path: str) -> str:
    """Repo path -> flat snapshot file name (one _meta.json for the source)."""
    return path.replace("/", "__")


def _read(path: str) -> str:
    return read_snapshot(NAME, _snapshot_name(path), as_json=False)


def _snap(path: str) -> str:
    return rel(snapshot_path(NAME, _snapshot_name(path)))


def _sections():
    for native, path, url_path, parent in SECTIONS:
        qmd = _read(path)
        yield _base(
            native,
            "collection",
            page_title(qmd),
            SITE + url_path,
            _snap(path),
            description=page_description(qmd),
            relations=[{"type": "part-of", "target": f"{NAME}:{parent}"}] if parent else [],
        )


def _resources():
    path = "resources/resources-table.tsv"
    seen = set()  # the same URL can be listed in two rows (bioc-scrnaseq, "How-tos")
    for row in csv.DictReader(io.StringIO(_read(path)), delimiter="\t"):
        goals = [k for k, v in list(row.items())[2:] if v and v.strip() == "X"]
        for text, url in re.findall(r"\[([^\]]+)\]\((https?://[^)]+)\)", row["Resource"]):
            if normalize_url(url) in seen:
                continue
            seen.add(normalize_url(url))
            kind = _KIND_BY_URL.get(normalize_url(url))
            if kind is None:
                kind = "lesson" if "carpentries-incubator.github.io" in url else "webpage"
            yield _base(
                f"resource/{_slug(normalize_url(url))}",
                kind,
                text,
                url,
                _snap(path),
                extra={
                    "category": re.sub(r"\[([^\]]*)\].*", r"\1", row["Category"]),
                    "goals": goals,
                },
            )


def _workshops():
    path = "data/workshops.tsv"
    lessons = {  # lesson name -> its URL, from the resources table
        text: url
        for text, url in re.findall(
            r"\[(bioc-\w+)\]\((https?://carpentries-incubator[^)]+)\)",
            _read("resources/resources-table.tsv"),
        )
    }
    pages = {  # hosted workshop pages by normalized URL
        normalize_url(f"{SITE}/{p.removesuffix('index.qmd')}"): p for p in _hosted_pages()
    }
    seen, courses = set(), {}
    for row in csv.DictReader(io.StringIO(_read(path)), delimiter="\t"):
        physalia = row["initiative"] == "Physalia"
        start, end = parse_dates(row["date"])
        url = row["workshop_url"].strip()
        title = row["title"].strip()
        names = [t for t in title.split(",") if re.fullmatch(r"bioc-\w+", t)]
        online = physalia or row["city"] == "Online"
        place = "Online" if online else ", ".join(x for x in (row["city"], row["country"]) if x)
        label = f"{', '.join(names)} workshop" if names else title
        key = _slug(f"{row['initiative']} {title} {start or row['date']} {row['city']}")
        native = f"run/{key}"
        seen.add(native)
        page = pages.get(normalize_url(url)) if url else None
        run_snapshot = _snap(page) if page else _snap(path)
        group = row["initiative"].lower()
        parent = group if group in ("carpentries", "physalia") else "workshops"
        relations = [
            {
                "type": "part-of",
                "target": f"{NAME}:{parent}",
            }
        ]
        relations += [
            {"type": "run-of", "target": f"url:{normalize_url(lessons[n])}"}
            for n in names
            if n in lessons
        ]
        if _CONFERENCE.match(row["location_name"]):
            relations.append({"type": "part-of", "target": event_key(row["location_name"])})
        if physalia and url:  # one `course` per Physalia course page, runs point at it
            course_native = f"physalia/{url.rstrip('/').rsplit('/', 1)[-1]}"
            if course_native not in courses:
                courses[course_native] = _base(
                    course_native,
                    "course",
                    title,
                    url,
                    _snap(path),
                    relations=[{"type": "part-of", "target": f"{NAME}:physalia"}],
                    extra={
                        "collaboration_type": row["collaboration_type"],
                        "provider": "Physalia Courses",
                    },
                )
            relations.append({"type": "run-of", "target": f"{NAME}:{course_native}"})
        # A run has no page of its own when the row has no URL or points at the shared course
        # page; use the listing instead so runs do not merge with their course in dedup.
        run_url = f"{SITE}/workshops/index.html?run={key}" if not url or physalia else url
        yield _base(
            native,
            "course-run",
            f"{label}, {place}" if place and not physalia else f"{title} ({row['date']})",
            run_url,
            run_snapshot,
            description=page_description(_read(page)) if page else "",
            start_date=start,
            end_date=end,
            people=_people(row["instructors"], "instructor"),
            location=place
            if online
            else ", ".join(x for x in (row["location_name"], row["city"], row["country"]) if x),
            course_mode="online" if online else "onsite",
            event=row["location_name"] if _CONFERENCE.match(row["location_name"]) else "",
            relations=relations,
            extra={
                "date_text": row["date"],
                "initiative": row["initiative"],
                "category": row["category"],
                "lessons": names,
                "collaboration_type": row["collaboration_type"],
                "location_url": row["location_url"],
                "previous_edition_url": row["previous_edition_url"],
                "course_url": url if physalia else "",
            },
        )
    yield from courses.values()


def _hosted_pages() -> list[str]:
    return read_snapshot(NAME, "source.json")["workshop_pages"]


def _seminars():
    path = "seminars/bioc-africa/index.qmd"
    text = _read(path)
    past = text[text.index("## Past seminars") :]
    past = past[: re.search(r"^## (?!Past)", past, re.M).start()]
    series = ""
    for block in re.split(r"^(?=#{3,4} )", past, flags=re.M)[1:]:
        title = block.splitlines()[0].lstrip("# ").strip()
        date = re.search(r"- Date:\s*(.+?)\s*$", block, re.M)
        if not date:  # a series heading; its sessions follow
            series = title
            continue
        if block.startswith("###"):
            series = ""
        video = re.search(r"youtube\.com/embed/([A-Za-z0-9_-]{11})", block)
        if not video:
            continue
        notes = re.search(r"Session notes:\s*\[[^\]]*\]\((https?://[^)]+)\)", block)
        who = re.search(r"- Presenters?:\s*(.+?)\s*$", block, re.M)
        lines = block.splitlines()
        start = next((i for i, ln in enumerate(lines) if ln.startswith("- Presenter")), 0)
        yt = video[1]
        start_date, _ = parse_dates(date[1])
        yield _base(
            f"bioc-africa/{yt}",
            "video",
            title,
            f"https://www.youtube.com/watch?v={yt}",
            _snap(path),
            description=_paragraph(lines[start + 1 :]),
            start_date=start_date,
            ids={"youtube": yt},
            people=_people(who[1], "speaker") if who else [],
            relations=[{"type": "part-of", "target": f"{NAME}:bioc-africa"}],
            extra={
                "series": series,
                "presenter_text": who[1] if who else "",
                "date_text": date[1],
                # extra, not urls: several sessions share one notes pad and would merge
                "session_notes_url": notes[1] if notes else "",
                "youtube_embed_url": f"https://www.youtube.com/embed/{yt}",
            },
        )


def normalize():
    yield from _sections()
    yield from _resources()
    yield from _workshops()
    yield from _seminars()
