#!/usr/bin/env python3
"""Draw the docs diagrams as SVG. Stdlib only.

    python3 docs/figures/make_figures.py   # writes docs/figures/*-{light,dark}.svg

Each figure comes in a light and a dark variant (transparent background) so the
README can pick one with <picture> and prefers-color-scheme.

Color roles: violet = data (snapshots, JSONL), green = our code steps,
blue = outputs and consumers, amber = external sources, coral = human curation.
"""

from html import escape
from pathlib import Path

OUT = Path(__file__).parent
SANS = "Inter, 'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "'JetBrains Mono', Menlo, Consolas, 'DejaVu Sans Mono', monospace"

THEMES = {
    "dark": dict(
        text="#e8eef6",
        muted="#a9b8ca",
        bg="#0b1522",
        blue="#4aa8e8",
        green="#9fd05a",
        amber="#f2b441",
        coral="#ff7a66",
        violet="#b49cff",
    ),
    "light": dict(
        text="#14202e",
        muted="#4a5a6e",
        bg="#ffffff",
        blue="#1f6fb2",
        green="#3f7f16",
        amber="#a86a00",
        coral="#c23b2a",
        violet="#6a4fc7",
    ),
}


class Fig:
    def __init__(self, theme: str):
        self.t = THEMES[theme]
        self.body: list[str] = []

    def text(self, x, y, s, size=16, color="text", weight=400, anchor="start", mono=False):
        fam = MONO if mono else SANS
        self.body.append(
            f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" '
            f'fill="{self.t[color]}" font-weight="{weight}" text-anchor="{anchor}">'
            f"{escape(s)}</text>\n"
        )

    def box(self, x, y, w, h, title, lines=(), color="green", dashed=False):
        c = self.t[color]
        dash = ' stroke-dasharray="7 6"' if dashed else ""
        self.body.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{c}" '
            f'fill-opacity="0.13" stroke="{c}" stroke-width="2"{dash}/>\n'
        )
        self.text(x + w / 2, y + 26, title, 17, "text", 650, "middle")
        for i, ln in enumerate(lines):
            self.text(x + w / 2, y + 50 + i * 20, ln, 13, "muted", 400, "middle", mono=True)

    def arrow(self, pts, color="muted", label=None, dashed=False):
        c = self.t[color]
        d = "M" + " L".join(f"{a},{b}" for a, b in pts)
        dash = ' stroke-dasharray="7 6"' if dashed else ""
        self.body.append(
            f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2.2"{dash} '
            f'marker-end="url(#ah-{color})"/>\n'
        )
        if label:
            (x1, y1), (x2, y2) = pts[0], pts[-1]
            if x1 == x2:  # vertical: label beside the line
                self.text(x1 + 8, (y1 + y2) / 2 + 4, label, 12, "muted", 400, "start", True)
            else:
                self.text((x1 + x2) / 2, (y1 + y2) / 2 - 8, label, 12, "muted", 400, "middle", True)

    def legend(self, x, y, items):
        for i, (color, label) in enumerate(items):
            c = self.t[color]
            yy = y + i * 22
            self.body.append(
                f'<rect x="{x}" y="{yy - 11}" width="14" height="14" rx="3" fill="{c}" '
                f'fill-opacity="0.13" stroke="{c}" stroke-width="2"/>\n'
            )
            self.text(x + 22, yy, label, 13, "muted")

    def svg(self, w, h, title):
        markers = "".join(
            f'<marker id="ah-{n}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
            f'fill="{self.t[n]}"/></marker>'
            for n in ("muted", "blue", "green", "amber", "coral", "violet")
        )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" '
            f'height="{h}" role="img" aria-label="{escape(title)}">\n'
            f"<title>{escape(title)}</title>\n<defs>{markers}</defs>\n"
            + "".join(self.body)
            + "</svg>\n"
        )


