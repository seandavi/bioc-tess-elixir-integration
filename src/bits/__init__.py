"""BITS: Bioconductor into TeSS and Beyond."""

from pathlib import Path

# Repo root: data dirs (extract/, normalize/, overrides/, render/) live next to src/.
ROOT = Path(__file__).resolve().parents[2]
EXTRACT = ROOT / "extract"
NORMALIZE = ROOT / "normalize"
OBSERVATIONS = NORMALIZE / "observations"
OVERRIDES = ROOT / "overrides"
RENDER = ROOT / "render"
SCHEMAS = ROOT / "schemas"
