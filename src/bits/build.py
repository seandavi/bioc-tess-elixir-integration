"""Dedup observations into entities, apply overrides (#3, #4).

observations/*.jsonl + overrides/*.yaml
  -> crosswalk (observation id -> entity id), entities, warnings

Linking: union-find over strong keys (bits.ids.strong_keys). Weak matches
(title, date, people) are never merged automatically; curate them with a
`merge` override.
"""

import re
from collections import defaultdict
from pathlib import Path

import yaml

from bits import OBSERVATIONS, OVERRIDES
from bits.ids import best_key, github_repo, normalize_url, strong_keys, youtube_id
from bits.io import read_jsonl

# Field precedence when observations disagree: earlier sources win.
# Hand-maintained, curated sources first; scraped/aggregated ones last.
SOURCE_PRIORITY = [
    "tess",
    "books",
    "workflows",
    "carpentries",
    "trainingsite",
    "orchestra",
    "conferences",
    "coursetsv",
    "zenodo",
    "github",
    "youtube",
    "glittr",
    "events",
]
_LIST_FIELDS = {"keywords", "urls", "packages", "topics", "audience"}
_SCALAR_SKIP = {"id", "source", "ids", "people", "relations", "metrics", "extra", "url"}

OPS = {"merge", "split", "hide", "set"}


class UnionFind:
    def __init__(self):
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        self.parent[self.find(a)] = self.find(b)


def load_observations(d: Path = OBSERVATIONS) -> list[dict]:
    return [r for p in sorted(d.glob("*.jsonl")) for r in read_jsonl(p)]


def load_overrides(d: Path = OVERRIDES) -> tuple[list[dict], list[str]]:
    """All override ops from overrides/*.yaml (each file is a YAML list)."""
    ops, probs = [], []
    for p in sorted(d.glob("*.y*ml")):
        for n, op in enumerate(yaml.safe_load(p.read_text()) or [], 1):
            where = f"{p.name}#{n}"
            if not isinstance(op, dict) or op.get("op") not in OPS:
                probs.append(f"{where}: op must be one of {sorted(OPS)}")
            elif not op.get("reason"):
                probs.append(f"{where}: reason is required")
            elif op["op"] == "merge" and len(op.get("ids", [])) < 2:
                probs.append(f"{where}: merge needs ids: [a, b, ...]")
            elif op["op"] != "merge" and not op.get("id"):
                probs.append(f"{where}: {op['op']} needs id")
            elif op["op"] == "set" and not isinstance(op.get("fields"), dict):
                probs.append(f"{where}: set needs fields: {{...}}")
            else:
                ops.append({**op, "_where": where})
    return ops, probs


def _priority(obs: dict) -> tuple[int, str]:
    name = obs["source"]["name"]
    rank = SOURCE_PRIORITY.index(name) if name in SOURCE_PRIORITY else len(SOURCE_PRIORITY)
    return rank, obs["id"]


def _url_rank(u: str) -> int:
    """Canonical URL preference: site/pkgdown > repo > DOI landing > video."""
    if youtube_id(u):
        return 3
    if "doi.org/" in u or "zenodo.org/" in u:
        return 2
    if github_repo(u, root_only=False) and "github.com" in u:
        return 1
    return 0


def cluster(obs: list[dict], ops: list[dict]) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """Returns (crosswalk obs->entity, key index key->entity, warnings)."""
    by_id = {o["id"]: o for o in obs}
    warnings = []
    split = set()
    for op in ops:
        if op["op"] == "split":
            if op["id"] in by_id:
                split.add(op["id"])
            else:
                warnings.append(f"{op['_where']}: stale split, unknown observation {op['id']}")

    uf = UnionFind()
    keys_of = {}
    for o in obs:
        ks = strong_keys(o)
        keys_of[o["id"]] = ks
        uf.find(o["id"])
        if o["id"] in split:
            continue
        for k in ks:
            uf.union(o["id"], f"key|{k}")
    for op in ops:
        if op["op"] == "merge":
            known = [i for i in op["ids"] if i in by_id]
            for i in set(op["ids"]) - set(known):
                warnings.append(f"{op['_where']}: stale merge, unknown observation {i}")
            for i in known[1:]:
                uf.union(known[0], i)

    members = defaultdict(list)
    for o in obs:
        members[uf.find(o["id"])].append(o["id"])
    crosswalk, index, used = {}, {}, set()
    for ids in members.values():
        ks = set().union(*(keys_of[i] for i in ids))
        eid = best_key(ks) if ks else ids[0]
        # Distinct roots can pick the same best key only when a split forced them
        # apart; disambiguate with the observation id.
        if eid in used:
            eid = f"{eid}#{min(ids)}"
        used.add(eid)
        for i in ids:
            crosswalk[i] = eid
            index[i] = eid
        for k in ks:
            index.setdefault(k, eid)
        srcs = [by_id[i]["source"]["name"] for i in ids]
        dup = {s for s in srcs if srcs.count(s) > 1}
        if dup:
            warnings.append(f"{eid}: {len(ids)} observations, same source repeated {sorted(dup)}")
    return crosswalk, index, warnings


