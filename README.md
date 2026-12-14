# bioc-tess-elixir-integration

Work for BITS (Bioconductor into TeSS and Beyond): harvest Bioconductor training
resources from many sources, deduplicate them, and render TeSS-ready Bioschemas
metadata. Everything (code, data snapshots, overrides, outputs) is version
controlled here.

```
extract/    raw per-source snapshots, as fetched
normalize/  entity model (JSON Lines) + ID crosswalk
overrides/  human curation, applied after normalize
render/     Bioschemas JSON-LD for TeSS
```

## Running

Needs [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/).

```sh
just sync              # install
just harvest           # fetch + normalize every source (or: just harvest youtube zenodo)
just normalize         # re-normalize from checked-in snapshots, no network
just check             # lint, tests, validate data
```

Observations follow [`schemas/observation.schema.json`](schemas/observation.schema.json).
Each source is one module in [`src/bits/harvest/`](src/bits/harvest/__init__.py)
with `extract()` (network → `extract/<source>/`) and `normalize()` (snapshots →
`normalize/observations/<source>.jsonl`).

## Links

- Kick-off meeting doc (agenda, notes, workflow planning table): https://docs.google.com/document/d/1ImUAK7o8GzrU3YVix7ofQSEDB33d7ujWai_9H2EK0_E/edit?usp=sharing
- Design and roadmap: [#1](https://github.com/seandavi/bioc-tess-elixir-integration/issues/1)
- Bioconductor TeSS space: https://bioconductor.tesshub.org
- Bioschemas profiles: [TrainingMaterial](https://bioschemas.org/profiles/TrainingMaterial/1.0-RELEASE), [Course](https://bioschemas.org/profiles/Course/1.0-RELEASE), [CourseInstance](https://bioschemas.org/profiles/CourseInstance/1.0-RELEASE)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). This project follows the
[Bioconductor Code of Conduct](CODE_OF_CONDUCT.md).

## License and funding

Code is [MIT licensed](LICENSE). Harvested metadata remains subject to each
source's terms. Funded by NCI U24CA289073 (ITCR Bioconductor).
