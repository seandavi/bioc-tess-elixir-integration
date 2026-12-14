# list recipes
default:
    @just --list

sync:
    uv sync

lint:
    uv run ruff check .
    uv run ruff format --check .

fmt:
    uv run ruff check --fix .
    uv run ruff format .

test:
    uv run pytest -q

# fetch raw snapshots and normalize (all sources, or name some)
harvest *sources:
    uv run bits harvest {{sources}}

# re-normalize from existing snapshots without fetching
normalize *sources:
    uv run bits harvest --no-fetch {{sources}}

# dedup observations + apply overrides -> normalize/entities.jsonl
build:
    uv run bits build

# entities -> Bioschemas JSON-LD in render/
render:
    uv run bits render

# record counts per stage -> docs/status.md
report:
    uv run bits report

# whole pipeline from checked-in snapshots (no network)
pipeline: normalize build render report

# refresh vendored Bioschemas profile JSON Schemas (pin = latest master commit)
vendor-bioschemas:
    #!/usr/bin/env bash
    set -euo pipefail
    sha=$(gh api repos/BioSchemas/specifications/commits/master --jq .sha)
    for p in TrainingMaterial Course CourseInstance; do
      curl -sfL "https://raw.githubusercontent.com/BioSchemas/specifications/$sha/$p/jsonld/${p}_v1.0-RELEASE.json" \
        | jq --arg sha "$sha" --arg p "$p" '.["@graph"][] | select(.["$validation"]) | .["$validation"]
            + {"$comment": ("Vendored from BioSchemas/specifications@" + $sha + " " + $p + "/jsonld/" + $p + "_v1.0-RELEASE.json ($validation). Refresh with just vendor-bioschemas.")}' \
        > "schemas/bioschemas/${p}_1.0-RELEASE.json"
    done

# validate checked-in data against schemas
validate:
    uv run bits validate

check: lint test validate