def resolve(target: str, index: dict[str, str]) -> str:
    """Map a relation target (observation id or key) to an entity id if known."""
    if target in index:
        return index[target]
    if target.startswith("url:"):
        return index.get("url:" + normalize_url(target[4:]), target)
    return target


def assemble(obs: list[dict], crosswalk: dict, index: dict) -> dict[str, dict]:
    groups = defaultdict(list)
    for o in obs:
        groups[crosswalk[o["id"]]].append(o)
    entities = {}
    for eid, members in sorted(groups.items()):
        members.sort(key=_priority)
        e: dict = {"id": eid, "observations": [m["id"] for m in members]}
        for m in members:
            for k, v in m.items():
                if k in _SCALAR_SKIP or k in _LIST_FIELDS or v in (None, "", [], {}):
                    continue
                e.setdefault(k, v)
        for f in _LIST_FIELDS:
            vals = list(dict.fromkeys(x for m in members for x in m.get(f, [])))
            if vals:
                e[f] = vals
        ids = {}
        for m in members:
            for k, v in m.get("ids", {}).items():
                ids.setdefault(k, v)
        if ids:
            e["ids"] = ids
        people, seen = [], {}
        for m in members:
            for p in m.get("people", []):
                key = re.sub(r"\W", "", p["name"].lower())
                if key in seen:
                    seen[key].update({k: v for k, v in p.items() if k not in seen[key]})
                else:
                    seen[key] = dict(p)
                    people.append(seen[key])
        if people:
            e["people"] = people
        metrics = {}
        for m in members:
            for k, v in m.get("metrics", {}).items():
                metrics[f"{m['source']['name']}_{k}"] = v
        if metrics:
            e["metrics"] = metrics
        urls = list(dict.fromkeys(u for m in members for u in [m["url"], *m.get("urls", [])]))
        e["url"] = min(urls, key=lambda u: (_url_rank(u), urls.index(u)))
        same = [u for u in urls if normalize_url(u) != normalize_url(e["url"])]
        e["same_as"] = same
        e.pop("urls", None)
        rels = {
            (r["type"], resolve(r["target"], index))
            for m in members
            for r in m.get("relations", [])
        }
        rels = {(t, x) for t, x in rels if x != eid}
        if rels:
            e["relations"] = [{"type": t, "target": x} for t, x in sorted(rels)]
        e["sources"] = sorted({m["source"]["name"] for m in members})
        entities[eid] = e
    return entities


def apply_post_ops(entities: dict, ops: list[dict], index: dict) -> list[str]:
    warnings = []
    for op in ops:
        if op["op"] not in {"hide", "set"}:
            continue
        eid = index.get(op["id"], op["id"])
        if eid not in entities:
            warnings.append(f"{op['_where']}: stale {op['op']}, unknown id {op['id']}")
            continue
        if op["op"] == "hide":
            entities[eid]["hidden"] = op["reason"]
        else:
            entities[eid].update(op["fields"])
    return warnings


def build(obs_dir: Path = OBSERVATIONS, ovr_dir: Path = OVERRIDES):
    """Returns (entities list, crosswalk rows, warnings, override problems)."""
    obs = load_observations(obs_dir)
    ops, probs = load_overrides(ovr_dir)
    crosswalk, index, warnings = cluster(obs, ops)
    entities = assemble(obs, crosswalk, index)
    warnings += apply_post_ops(entities, ops, index)
    xw = [{"id": o, "entity": e} for o, e in crosswalk.items()]
    return list(entities.values()), xw, warnings, probs
