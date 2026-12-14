"""bioconductor.org events: content/help/events/*.yaml in Bioconductor/bioconductor.org (#7).

One observation per YAML file, kind 'event', keyed event:<file stem> (e.g. BioC2015
-> event:bioc2015) so other sources can point at it with event_key().
"""

from urllib.parse import urljoin

import yaml

from bits.http import get, github_headers
from bits.ids import event_key, normalize_url
from bits.io import rel, snapshot_path, write_snapshot

NAME = "events"
REPO = "Bioconductor/bioconductor.org"
BRANCH = "devel"
DIR = "content/help/events"
SITE = "https://bioconductor.org/"
EVENTS_PAGE = "https://bioconductor.org/help/events/"
MIN_DESCRIPTION = 50  # link.text this long is prose, not a label like "details and registration"


def extract() -> None:
    listing = get(
        f"https://api.github.com/repos/{REPO}/contents/{DIR}",
        params={"ref": BRANCH},
        headers=github_headers(),
    ).json()
    files = sorted(
        ({"name": f["name"], "sha": f["sha"], "size": f["size"]} for f in listing),
        key=lambda f: f["name"],
    )
    write_snapshot(NAME, "listing.json", files)
    for f in files:
        url = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{DIR}/{f['name']}"
        write_snapshot(NAME, f"yaml/{f['name']}", get(url).text)


def _iso(d) -> str:
    return d.isoformat() if hasattr(d, "isoformat") else str(d)


def normalize():
    docs = []
    for p in sorted(snapshot_path(NAME, "yaml").glob("*.yaml")):
        docs.append((p, yaml.safe_load(p.read_text())))
    link_urls = [normalize_url(urljoin(SITE, d["link"]["url"])) for _, d in docs if _link_url(d)]
    for p, d in docs:
        stem = p.stem
        link = d.get("link") or {}
        text = (link.get("text") or "").strip()
        description = (d.get("description") or "").strip()
        if not description and len(text) >= MIN_DESCRIPTION and not text.startswith("http"):
            description = text
        extra = {}
        if text and text != description:
            extra["link_text"] = text
        if d.get("event_host"):
            extra["event_host"] = d["event_host"]
        rec = {
            "id": f"{NAME}:{stem}",
            "source": {"name": NAME, "native_id": stem, "snapshot": rel(p)},
            "kind": "event",
            "event": stem,
            "title": " ".join(str(d["title"]).split()),
            "keywords": [],
        }
        if description:
            rec["description"] = " ".join(description.split())
        start, end = _iso(d["start"]), _iso(d["end"]) if d.get("end") else None
        rec["start_date"] = start
        if end and end >= start:
            rec["end_date"] = end
        elif end:
            extra["end_date_raw"] = end  # ends before it starts; not guessing which is the typo
        if d.get("location"):
            rec["location"] = str(d["location"]).strip()
            if rec["location"].lower() in {"online", "virtual"}:
                rec["course_mode"] = "online"
        rec["relations"] = []
        link_url = urljoin(SITE, link["url"]) if _link_url(d) else None
        if link_url and link_urls.count(normalize_url(link_url)) == 1:
            rec["url"] = link_url
        elif link_url:
            # Several events share one page (e.g. repeated Physalia course runs). Keeping that
            # URL as identity would merge the runs, so use a per-event URL on the events page
            # and point at the shared page as the thing this is a run of.
            rec["url"] = f"{EVENTS_PAGE}?event={stem}"
            rec["relations"].append({"type": "run-of", "target": f"url:{normalize_url(link_url)}"})
            extra["link_url"] = link_url
        else:
            rec["url"] = f"{EVENTS_PAGE}?event={stem}"
        if not rec["relations"]:
            del rec["relations"]
        if extra:
            rec["extra"] = extra
        assert event_key(stem) != "event:", stem
        yield rec


def _link_url(d: dict) -> str | None:
    u = (d.get("link") or {}).get("url")
    return u.strip() if isinstance(u, str) and u.strip() else None
