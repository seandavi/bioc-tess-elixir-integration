"""bits command line: harvest, validate."""

import argparse
import sys

from bits import OBSERVATIONS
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="bits")
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("harvest", help="extract + normalize sources")
    h.add_argument("sources", nargs="*")
    h.add_argument("--no-fetch", action="store_true", help="normalize existing snapshots only")
    h.set_defaults(func=cmd_harvest)
    sub.add_parser("validate", help="validate normalize/ data").set_defaults(func=cmd_validate)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
