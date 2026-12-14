# Orchestra workshop templates

Canonical, git-managed **workshop templates** for the
[Orchestra platform](https://github.com/orchestraplatform/orchestraplatform)
(ADR-0007). Each `*.yaml` file in this repo is one workshop the platform offers
in its catalog. A running Orchestra instance fetches this repo over its
configured template source and loads the templates into its in-memory registry.

> This repo is both the **default catalog** the platform fetches *and* a GitHub
> **template repository** — click **“Use this template”** to scaffold your own
> catalog (you inherit the validation workflow and layout below). The `jupyter`
> and `rstudio` templates here double as worked examples; edit or delete them.

## Adding or changing a template

1. Copy an existing file (e.g. `rstudio.yaml`) to `<slug>.yaml`.
2. Edit the fields. Your editor validates against `template.schema.json` via the
   `# yaml-language-server: $schema=` directive on the first line.
3. Open a PR. CI validates every file against the schema and checks the schema
   is in sync with the pinned platform version.
4. A maintainer (see `CODEOWNERS`) reviews and merges. The running platform
   picks the change up on its next refresh (or an admin reload).

To retire a template without deleting its file, set `enabled: false`.

Convention: the filename stem must equal the template `slug` (`<slug>.yaml`).

## Validation

CI runs the platform's own validator, installed from the platform repo and
**pinned** via `PLATFORM_REF` in [`.github/workflows/validate.yml`](.github/workflows/validate.yml):

```sh
pip install "git+https://github.com/orchestraplatform/orchestraplatform.git@<ref>#subdirectory=template-tools"
orchestra-validate-templates .
```

Run that locally to validate before pushing. `template.schema.json` is generated
from the same validator (`orchestra-validate-templates --print-schema`) and
exists only so editors can validate as you type — CI fails if it drifts from the
pinned platform.

### Pinning

`PLATFORM_REF` should point at a **published platform release tag** in
production, so the schema you validate against matches the platform that will
fetch these templates. It tracks `main` while bootstrapping.

## Review gate / branch protection

Because the platform fetches a **mutable branch**, branch protection is what
keeps “merged = reviewed” true. Protect `main`:

- Require a pull request before merging (≥1 approval).
- Require the `validate` status check to pass.
- Block force pushes and deletions.
