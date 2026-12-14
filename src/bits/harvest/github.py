"""GitHub repos: Bioconductor org training repos and BuildABiocWorkshop-derived workshops (#12).

(a) Bioconductor org: every repo is listed (org-repos.json); normalize keeps the
    hand-curated ORG_TRAINING allowlist (name -> kind). Conference website repos
    are left to the conferences harvester (#11), infrastructure and packages are
    dropped.
(b) Workshops built from the BuildABiocWorkshop template, found by code search
    (SEARCHES). Each candidate's DESCRIPTION, homepage and counts come from one
    GraphQL lookup; normalize keeps those that look like workshops (is_workshop).
"""

import json
import re
import shutil
import time

from bits.http import client, get, github_headers
from bits.ids import event_key, github_repo
from bits.io import read_snapshot, snapshot_path, write_snapshot

NAME = "github"
API = "https://api.github.com"
TEMPLATE = "github:bioconductor/buildabiocworkshop"

SEARCHES = {
    "dockerimage": 'filename:DESCRIPTION "DockerImage:"',
    "buildabiocworkshop": "BuildABiocWorkshop path:.github/workflows",
    "biocworkshop": "biocworkshop path:.github/workflows",
    # Job name of the template's basic_checks.yaml; finds derived repos whose
    # workflow no longer names the template.
    "template-job": '"Check, build, and push image" path:.github/workflows',
}

# Bioconductor org repos that are training material. Kind per repo; course-run
# repos of Carpentries lessons are handled by CARPENTRIES_RUNS.
ORG_TRAINING = {
    "AdvancedR_stage1": "tutorial",
    "agentic-ai-workshop-2026-boston": "workshop",
    "BCC2020": "workshop",
    "BioC2015DDay": "workshop",
    "BioC2015Introduction": "workshop",
    "Bioc2015LintrCovr": "presentation",
    "BioC2016Introduction": "workshop",
    "BiocAdvanced": "course",
    "BiocAsiaPacific2015": "workshop",
    "bioc_book_packages": "book",
    "bioc_mentorship_docs": "document",
    "bioconductor-community-handbook": "book",
    "bioconductor-training": "webpage",
    "BiocEMBO2015": "course-run",
    "BiocGithubHelp": "document",
    "BiocGPU": "document",
    "BiocHowTo": "collection",
    "BiocIntro": "course",
    "BiocLyon2015": "course-run",
    "BiocTalks": "collection",
    "BiocTrainer": "course",
    "BiocUruguay2015": "course-run",
    "BiocWorkshops": "collection",
    "BiocWorkshops2019": "collection",
    "Brisbane2016": "workshop",
    "BuildABiocWorkshop": "software",
    "CBIIT": "presentation",
    "CDSE2016": "workshop",
    "ChinaR2016": "presentation",
    "classes.bioconductor.org": "book",
    "copy-number-analysis": "tutorial",
    "CSAMA": "course",
    "CSAMA-labs": "lesson",
    "CSAMA2015": "course-run",
    "CSAMA2016": "course-run",
    "CSAMAMorgan": "slides",
    "DDayChallenge": "tutorial",
    "docker.workshop": "workshop",
    "EfficientScalableLab": "lesson",
    "ENAR2016": "workshop",
    "gfvWorkflows": "workflow",
    "IntermediateR": "course",
    "ISMB.OSCA": "workshop",
    "LearnBioconductor": "course",
    "newPackageAuthorsHangout": "presentation",
    "OrchestratingSingleCellAnalysis": "book",
    "pkgrevdocs": "book",
    "Sydney2016": "workshop",
    "UIdaho2017": "workshop",
    "UseBioconductor": "course",
    "useR2015": "workshop",
}
# Dated Carpentries workshop repos (YYYY-MM-DD-<Lesson>-<Venue>): lesson -> source lesson repo.
CARPENTRIES_RUNS = {
    "BiocIntro": "carpentries-incubator/bioc-intro",
    "BiocProject": "carpentries-incubator/bioc-project",
    "BiocRnaseq": "carpentries-incubator/bioc-rnaseq",
    "RNASeq": "carpentries-incubator/bioc-rnaseq",
}
_RUN = re.compile(r"^(\d{4}-\d{2}-\d{2})-([A-Za-z]+)-([A-Za-z0-9]+)$")
# Venue suffix -> event name when the venue is a conference.
RUN_EVENTS = {"Heidelberg": "EuroBioC2022"}
# Parts of org repos that belong to another org repo.
ORG_PARTS = {
    "CSAMA-labs": ("part-of", "github:bioconductor/csama"),
    "CSAMAMorgan": ("part-of", "github:bioconductor/csama"),
    "CSAMA2015": ("run-of", "github:bioconductor/csama"),
    "CSAMA2016": ("run-of", "github:bioconductor/csama"),
}
ORG_EVENTS = {
    "BioC2015DDay": "BioC2015",
    "BioC2015Introduction": "BioC2015",
    "Bioc2015LintrCovr": "BioC2015",
    "docker.workshop": "BioC2015",
    "BioC2016Introduction": "BioC2016",
    "BiocWorkshops": "BioC2018",
    "BiocWorkshops2019": "BioC2019",
    "ISMB.OSCA": "ISMB2023",
    "BCC2020": "BCC2020",
    "useR2015": "useR2015",
    "ENAR2016": "ENAR2016",
}

