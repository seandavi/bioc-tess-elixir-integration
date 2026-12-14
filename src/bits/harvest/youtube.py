"""YouTube @bioconductor channel: videos, livestreams, shorts and playlists (#8).

Uses yt-dlp's Python API (no API key, no downloads). Playlists become
`collection` observations; videos point `part-of` at them.
"""

import re
import sys
import time

from yt_dlp import YoutubeDL

from bits.ids import event_key
from bits.io import read_snapshot, rel, snapshot_path, write_snapshot

NAME = "youtube"
CHANNEL = "https://www.youtube.com/user/bioconductor"
TABS = ["videos", "streams", "shorts"]
PAUSE = 1.0  # seconds between per-video requests
VIDEO_FIELDS = [
    "id", "title", "description", "upload_date", "duration", "tags", "view_count",
    "like_count", "thumbnail", "channel_id", "live_status", "chapters", "availability",
    "language",
]  # fmt: skip


def _ydl(**opts) -> YoutubeDL:
    return YoutubeDL({"quiet": True, "no_warnings": True, "ignore_no_formats_error": True, **opts})


def _retry(fn, what: str, tries: int = 5):
    """Call fn(); on any yt-dlp error back off 5, 10, 20... s (YouTube throttling)."""
    for n in range(tries):
        try:
            return fn()
        except Exception as e:
            if n == tries - 1:
                raise
            wait = 5 * 2**n
            print(f"{what}: {str(e)[:100]}; retry in {wait}s", file=sys.stderr)
            time.sleep(wait)


def extract() -> None:
    flat = _ydl(extract_flat=True)
    full = _ydl(skip_download=True)

    def tab(path: str) -> dict:
        return _retry(lambda: flat.extract_info(f"{CHANNEL}/{path}", download=False), path)

    playlists = []
    for e in tab("playlists")["entries"]:
        p = _retry(lambda e=e: flat.extract_info(e["url"], download=False), e["id"])
        playlists.append(
            {
                "id": p["id"],
                "title": p["title"],
                "description": p.get("description") or "",
                "availability": p.get("availability"),
                "thumbnail": (p.get("thumbnails") or [{}])[-1].get("url"),
                "video_ids": [v["id"] for v in p["entries"]],
                "video_titles": {v["id"]: v.get("title") for v in p["entries"]},
            }
        )
    write_snapshot(NAME, "playlists.json", playlists)

    ids: dict[str, list[str]] = {}  # video id -> channel tabs it was listed on
    for t in TABS:
        for v in tab(t)["entries"]:
            ids.setdefault(v["id"], []).append(t)
    for p in playlists:  # videos in playlists but not on the channel tabs
        for v in p["video_ids"]:
            ids.setdefault(v, [])

    videos = {}
    for i, (vid, tabs) in enumerate(sorted(ids.items()), 1):
        url = f"https://www.youtube.com/watch?v={vid}"
        try:
            info = _retry(lambda url=url: full.extract_info(url, download=False), vid)
            rec = {k: info.get(k) for k in VIDEO_FIELDS}
            rec["chapters"] = [
                {"title": c["title"], "start_time": c["start_time"]} for c in rec["chapters"] or []
            ]
            rec["channel_tabs"] = tabs
        except Exception as e:  # private/deleted videos listed in playlists
            rec = {"id": vid, "channel_tabs": tabs, "error": str(e)[:200]}
        videos[vid] = rec
        print(f"{i}/{len(ids)} {vid} {rec.get('title') or rec.get('error')}", file=sys.stderr)
        time.sleep(PAUSE)
    write_snapshot(NAME, "videos.json", videos)


# --- normalize ---------------------------------------------------------------

_EVENT = re.compile(r"\b(euro\s*bioc|bioc\s*asia|bioconductor|bioc|gbcc)\s*(20\d\d)\b", re.I)
_EVENT_CASE = {
    "eurobioc": "EuroBioC",
    "biocasia": "BiocAsia",
    "bioc": "BioC",
    "bioconductor": "BioC",
    "gbcc": "GBCC",
}


