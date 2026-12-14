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

# validate checked-in data against schemas
validate:
    uv run bits validate

check: lint test validate