_REPO_FIELDS = """
  nameWithOwner url description homepageUrl stargazerCount forkCount
  isFork isArchived createdAt pushedAt
  licenseInfo { spdxId }
  repositoryTopics(first: 20) { nodes { topic { name } } }
  description_file: object(expression: "HEAD:DESCRIPTION") { ... on Blob { text } }
  vignettes: object(expression: "HEAD:vignettes") { ... on Tree { entries { name } } }
  pkgdown: object(expression: "HEAD:_pkgdown.yml") { id }
"""


def _search(key: str, q: str) -> list[str]:
    """All pages of one code search; returns repo full names."""
    repos, page = [], 1
    while True:
        r = get(
            f"{API}/search/code",
            params={"q": q, "per_page": 100, "page": page},
            headers=github_headers(),
        )
        data = r.json()
        write_snapshot(NAME, f"search/{key}-{page:02d}.json", data)
        repos += [i["repository"]["full_name"] for i in data["items"]]
        time.sleep(7)  # code search allows 10 requests/minute
        if page * 100 >= min(data["total_count"], 1000) or not data["items"]:
            return repos
        page += 1


def _graphql(names: list[str]) -> dict:
    parts = []
    for n, full in enumerate(names):
        owner, repo = full.split("/")
        parts.append(f'r{n}: repository(owner: "{owner}", name: "{repo}") {{{_REPO_FIELDS}}}')
    with client(headers=github_headers()) as c:
        r = c.post(f"{API}/graphql", json={"query": "{" + "\n".join(parts) + "}"})
    r.raise_for_status()
    return r.json()


def extract() -> None:
    for d in ("search", "repos"):  # page/batch counts vary between runs
        shutil.rmtree(snapshot_path(NAME, d), ignore_errors=True)
    org, page = [], 1
    while True:
        r = get(
            f"{API}/orgs/Bioconductor/repos",
            params={"per_page": 100, "page": page},
            headers=github_headers(),
        )
        org += r.json()
        if len(r.json()) < 100:
            break
        page += 1
    write_snapshot(NAME, "org-repos.json", sorted(org, key=lambda x: x["full_name"].lower()))

    found = {n for key, q in SEARCHES.items() for n in _search(key, q)}
    wanted = {f"Bioconductor/{n}" for n in ORG_TRAINING} | {
        r["full_name"] for r in org if _RUN.match(r["name"])
    }
    names = sorted(wanted | {n for n in found if not n.lower().startswith("bioc/")}, key=str.lower)
    batches = [names[i : i + 50] for i in range(0, len(names), 50)]
    for n, batch in enumerate(batches, 1):
        write_snapshot(NAME, f"repos/{n:02d}.json", {"names": batch, "response": _graphql(batch)})


# ---------------------------------------------------------------- normalize

# Workshop-looking text in repo name, DESCRIPTION Title or repo description.
TRAINING = re.compile(
    r"workshop|tutorial|course|training|teach|lesson|demo|intro|masterclass|lecture"
    r"|hackathon|(?<!\d)20[12]\d(?!\d)",
    re.I,
)
_EVENT = re.compile(r"(eurobioc|biocasia|bioc|gbcc)[_-]?(20\d\d)", re.I)
TEMPLATE_TITLE = re.compile(r"workshop template and github actions", re.I)
_ORCID = re.compile(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])")
_ROLES = {"aut": "author", "cre": "author", "ctb": "contributor"}


def parse_dcf(text: str) -> dict[str, str]:
    """DESCRIPTION fields; continuation lines joined with single spaces."""
    fields, key = {}, None
    for line in text.splitlines():
        if line[:1].isspace() and key:
            fields[key] += " " + line.strip()
        elif m := re.match(r"^([\w@./-]+):\s*(.*)$", line):
            key = m.group(1)
            fields[key] = m.group(2).strip()
    return fields


def _split_top(s: str) -> list[str]:
    """Split on commas outside parentheses and quotes."""
    out, depth, cur, quote = [], 0, "", None
    for ch in s:
        if quote:
            quote = None if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(cur)
            cur = ""
            continue
        cur += ch
    return [*out, cur] if cur.strip() else out