def pipeline(theme: str) -> str:
    f = Fig(theme)
    sources = [
        "bioconductor.org",
        "YouTube",
        "Zenodo",
        "Orchestra",
        "conference sites",
        "GitHub",
        "books, workflows",
        "training site",
        "Glittr",
        "TeSS (baseline)",
    ]
    f.text(20, 30, "SOURCES", 13, "amber", 700, mono=True)
    for i, s in enumerate(sources):
        y = 45 + i * 38
        f.box(20, y, 170, 30, "", color="amber")
        f.text(105, y + 20, s, 13, "text", 500, "middle")
        f.arrow([(190, y + 15), (250, 230)], "amber")

    f.box(255, 170, 170, 120, "extract", ["harvest/<source>", "extract()", "network only"], "green")
    f.box(255, 330, 170, 70, "extract/", ["raw snapshots"], "violet")
    f.arrow([(340, 290), (340, 328)], "violet")

    f.box(470, 170, 170, 120, "normalize", ["normalize()", "no network", "schema-checked"], "green")
    f.arrow([(425, 230), (468, 230)], "muted")
    f.box(470, 330, 170, 70, "observations/", ["<source>.jsonl"], "violet")
    f.arrow([(555, 290), (555, 328)], "violet")

    f.box(685, 170, 170, 120, "build", ["dedup by strong", "keys + merge", "fields"], "green")
    f.arrow([(640, 230), (683, 230)], "muted")
    f.box(685, 30, 170, 90, "overrides/", ["merge split", "hide set"], "coral", dashed=True)
    f.arrow([(770, 120), (770, 168)], "coral")
    f.box(685, 330, 170, 70, "entities.jsonl", ["+ crosswalk"], "violet")
    f.arrow([(770, 290), (770, 328)], "violet")

    f.box(900, 170, 170, 120, "render", ["Bioschemas", "JSON-LD", "profile-validated"], "green")
    f.arrow([(855, 230), (898, 230)], "muted")
    f.box(900, 330, 170, 82, "render/", ["materials.jsonld", "courses.jsonld"], "blue")
    f.arrow([(985, 290), (985, 328)], "blue")

    f.box(1120, 330, 150, 70, "TeSS", ["Bioschemas", "ingestor"], "blue")
    f.arrow([(1070, 365), (1118, 365)], "blue")
    f.box(1120, 440, 150, 60, "other uses", ["website, search"], "blue", dashed=True)
    f.arrow([(1070, 380), (1118, 465)], "blue", dashed=True)

    f.legend(
        255,
        450,
        [
            ("amber", "external source"),
            ("green", "pipeline step (bits CLI)"),
            ("violet", "version-controlled data"),
            ("coral", "human curation"),
            ("blue", "product and consumers"),
        ],
    )
    return f.svg(1290, 560, "BITS pipeline: sources to TeSS")


def relations(theme: str) -> str:
    f = Fig(theme)
    f.box(40, 20, 220, 85, "conference", ["kind event", "event:bioc2024"], "amber")
    f.box(40, 200, 220, 70, "workshop", ["github:owner/repo"], "green")
    f.box(40, 370, 220, 70, "recording", ["youtube:<id>"], "green")
    f.box(380, 30, 220, 70, "playlist / collection", ["kind collection"], "violet")
    f.box(400, 200, 200, 70, "other listing", ["orchestra:, conf:"], "green", True)
    f.box(380, 370, 220, 70, "Zenodo snapshot", ["doi:10.5281/..."], "green")
    f.box(720, 30, 220, 70, "course", ["kind course"], "blue")
    f.box(720, 200, 220, 70, "course run", ["kind course-run"], "blue")

    f.arrow([(150, 200), (150, 107)], "muted", "part-of")
    f.arrow([(150, 370), (150, 272)], "muted", "recorded-at")
    f.arrow([(262, 385), (378, 85)], "muted")
    f.text(345, 175, "part-of", 12, "muted", mono=True)
    f.arrow([(262, 225), (398, 225)], "coral")
    f.text(330, 215, "same key", 12, "coral", mono=True)
    f.arrow([(262, 255), (378, 390)], "muted")
    f.text(340, 345, "archived-as", 12, "muted", mono=True)
    f.arrow([(830, 200), (830, 102)], "muted", "run-of")
    f.text(720, 330, "Also: based-on (lesson derived", 13, "muted")
    f.text(720, 350, "from a workshop), same-as.", 13, "muted")

    f.legend(
        40,
        480,
        [
            ("green", "material entity"),
            ("amber", "event entity"),
            ("violet", "collection entity"),
            ("blue", "course entities"),
            ("coral", "shared strong key: merged into one entity"),
        ],
    )
    f.text(420, 485, "Edges are relations[] in observations; targets are keys", 13, "muted")
    f.text(420, 505, "(github:, youtube:, doi:, url:, event:) resolved after dedup.", 13, "muted")
    return f.svg(980, 590, "BITS relationship model")


if __name__ == "__main__":
    for name, fn in (("pipeline", pipeline), ("relations", relations)):
        for theme in THEMES:
            (OUT / f"{name}-{theme}.svg").write_text(fn(theme))
            print(f"wrote {name}-{theme}.svg")
