"""Bioconductor workflow packages (#13), from the release workflows VIEWS file.

VIEWS is the machine-readable package index (DCF: `Field: value` with indented
continuation lines, records separated by blank lines).
"""

import re

from bits.http import get
from bits.ids import github_repo
from bits.io import read_snapshot, rel, snapshot_path, write_snapshot

NAME = "workflows"
VIEWS_URL = "https://bioconductor.org/packages/release/workflows/VIEWS"
BASE = "https://bioconductor.org/packages/release/workflows"
# Build tooling and base R packages: not something the workflow teaches.
_NOT_TAUGHT = {"R", "knitr", "rmarkdown", "BiocStyle", "testthat", "BiocManager"} | {
    "stats",
    "utils",
    "methods",
    "graphics",
    "grDevices",
    "tools",
    "parallel",
    "stats4",
    "grid",
    "datasets",
    "splines",
}
_ROLE = {"aut": "author", "cre": "author"}


def parse_views(text: str) -> list[dict]:
    records = []
    for block in re.split(r"\n\s*\n", text.strip()):
        rec, field = {}, None
        for line in block.splitlines():
            if line[0] in " \t" and field:
                rec[field] += " " + line.strip()
            else:
                field, _, value = line.partition(":")
                rec[field] = value.strip()
        records.append(rec)
    return records


def _people(author: str) -> list[dict]:
    out = []
    for part in re.split(r",\s*(?![^\[\(]*[\]\)])|\s+and\s+", author):
        m = re.match(r"^(.*?)\s*(?:\[([^\]]*)\])?\s*(?:\(([^)]*)\))?\s*$", part.strip())
        if not m or not m[1]:
            continue
        roles = [r.strip() for r in (m[2] or "").split(",")]
        person = {
            "name": m[1],
            "role": next((_ROLE[r] for r in roles if r in _ROLE), "contributor"),
        }
        if orcid := re.search(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", m[3] or ""):
            person["orcid"] = orcid[1]
        out.append(person)
    return out


def _names(field: str) -> list[str]:
    return [n for n in (re.sub(r"\s*\(.*", "", p).strip() for p in field.split(",")) if n]


def extract() -> None:
    write_snapshot(NAME, "VIEWS", get(VIEWS_URL).text)


def normalize():
    snap = rel(snapshot_path(NAME, "VIEWS"))
    for r in parse_views(read_snapshot(NAME, "VIEWS", as_json=False)):
        if r["Title"] == "ERROR":  # VIEWS placeholder for a package that failed to build
            continue
        pkg = r["Package"]
        urls = [u for u in re.split(r"[\s,]+", r.get("URL", "")) if u.startswith("http")]
        vignette = r.get("vignettes", "").split(",")[0].strip()
        urls += [f"{BASE}/vignettes/{vignette.removeprefix('vignettes/')}"] if vignette else []
        repos = [g for u in urls if (g := github_repo(u))]
        packages = sorted(
            {n for f in ("Depends", "Imports", "Suggests") for n in _names(r.get(f, ""))}
            - _NOT_TAUGHT
        )
        yield {
            "id": f"{NAME}:{pkg}",
            "source": {"name": NAME, "native_id": pkg, "snapshot": snap},
            "kind": "workflow",
            "title": r["Title"],
            "url": f"https://bioconductor.org/packages/{pkg}",
            **({"description": r["Description"]} if r.get("Description") else {}),
            "keywords": sorted({v.strip() for v in r.get("biocViews", "").split(",") if v.strip()}),
            "ids": {"package": pkg, **({"github": repos[0]} if repos else {})},
            "urls": urls,
            "people": _people(r.get("Author", "")),
            "packages": packages,
            "license": r.get("License", ""),
            "version": r.get("Version", ""),
            **({"date_published": r["Date/Publication"]} if r.get("Date/Publication") else {}),
            **(
                {"date_modified": r["git_last_commit_date"]}
                if r.get("git_last_commit_date")
                else {}
            ),
        }