def _event(text: str) -> str | None:
    """'EuroBioC 2024' / 'Bioc2020 Workshops' -> 'EuroBioC2024' / 'BioC2020'."""
    if m := _EVENT.search(text or ""):
        return _EVENT_CASE[re.sub(r"\s", "", m[1]).lower()] + m[2]
    return None


def _iso_duration(sec: int) -> str:
    h, rem = divmod(int(sec), 3600)
    m, s = divmod(rem, 60)
    return (
        "PT"
        + (f"{h}H" if h else "")
        + (f"{m}M" if m else "")
        + (f"{s}S" if s or not (h or m) else "")
    )


def _date(yyyymmdd: str | None) -> str | None:
    return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:]}" if yyyymmdd else None


_MULTI_TALK = re.compile(
    r"short talks?|contributed talks?|lightning|flash talks?|live ?stream|poster pitch"
    r"|sessions?\b|panel|\bday \d",
    re.I,
)


def _multi_talk(title: str) -> bool:
    """Title says the recording holds several talks (chapters mostly mark sections of one talk)."""
    return bool(_MULTI_TALK.search(title))


def normalize():
    playlists = read_snapshot(NAME, "playlists.json")
    videos = read_snapshot(NAME, "videos.json")
    snap = rel(snapshot_path(NAME, "videos.json"))
    snap_pl = rel(snapshot_path(NAME, "playlists.json"))

    member_of: dict[str, list[dict]] = {}
    for p in playlists:
        for vid in p["video_ids"]:
            member_of.setdefault(vid, []).append(p)

    for p in playlists:
        o = {
            "id": f"{NAME}:playlist-{p['id']}",
            "source": {"name": NAME, "native_id": f"playlist-{p['id']}", "snapshot": snap_pl},
            "kind": "collection",
            "title": p["title"],
            "keywords": [],
            "url": f"https://www.youtube.com/playlist?list={p['id']}",
            "ids": {"youtube_playlist": p["id"]},
            "metrics": {"videos": len(p["video_ids"])},
        }
        if p["description"]:
            o["description"] = p["description"]
        if p["thumbnail"]:
            o["thumbnail"] = p["thumbnail"]
        if ev := _event(p["title"]):
            o["event"] = ev
            o["relations"] = [{"type": "recorded-at", "target": event_key(ev)}]
        yield o

    for vid, v in sorted(videos.items()):
        if "error" in v or not v["channel_id"]:  # private/deleted: no metadata at all
            continue
        pls = member_of.get(vid, [])
        ev = _event(v["title"]) or next((e for p in pls if (e := _event(p["title"]))), None)
        o = {
            "id": f"{NAME}:{vid}",
            "source": {"name": NAME, "native_id": vid, "snapshot": snap},
            "kind": "video",
            "title": v["title"],
            "keywords": list(dict.fromkeys(v["tags"] or [])),
            "url": f"https://www.youtube.com/watch?v={vid}",
            "ids": {"youtube": vid},
            "relations": [{"type": "part-of", "target": f"{NAME}:playlist-{p['id']}"} for p in pls],
        }
        if v["description"]:
            o["description"] = v["description"]
        if d := _date(v["upload_date"]):
            o["date_published"] = d
        if v["duration"]:
            o["duration"] = _iso_duration(v["duration"])
        if v["thumbnail"]:
            o["thumbnail"] = v["thumbnail"]
        if v["language"]:
            o["language"] = v["language"]
        o["metrics"] = {
            k: v[f]
            for k, f in [("views", "view_count"), ("likes", "like_count")]
            if v[f] is not None
        }
        if ev:
            o["event"] = ev
            o["relations"].append({"type": "recorded-at", "target": event_key(ev)})
        extra = {"channel_tabs": v["channel_tabs"], "live_status": v["live_status"]}
        if v["chapters"]:
            extra["chapters"] = v["chapters"]
        if _multi_talk(v["title"]):
            extra["multi_talk"] = True
        if v["channel_id"] != "UCqaMSQd_h-2EDGsU6WDiX0Q":
            extra["other_channel"] = v["channel_id"]
        o["extra"] = extra
        yield o
