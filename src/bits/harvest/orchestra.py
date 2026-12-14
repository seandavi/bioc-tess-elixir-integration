"""Orchestra / workshop.bioconductor.org (#10).

Sources, all snapshotted under extract/orchestra/:
- Bioconductor/workshop-contributions generated/*.yaml: one Galaxy interactive-tool
  XML per workshop (id, name, description, container, source repo in <help>) and
  workshop-toolconf-values.yaml (tool panel: event sections and labels).
- The same repo's issues and comments: `/request` and `/test` bot commands carry the
  source repo and section; issue bodies carry workshop dates; `/stats` replies carry
  launch and user counts.
- The live tool panel (workshop.bioconductor.org/api/tools?in_panel=true): which
  tools are deployed, their launch links, and tools missing from generated/.
- orchestraplatform/workshop-templates: the new platform's catalog. It holds only
  generic environment templates (rstudio, jupyter), not workshops; snapshotted, not
  emitted.

One observation per workshop tool (kind workshop; the per-release "Bioconductor
RStudio" tools are kind software). Event sections become `event` + part-of event:<key>.
"""

import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime

import yaml

from bits.http import get, github_headers
from bits.ids import event_key, github_repo
from bits.io import read_snapshot, rel, snapshot_path, write_snapshot

NAME = "orchestra"
REPO = "Bioconductor/workshop-contributions"
TEMPLATES = "orchestraplatform/workshop-templates"
SITE = "https://workshop.bioconductor.org"
PREFIX = "interactivetool_biocworkshop_"
API = "https://api.github.com"


def _pages(url: str) -> list:
    out, page = [], 1
    while True:
        batch = get(
            url, params={"per_page": 100, "page": page, "state": "all"}, headers=github_headers()
        ).json()
        out += batch
        if len(batch) < 100:
            return out
        page += 1


def extract() -> None:
    listing = get(f"{API}/repos/{REPO}/contents/generated", headers=github_headers()).json()
    listing = [{k: f[k] for k in ("name", "path", "sha", "size")} for f in listing]
    write_snapshot(NAME, "generated/listing.json", listing)
    for f in listing:
        if f["name"].endswith(".yaml"):
            url = f"https://raw.githubusercontent.com/{REPO}/main/{f['path']}"
            write_snapshot(NAME, f"generated/{f['name']}", get(url).text)
    write_snapshot(NAME, "issues.json", _pages(f"{API}/repos/{REPO}/issues"))
    write_snapshot(NAME, "comments.json", _pages(f"{API}/repos/{REPO}/issues/comments"))
    write_snapshot(NAME, "panel.json", get(f"{SITE}/api/tools", params={"in_panel": "true"}).json())

    tree = get(
        f"{API}/repos/{TEMPLATES}/git/trees/HEAD", params={"recursive": 1}, headers=github_headers()
    ).json()
    write_snapshot(NAME, "workshop-templates/tree.json", tree)
    for t in tree["tree"]:
        if t["type"] == "blob" and t["path"].endswith((".yaml", ".md")) and "/" not in t["path"]:
            url = f"https://raw.githubusercontent.com/{TEMPLATES}/HEAD/{t['path']}"
            write_snapshot(NAME, f"workshop-templates/{t['path']}", get(url).text)


# --- parsing ---------------------------------------------------------------

_KV = re.compile(r"""(\w+)=(?:"([^"]*)"|'([^']*)')""")
_CMD = re.compile(r"(?:^|\s)/(request|test)\b(.*?)(?=\s/(?:request|test)\b|\Z)", re.S)


def _tools() -> dict[str, dict]:
    """Tool XMLs from every generated/*.yaml (Helm values: path -> {content: xml})."""
    tools = {}
    for p in sorted(snapshot_path(NAME, "generated").glob("*.yaml")):
        doc = yaml.safe_load(p.read_text()) or {}
        maps = doc.get("extraFileMappings", doc)
        for v in maps.values():
            content = v.get("content", "") if isinstance(v, dict) else ""
            if "<tool " not in content:
                continue
            x = ET.fromstring(content)
            help_text = x.findtext("help") or ""
            m = re.search(r"issues at (\S+?)\.?$", help_text.strip())
            tools.setdefault(
                x.get("id"),
                {
                    "name": x.get("name"),
                    "description": (x.findtext("description") or "").strip(),
                    "container": (x.findtext("requirements/container") or "").strip(),
                    "help_url": m.group(1) if m else None,
                    "file": p,
                },
            )
    return tools


def _panel_config() -> dict[str, dict]:
    """tool id -> {section_id, section} from tool_conf_bioc.xml (sections and labels)."""
    doc = yaml.safe_load(snapshot_path(NAME, "generated/workshop-toolconf-values.yaml").read_text())
    root = ET.fromstring(doc["configs"]["tool_conf_bioc.xml"].strip())
    out, label = {}, None
    for el in root:
        if el.tag == "label":
            label = el.get("text")
        elif el.tag == "tool":
            out[_tool_id(el.get("file"))] = {"label": label}
        elif el.tag == "section":
            for t in el.iter("tool"):
                out[_tool_id(t.get("file"))] = {
                    "section_id": el.get("id"),
                    "section": el.get("name"),
                }
    return out


def _tool_id(file: str) -> str:
    return "interactivetool_" + file.removeprefix("interactive/").removesuffix(".xml")


def _live_panel() -> dict[str, dict]:
    out = {}
    for el in read_snapshot(NAME, "panel.json"):
        for t in el.get("elems") or [el]:
            if t.get("model_class") == "InteractiveTool":
                out[t["id"]] = t
    return out