def _strings(expr: str) -> list[str]:
    return re.findall(r"[\"']([^\"']*)[\"']", expr)


def parse_authors_r(expr: str) -> list[dict]:
    """people from an Authors@R expression: person(...) calls, names, roles, ORCID comments."""
    people = []
    for m in re.finditer(r"person\s*\(", expr):
        depth, i = 1, m.end()
        while i < len(expr) and depth:
            depth += {"(": 1, ")": -1}.get(expr[i], 0)
            i += 1
        named, positional = {}, []
        for arg in _split_top(expr[m.end() : i - 1]):
            if a := re.match(r"^\s*[\"']?(\w+)[\"']?\s*=(.*)$", arg, re.S):
                named[a.group(1)] = a.group(2)
            else:
                positional.append(arg)
        given = named.get("given", positional[0] if positional else "")
        family = named.get("family", positional[1] if len(positional) > 1 else "")
        name = " ".join([*_strings(given), *_strings(family)]).strip()
        if not name:
            continue
        p = {"name": re.sub(r"\s+", " ", name)}
        if o := _ORCID.search(named.get("comment", "")):
            p["orcid"] = o.group(1)
        roles = {_ROLES[r] for r in _strings(named.get("role", "")) if r in _ROLES}
        if roles:
            p["role"] = "author" if "author" in roles else "contributor"
        people.append(p)
    return people


def parse_author_field(text: str) -> list[dict]:
    """people from a free-text Author: field ('A [aut, cre] (<orcid>), B [ctb]')."""
    people = []
    for chunk in re.split(r",\s*(?![^\[(]*[\])])|\band\b", text):
        name = re.sub(r"\[.*?\]|\(.*?\)|<.*?>", "", chunk).strip(" .")
        if not name:
            continue
        p = {"name": name}
        if o := _ORCID.search(chunk):
            p["orcid"] = o.group(1)
        people.append(p)
    return people


def _packages(dcf: dict) -> list[str]:
    deps = ",".join(dcf.get(f, "") for f in ("Depends", "Imports"))
    names = [re.sub(r"\(.*?\)", "", d).strip() for d in deps.split(",")]
    return list(dict.fromkeys(n for n in names if n and n != "R"))


def _landing(repo: dict, dcf: dict, full: str) -> tuple[str, list[str]]:
    """url = pkgdown/homepage if set, else the repo; repo goes to urls.

    Homepages that point at another repo (copied from the template or a
    sibling) are ignored so they do not merge distinct repos in dedup.
    """
    cands = [u.strip() for u in re.split(r"[,\s]+", dcf.get("URL", "")) if u.startswith("http")]
    cands.append(repo.get("homepageUrl") or "")
    ok = [
        u
        for u in cands
        if u.startswith("http")
        and "github.com/" not in u
        and github_repo(u, root_only=False) in (None, full)
    ]
    repo_url = repo["url"]
    return (ok[0], [repo_url]) if ok else (repo_url, [])


def _hits() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for p in sorted(snapshot_path(NAME, "search").glob("*-*.json")):
        key = p.stem.rsplit("-", 1)[0]
        for item in json.loads(p.read_text())["items"]:
            out.setdefault(item["repository"]["full_name"].lower(), set()).add(key)
    return out


def _repos() -> dict[str, tuple[dict, str]]:
    """full name (lowercase) -> (GraphQL repo, snapshot path)."""
    out = {}
    for p in sorted(snapshot_path(NAME, "repos").glob("[0-9]*.json")):
        data = json.loads(p.read_text())
        for n, _ in enumerate(data["names"]):
            if r := data["response"]["data"].get(f"r{n}"):
                out[r["nameWithOwner"].lower()] = (r, f"extract/{NAME}/repos/{p.name}")
    return out


def is_derived(dcf: dict, hits: set[str]) -> bool:
    """Built from the BuildABiocWorkshop template: DockerImage field or the template's job name."""
    return "DockerImage" in dcf or "template-job" in hits


def is_workshop(full: str, repo: dict, dcf: dict, derived: bool) -> bool:
    """Workshop words in name, Title or repo description; template-derived repos
    also count their DESCRIPTION Description (too noisy for plain packages)."""
    parts = [full.split("/")[1], dcf.get("Title", ""), repo.get("description") or ""]
    if derived:
        parts.append(dcf.get("Description", ""))
    return bool(TRAINING.search(" ".join(parts)))


