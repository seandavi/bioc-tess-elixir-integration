"""Validate observation records against schemas/observation.schema.json."""

import json
from collections import Counter
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator

from bits import SCHEMAS
from bits.io import read_jsonl


@cache
def validator(name: str = "observation") -> Draft202012Validator:
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text())
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def errors(record: dict, name: str = "observation") -> list[str]:
    return [
        f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
        for e in validator(name).iter_errors(record)
    ]


def validate_file(path: Path) -> list[str]:
    """All problems in a JSONL file: schema errors, duplicate ids, id/source mismatch."""
    out, ids = [], Counter()
    for n, rec in enumerate(read_jsonl(path), 1):
        ids[rec.get("id")] += 1
        out += [f"{path.name}:{n} {rec.get('id')}: {e}" for e in errors(rec)]
        src = rec.get("source", {})
        if rec.get("id") != f"{src.get('name')}:{src.get('native_id')}":
            out.append(f"{path.name}:{n} id != source.name:source.native_id")
    out += [f"{path.name}: duplicate id {i} x{c}" for i, c in ids.items() if c > 1]
    return out
