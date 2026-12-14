# Overrides

Hand curation, applied by `just build` after deduplication so re-harvests never
undo it. Each `*.yaml` file here is a list of operations; every operation needs a
`reason`. `id` may be an observation id (`youtube:abc`), an entity id, or any
strong key (`github:owner/repo`, `doi:10.5281/zenodo.N`).

```yaml
# link observations that strong keys missed (e.g. slides + recording)
- {op: merge, ids: ["zenodo:123", "youtube:uuhmcx9aiVM"], reason: slides and recording of the same talk}
# pull an observation out of the cluster it was linked into
- {op: split, id: "coursetsv:abc", reason: same PDF reused by two courses}
# keep it in the data but out of the output
- {op: hide, id: "zenodo:456", reason: dataset, not training}
# patch fields on the entity
- {op: set, id: "github:owner/repo", fields: {level: beginner, title: Better title}, reason: checked with author}
```

Overrides whose targets no longer exist are reported in `normalize/build-warnings.txt`.
Group them by topic in separate files (e.g. `merges.yaml`, `scope.yaml`).
