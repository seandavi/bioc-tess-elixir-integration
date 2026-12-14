"""bits command line: harvest, validate."""

import argparse
import sys

from bits import NORMALIZE, OBSERVATIONS
from bits.build import build
from bits.harvest import discover
from bits.io import write_jsonl
from bits.model import errors, validate_file


def cmd_harvest(args) -> int:
    mods = discover()
    names = args.sources or list(mods)
    unknown = set(names) - set(mods)
    if unknown:
        print(f"unknown sources: {sorted(unknown)}; known: {list(mods)}", file=sys.stderr)
        return 2
    rc = 0
    for name in names:
        m = mods[name]
        if not args.no_fetch:
            print(f"[{name}] extract")
            m.extract()
        recs = list(m.normalize())
        bad = [(r.get("id"), e) for r in recs for e in errors(r)]
        for rid, e in bad[:20]:
            print(f"[{name}] INVALID {rid}: {e}", file=sys.stderr)
        rc |= bool(bad)
        n = write_jsonl(OBSERVATIONS / f"{name}.jsonl", recs)
        print(f"[{name}] {n} observations{f', {len(bad)} schema errors' if bad else ''}")
    return rc


def cmd_validate(args) -> int:
    probs = []
    for p in sorted(OBSERVATIONS.glob("*.jsonl")):
        probs += validate_file(p)
    for p in probs:
        print(p)
    print(f"{len(probs)} problems")
    return 1 if probs else 0


def cmd_build(args) -> int:
    entities, xw, warnings, probs = build()
    write_jsonl(NORMALIZE / "entities.jsonl", entities)
    write_jsonl(NORMALIZE / "crosswalk.jsonl", xw)
    (NORMALIZE / "build-warnings.txt").write_text("".join(f"{w}\n" for w in sorted(warnings)))
    for p in probs:
        print(f"override error: {p}", file=sys.stderr)
    multi = sum(len(e["observations"]) > 1 for e in entities)
    print(
        f"{len(xw)} observations -> {len(entities)} entities ({multi} merged), "
        f"{len(warnings)} warnings (normalize/build-warnings.txt)"
    )
    return 1 if probs else 0


def cmd_render(args) -> int:
    from bits.render import run

    stats = run()
    print(", ".join(f"{k}: {v}" for k, v in stats.items()) + " (render/rejected.jsonl)")
    return 0


def cmd_report(args) -> int:
    from bits.report import OUT, run

    run()
    print(f"wrote {OUT.relative_to(OUT.parents[1])}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="bits")
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("harvest", help="extract + normalize sources")
    h.add_argument("sources", nargs="*")
    h.add_argument("--no-fetch", action="store_true", help="normalize existing snapshots only")
    h.set_defaults(func=cmd_harvest)
    sub.add_parser("validate", help="validate normalize/ data").set_defaults(func=cmd_validate)
    sub.add_parser("build", help="dedup + overrides -> entities").set_defaults(func=cmd_build)
    sub.add_parser("render", help="entities -> Bioschemas JSON-LD").set_defaults(func=cmd_render)
    sub.add_parser("report", help="write docs/status.md").set_defaults(func=cmd_report)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
