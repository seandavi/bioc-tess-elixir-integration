"""Identifier normalization and strong keys for deduplication (#3).

Harvesters use these helpers to fill `ids` and relation targets consistently;
dedup uses `strong_keys()` to link observations of the same resource.

Key forms: doi:<doi>  github:<owner>/<repo>  youtube:<id>  url:<normalized url>
           package:<name>  event:<slug>  youtube_playlist:<id>
"""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|si$|feature$)")
_YT_HOSTS = {"youtube.com", "m.youtube.com", "youtu.be", "youtube-nocookie.com"}
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_DOI = re.compile(r"(10\.\d{4,9}/[^\s\"<>]+)", re.I)
# First path segments on github.com that are not owners.
_GH_RESERVED = {"orgs", "topics", "settings", "sponsors", "marketplace", "features", "search"}


def youtube_id(url: str) -> str | None:
    """Video id from watch, youtu.be, embed, live and shorts URLs."""
    p = urlsplit(url.strip())
    host = (p.hostname or "").removeprefix("www.")
    if host not in _YT_HOSTS:
        return None
    if host == "youtu.be":
        cand = p.path.strip("/").split("/")[0]
    elif p.path == "/watch":
        cand = dict(parse_qsl(p.query)).get("v", "")
    else:
        parts = p.path.strip("/").split("/")
        cand = parts[1] if len(parts) > 1 and parts[0] in {"embed", "live", "shorts", "v"} else ""
    return cand if _YT_ID.match(cand) else None


def normalize_url(url: str) -> str:
    """Canonical form for comparing URLs: https, lowercase host without www,
    no fragment, no tracking params, no trailing slash or index.html.
    YouTube video URLs collapse to https://youtube.com/watch?v=<id>."""
    url = url.strip()
    if vid := youtube_id(url):
        return f"https://youtube.com/watch?v={vid}"
    p = urlsplit(url)
    host = (p.hostname or "").lower().removeprefix("www.")
    if p.port and p.port not in (80, 443):
        host = f"{host}:{p.port}"
    path = re.sub(r"/index\.html?$", "/", p.path)
    path = path.rstrip("/") if path not in ("", "/") else ""
    query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query) if not _TRACKING.match(k)))
    return urlunsplit(("https", host, path, query, ""))


def github_repo(url: str, *, root_only: bool = True) -> str | None:
    """'owner/repo' (lowercase) for github.com/<o>/<r> or <o>.github.io/<r>.

    With root_only (the default, used for identity), deeper paths such as
    /tree/main/lab/1 return None: a page inside a repo is not the repo.
    """
    p = urlsplit(url.strip())
    host = (p.hostname or "").lower().removeprefix("www.")
    parts = [s for s in re.sub(r"/index\.html?$", "", p.path).split("/") if s]
    if host == "github.com":
        if len(parts) < 2 or parts[0].lower() in _GH_RESERVED:
            return None
        if root_only and len(parts) > 2:
            return None
        return f"{parts[0]}/{parts[1].removesuffix('.git')}".lower()
    if host.endswith(".github.io"):
        owner = host.removesuffix(".github.io")
        if not parts:
            return f"{owner}/{host}"
        if root_only and len(parts) > 1:
            return None
        return f"{owner}/{parts[0]}".lower()
    return None


def doi(s: str) -> str | None:
    """Lowercase DOI from a bare DOI, a doi.org URL or a Zenodo record URL."""
    s = s.strip()
    p = urlsplit(s)
    host = (p.hostname or "").removeprefix("www.")
    if host in {"zenodo.org", "sandbox.zenodo.org"}:
        m = re.match(r"^/(?:records?|record)/(\d+)", p.path)
        if m:
            return f"10.5281/zenodo.{m.group(1)}"
    m = _DOI.search(s)
    return m.group(1).rstrip(".,;)").lower() if m else None


def event_key(name: str) -> str:
    """'BioC 2024' / 'Bioc2024' -> 'event:bioc2024'."""
    return "event:" + re.sub(r"[^a-z0-9]", "", name.lower())


def strong_keys(obs: dict) -> set[str]:
    """Identity keys of an observation: its ids plus its own URLs.

    Only the record's own `url`/`urls` count, never relation targets. Event
    records (kind 'event') are also keyed by event_key(event), so relations can
    target 'event:bioc2024' from any source.
    """
    keys = set()
    ids = obs.get("ids", {})
    if v := ids.get("doi"):
        keys.add(f"doi:{v.lower()}")
    if v := ids.get("github"):
        keys.add(f"github:{v.lower()}")
    if v := ids.get("youtube"):
        keys.add(f"youtube:{v}")
    if v := ids.get("youtube_playlist"):
        keys.add(f"youtube_playlist:{v}")
    if v := ids.get("package"):
        keys.add(f"package:{v}")
    if obs.get("kind") == "event" and obs.get("event"):
        keys.add(event_key(obs["event"]))  # an event record is identified by its name
    for u in [obs["url"], *obs.get("urls", [])]:
        if d := doi(u):
            keys.add(f"doi:{d}")
        elif r := github_repo(u):
            keys.add(f"github:{r}")
        elif y := youtube_id(u):
            keys.add(f"youtube:{y}")
        else:
            keys.add(f"url:{normalize_url(u)}")
    return keys


# Entity id = best key in a cluster, by kind priority, then lexical (deterministic).
_PRIORITY = ["doi", "github", "package", "event", "url", "youtube", "youtube_playlist"]


def best_key(keys: set[str]) -> str:
    return min(keys, key=lambda k: (_PRIORITY.index(k.split(":", 1)[0]), k))
