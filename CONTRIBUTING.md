# Contributing

Thanks for helping make Bioconductor training easier to find. BITS is run in
the open: design discussion happens in [issues](https://github.com/seandavi/bioc-tess-elixir-integration/issues),
starting from the roadmap in [#1](https://github.com/seandavi/bioc-tess-elixir-integration/issues/1).

## Ways to help

- **Know a source we're missing?** Open a "New source" issue: where Bioconductor
  training lives, how to read it, and roughly how much is there.
- **See a wrong or missing record?** Open an issue, or add a curation entry under
  `overrides/` in a pull request (merges, splits, hides and field fixes live
  there so re-harvests don't undo them).
- **Write a harvester.** One module in `src/bits/harvest/` with `NAME`,
  `extract()` and `normalize()`; see the module docstring.

## Development

```sh
just sync     # install (needs uv and just)
just check    # lint, tests, validate data; CI runs the same
```

- Work on a branch and open a pull request; CI must pass before merge.
- Keep pull requests to one issue where possible and reference it (`Closes #N`).
- Raw snapshots in `extract/` are as fetched; never hand-edit them.
- Use American English in docs.

## Licensing

Code is MIT licensed (see `LICENSE`). Harvested metadata in `extract/`,
`normalize/` and `render/` describes third-party resources and remains subject
to each source's terms; we link to resources rather than copying them.

By participating you agree to follow the [code of conduct](CODE_OF_CONDUCT.md).
