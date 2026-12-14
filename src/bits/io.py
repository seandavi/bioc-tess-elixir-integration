"""Snapshot and JSON Lines helpers.

Snapshots are one file per (source, name), overwritten on each fetch; git history
holds the dated versions. extract/<source>/_meta.json records when it was fetched.
"""

import json
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path

from bits import EXTRACT, ROOT


def snapshot_path(source: str, name: str) -> Path:
    return EXTRACT / source / name


def write_snapshot(source: str, name: str, data) -> Path:
    """Write raw data (str, bytes, or JSON-able) to extract/<source>/<name>."""
    p = snapshot_path(source, name)
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        p.write_bytes(data)
    elif isinstance(data, str):
        p.write_text(data)
    else:
        p.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    meta = p.parent / "_meta.json"
    m = json.loads(meta.read_text()) if meta.exists() else {}
    m[name] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta.write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
    return p


def read_snapshot(source: str, name: str, *, as_json: bool = True):
    p = snapshot_path(source, name)
    return json.loads(p.read_text()) if as_json else p.read_text()


def rel(p: Path) -> str:
    return str(p.resolve().relative_to(ROOT))


def write_jsonl(path: Path, records: Iterable[dict]) -> int:
    """Write records sorted by id (stable diffs). Returns count."""
    recs = sorted(records, key=lambda r: r["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    return len(recs)


def read_jsonl(path: Path) -> Iterator[dict]:
    with path.open() as f:
        for line in f:
            if line.strip():
                yield json.loads(line)
