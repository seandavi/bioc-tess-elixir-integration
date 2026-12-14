"""Harvesters: one module per source, discovered automatically.

A harvester module defines:

    NAME: str                          # source name; also the observation id prefix
    def extract() -> None              # fetch raw data, write with bits.io.write_snapshot
    def normalize() -> Iterable[dict]  # read snapshots only (no network), yield observations

Adding a source = adding a module here; nothing else to register.
"""

import importlib
import pkgutil
from types import ModuleType


def discover() -> dict[str, ModuleType]:
    mods = {}
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("_"):
            continue
        m = importlib.import_module(f"{__name__}.{info.name}")
        mods[m.NAME] = m
    return dict(sorted(mods.items()))
