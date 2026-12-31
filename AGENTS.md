# AGENTS.md

BITS (Bioconductor into TeSS and Beyond): harvest Bioconductor training resources from many
sources, deduplicate them and render TeSS-ready Bioschemas JSON-LD. Code, data snapshots,
overrides and outputs are all version controlled. See [README.md](README.md) and
[CONTRIBUTING.md](CONTRIBUTING.md); the roadmap is issue #1.

## Layout

- `src/bits/harvest/`: one module per source, with `NAME`, `extract()` (network to
  `extract/<source>/`) and `normalize()` (snapshots to `normalize/observations/`).
- `src/bits/build.py` (dedup and overrides to `normalize/entities.jsonl`), `render.py`, `report.py`.
- `overrides/`: curation (merges, splits, hides, field fixes) that survives re-harvests.
- `schemas/`: observation and vendored Bioschemas JSON Schemas.
- `extract/`, `normalize/`, `render/`, `docs/status.md`: checked-in data and generated outputs.

## Checks

```sh
just sync        # once
just check       # ruff check, ruff format --check, pytest, validate data
just pipeline    # rebuild outputs from the checked-in snapshots, no network
git status       # CI fails if the rebuild differs from what is committed
```

CI (`.github/workflows/ci.yml`) runs the `check` commands and then that rebuild-and-diff, so
commit the regenerated outputs when a change affects them.

## Rules

- Raw snapshots in `extract/` are as fetched; never hand-edit them. Fix records in `overrides/`.
- `just harvest` goes to the network and rewrites snapshots; use `just normalize` to re-normalize
  from what is checked in.
- `docs/status.md` is generated (`just report`).
- American English in docs.

## Git and PRs

Work on a branch and open a PR, one issue per PR where possible. Follow
`.github/pull_request_template.md`: `Closes #N`, what changed, how it was checked.