def _commands(comments: list) -> dict[str, list[tuple[int, dict]]]:
    """short tool id -> [(issue number, command params)] from /request and /test."""
    out = defaultdict(list)
    for c in sorted(comments, key=lambda c: c["created_at"]):
        for m in _CMD.finditer(c.get("body") or ""):
            kv = {k: a or b for k, a, b in _KV.findall(m.group(2))}
            if kv.get("id"):
                out[kv["id"]].append((int(c["issue_url"].rsplit("/", 1)[1]), kv))
    return out


def _stats(comments: list) -> dict[str, dict[str, dict]]:
    """section id -> row key (tool short id or workshop name) -> counts, latest reply wins."""
    out = {}
    for c in sorted(comments, key=lambda c: c["created_at"]):
        m = re.search(r"Stats for ([^:\s]+):", c.get("body") or "")
        if not m:
            continue
        rows = {}
        for line in c["body"].splitlines():
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(cells) == 3 and cells[1].isdigit() and cells[2].isdigit():
                rows[cells[0]] = {"launches": int(cells[1]), "users": int(cells[2])}
        out[m.group(1).lower()] = rows
    return out


def _source_url(s: str | None) -> str | None:
    if not s:
        return None
    s = s.strip().rstrip("/")
    if re.fullmatch(r"[\w.-]+/[\w.-]+", s):
        s = f"https://github.com/{s}"
    elif not s.startswith("http"):
        s = f"https://{s}"
    return s if re.match(r"https?://[^/]+/.+", s) else None


def _dates(body: str) -> tuple[str | None, str | None, str | None]:
    m = re.search(r"Workshop Date\(s\):\s*(.+?)\s*-\s*(.+?)\s*$", body or "", re.M)
    if not m:
        return None, None, None
    try:
        a, b = (datetime.strptime(x, "%B %d, %Y").date().isoformat() for x in m.groups())
    except ValueError:
        return None, None, m.group(0)
    return (a, b, None) if b >= a else (a, None, m.group(0))


def normalize():
    tools = _tools()
    conf = _panel_config()
    live = _live_panel()
    issues = {i["number"]: i for i in read_snapshot(NAME, "issues.json")}
    comments = read_snapshot(NAME, "comments.json")
    cmds = _commands(comments)
    stats = _stats(comments)
    ids = sorted(t for t in set(tools) | set(live) if t.startswith(PREFIX))

    for tid in ids:
        short = tid.removeprefix(PREFIX)
        x, lv, pc = tools.get(tid, {}), live.get(tid, {}), conf.get(tid, {})
        uses = cmds.get(short, [])
        per_issue = Counter(n for n, _ in uses)
        issue_no = max(per_issue, key=lambda n: (per_issue[n], n)) if per_issue else None
        cmd = next((kv for n, kv in reversed(uses) if n == issue_no), {})
        issue = issues.get(issue_no, {})

        # Galaxy reports tools under a panel label as their own "section"; trust the
        # tool_conf sections, and the request's section only for tools not in tool_conf.
        section = pc.get("section") or (None if pc else cmd.get("section"))
        section_id = pc.get("section_id")
        help_url = _source_url(x.get("help_url"))
        if help_url and REPO.lower() in help_url.lower():
            help_url = None  # points back at the request issue, not a source repo
        source = help_url or _source_url(cmd.get("source"))
        launch = f"{SITE}/tool_runner?tool_id={tid}" if tid in live else None
        url = source or issue.get("html_url") or launch or f"{SITE}/?tool_id={tid}"

        name = x.get("name") or lv.get("name") or short
        desc = x.get("description") or lv.get("description")
        # Galaxy shows "<name> <description>"; names like "wSIR:" only make sense joined.
        title = f"{name} {desc}" if name.endswith(":") and desc else name
        rec = {
            "id": f"{NAME}:{short}",
            "source": {
                "name": NAME,
                "native_id": short,
                "snapshot": rel(x["file"] if x else snapshot_path(NAME, "panel.json")),
            },
            "kind": "software" if pc.get("label") == "Bioconductor RStudio" else "workshop",
            "title": title,
            "url": url,
            "keywords": [],
            "ids": {"orchestra": tid},
        }
        if desc:
            rec["description"] = desc
        if issue.get("html_url") and url != issue["html_url"]:
            rec["urls"] = [issue["html_url"]]
        if (g := github_repo(url)) and "github.com" in url:
            rec["ids"]["github"] = g
        if launch:
            rec["launch_url"] = launch
        start, end, raw_dates = _dates(issue.get("body"))
        if start:
            rec["start_date"] = start
        if end:
            rec["end_date"] = end
        if section:
            rec["event"] = section
            rec["relations"] = [{"type": "part-of", "target": event_key(section)}]
        counts = stats.get((section_id or "").lower(), {})
        if m := counts.get(short) or counts.get(rec["title"]):
            rec["metrics"] = m
        extra = {
            "container": x.get("container"),
            "panel_section_id": section_id,
            "panel_label": pc.get("label"),
            "deployed": tid in live,
            "in_generated": bool(x),
            "issue": issue_no,
            "issue_labels": [lb["name"] for lb in issue.get("labels", [])],
            "requested_by": (issue.get("user") or {}).get("login"),
            "request_title": cmd.get("title"),
            "request_section": cmd.get("section"),
            "workshop_dates_raw": raw_dates,
        }
        if m2 := re.search(r"Expected Number of Participants:\s*(\d+)", issue.get("body") or ""):
            extra["expected_participants"] = int(m2.group(1))
        rec["extra"] = {k: v for k, v in extra.items() if v not in (None, "", [])}
        yield rec