def observation(full: str, repo: dict, snapshot: str, kind: str, hits: set[str]) -> dict:
    dcf = parse_dcf((repo.get("description_file") or {}).get("text") or "")
    title = dcf.get("Title", "")
    # DESCRIPTION still the template's (title and authors copied verbatim)
    untouched = bool(TEMPLATE_TITLE.search(title)) and f"github:{full}" != TEMPLATE
    if not title or untouched:
        title = (repo.get("description") or "").strip() or repo["nameWithOwner"].split("/")[1]
    url, urls = _landing(repo, dcf, full)
    if untouched:
        people = []
    elif "Authors@R" in dcf:
        people = parse_authors_r(dcf["Authors@R"])
    else:
        people = parse_author_field(dcf.get("Author", ""))
    topics = [n["topic"]["name"] for n in repo["repositoryTopics"]["nodes"]]
    views = [v.strip() for v in dcf.get("biocViews", "").split(",") if v.strip()]
    relations = []
    if is_derived(dcf, hits) and f"github:{full}" != TEMPLATE:
        relations.append({"type": "based-on", "target": TEMPLATE})
    if m := _EVENT.search(full.split("/")[1]):
        relations.append({"type": "part-of", "target": event_key(m.group(1) + m.group(2))})
    rec = {
        "id": f"{NAME}:{full}",
        "source": {"name": NAME, "native_id": full, "snapshot": snapshot},
        "kind": kind,
        "title": title,
        "description": dcf.get("Description") or (repo.get("description") or "").strip(),
        "keywords": list(dict.fromkeys([*views, *topics])),
        "url": url,
        "urls": urls,
        "ids": {"github": full},
        "date_published": repo["createdAt"],
        "date_modified": repo["pushedAt"],
        "people": people,
        "packages": _packages(dcf),
        "license": dcf.get("License") or (repo.get("licenseInfo") or {}).get("spdxId"),
        "version": dcf.get("Version"),
        "metrics": {"stars": repo["stargazerCount"], "forks": repo["forkCount"]},
        "relations": relations,
        "extra": {
            "archived": repo["isArchived"] or None,
            "docker_image": dcf.get("DockerImage"),
            "vignettes": [e["name"] for e in (repo.get("vignettes") or {}).get("entries", [])],
            "pkgdown": bool(repo.get("pkgdown")) or None,
            "search_hits": sorted(hits),
        },
    }
    rec["extra"] = {k: v for k, v in rec["extra"].items() if v not in (None, [], "")}
    return {k: v for k, v in rec.items() if k == "keywords" or v not in (None, "", [], {})}


def normalize():
    repos, hits = _repos(), _hits()
    org = {r["name"]: r for r in read_snapshot(NAME, "org-repos.json")}
    for name, r in org.items():
        full = r["full_name"].lower()
        if full not in repos:
            continue
        repo, snap = repos[full]
        run = _RUN.match(name)
        if run and run.group(2) in CARPENTRIES_RUNS:
            rec = observation(full, repo, snap, "course-run", hits.get(full, set()))
            date, lesson, venue = run.groups()
            rec["start_date"] = date
            rec["relations"] = [{"type": "run-of", "target": f"github:{CARPENTRIES_RUNS[lesson]}"}]
            event = RUN_EVENTS.get(venue) or (
                venue + date[:4] if venue.lower() == "eurobioc" else venue
            )
            rec["relations"].append({"type": "part-of", "target": event_key(event)})
            yield rec
        elif name in ORG_TRAINING:
            rec = observation(full, repo, snap, ORG_TRAINING[name], hits.get(full, set()))
            rels = rec.get("relations", [])
            if name in ORG_PARTS:
                t, target = ORG_PARTS[name]
                rels.append({"type": t, "target": target})
            if name in ORG_EVENTS and not any(x["target"].startswith("event:") for x in rels):
                rels.append({"type": "part-of", "target": event_key(ORG_EVENTS[name])})
            if rels:
                rec["relations"] = rels
            yield rec

    for full, (repo, snap) in sorted(repos.items()):
        if full.startswith("bioconductor/"):
            continue  # org repos are handled above
        dcf = parse_dcf((repo.get("description_file") or {}).get("text") or "")
        h = hits.get(full, set())
        derived = is_derived(dcf, h)
        workshop = is_workshop(full, repo, dcf, derived)
        if repo["isFork"] or not dcf or not (workshop or derived):
            continue
        # ponytail: keyword heuristic; derived repos without workshop words keep a weaker kind
        yield observation(
            full, repo, snap, _derived_kind(full, dcf) if not workshop else "workshop", h
        )


def _derived_kind(full: str, dcf: dict) -> str:
    """Kind for a template-derived repo without workshop words."""
    text = full.split("/")[1] + " " + dcf.get("Title", "")
    if re.search(r"workflow", text, re.I):
        return "workflow"
    if re.search(r"documentation|material", text, re.I):
        return "tutorial"
    return "software"
