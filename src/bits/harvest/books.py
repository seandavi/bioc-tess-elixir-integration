"""Bioconductor books (#13): BiocBook packages and external books.

Sources: https://bioconductor.org/books/release/ (the BiocBooks, with description,
authors and license), https://bioconductor.org/help/bioconductor-books/ (adds the
external books) and each BiocBook's own page (repo, thumbnail, chapters). Chapters
become `lesson` observations that are `part-of` their book.
"""

import html
import re
from urllib.parse import urljoin

import httpx

from bits.http import get
from bits.io import read_snapshot, rel, snapshot_path, write_snapshot

NAME = "books"
INDEX_URL = "https://bioconductor.org/books/release/"
HELP_URL = "https://bioconductor.org/help/bioconductor-books/"
# Book pages that are not teaching content.
_SKIP_CHAPTERS = {"index", "bibliography", "references", "contributors", "book-contents"}
OSCA_TITLE = "Orchestrating Single-Cell Analysis with Bioconductor"
_SUBBOOK = re.compile(r"bioconductor\.org/books/[\d.]+/(OSCA\.\w+)")
_BOOKDOWN_CHAPTER = re.compile(r'<li class="chapter"[^>]*><a href="([^"#]+)">(.*?)</a>', re.S)
_QUARTO_CHAPTER = re.compile(
    r'<a href="([^"#]+)" class="sidebar-item-text sidebar-link[^"]*">(.*?)</a>', re.S
)


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def _no_svg(fragment: str) -> str:
    return re.sub(r"<svg.*?</svg>", "", fragment, flags=re.S)


def _index_entries(page: str) -> list[dict]:
    """Books on the release index: name, title, description, authors, license."""
    nav = page[page.index("learn-nav") :]
    out = []
    for m in re.finditer(
        r'<a href="([^"/:]+)" class="text-large">(.*?)</a>\s*<p>(.*?)</p>\s*<p>(.*?)</p>',
        nav,
        re.S,
    ):
        name, title, desc, meta = m.groups()
        fields = {
            _text(k).rstrip(":"): _text(v)
            for k, v in re.findall(r"<strong>(.*?)</strong>(.*?)(?:<br>|$)", meta, re.S)
        }
        out.append(
            {
                "name": name,
                "title": _text(_no_svg(title)),
                "description": _text(desc),
                "authors": fields.get("Author") or fields.get("Authors", ""),
                "maintainer": re.sub(r"\s*<.*", "", fields.get("Maintainer", "")),
                "license": fields.get("License", ""),
            }
        )
    return out


def _help_links(page: str) -> list[dict]:
    """Title and href of every book on the help page."""
    nav = page[page.index('<nav class="learn-nav">') :]
    nav = nav[: nav.index("</nav>")]
    return [
        {"href": h, "title": _text(_no_svg(t))}
        for h, t in re.findall(r'<a href="([^"]+)" class="text-large">(.*?)</a>', nav, re.S)
    ]


def _chapters(page: str) -> list[dict]:
    """One entry per distinct page in a bookdown or Quarto book's sidebar."""
    if "quarto-" in page[:3000]:
        raw = [
            (h, re.sub(r'<span class="chapter-number">.*?</span>', "", t))
            for h, t in _QUARTO_CHAPTER.findall(page)
        ]
    else:
        raw = [
            (h, re.sub(r"<b>\s*[\dA-Z.]+\s*</b>", "", t))
            for h, t in _BOOKDOWN_CHAPTER.findall(page)
        ]
    seen, out = set(), []
    for href, title in raw:
        href = re.sub(r"^\./", "", href)
        stem = re.sub(r"\.html$", "", href)
        if href.startswith(("http", "/")) or stem.split("/")[-1] in _SKIP_CHAPTERS or stem in seen:
            continue
        seen.add(stem)
        if text := _text(title):
            out.append({"href": href, "title": text})
    return out


def extract() -> None:
    index = get(INDEX_URL).text
    write_snapshot(NAME, "books-index.html", index)
    write_snapshot(NAME, "help-books.html", get(HELP_URL).text)
    names = [e["name"] for e in _index_entries(index)]
    for name in names:
        write_snapshot(NAME, f"book-{name}.html", get(f"{INDEX_URL}{name}/").text)
    contents = get(f"{INDEX_URL}OSCA/book-contents.html").text
    write_snapshot(NAME, "book-contents-OSCA.html", contents)
    status = {}
    for pkg in names + sorted(set(_SUBBOOK.findall(contents))):  # is the book a package?
        try:
            get(f"https://bioconductor.org/packages/{pkg}")
            status[pkg] = True
        except httpx.HTTPStatusError:
            status[pkg] = False
    write_snapshot(NAME, "package-pages.json", status)


def _slug(url: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"^https?://(www\.)?", "", url.lower())).strip("-")


def _obs(native_id: str, title: str, url: str, snapshot: str, **kw) -> dict:
    return {
        "id": f"{NAME}:{native_id}",
        "source": {"name": NAME, "native_id": native_id, "snapshot": snapshot},
        "kind": kw.pop("kind", "book"),
        "title": title,
        "url": url,
        "keywords": [],
        **{k: v for k, v in kw.items() if v not in ("", [], {}, None)},
    }


def normalize():
    index = read_snapshot(NAME, "books-index.html", as_json=False)
    release = (re.search(r"Bioconductor ([\d.]+) Books", index) or [None, None])[1]
    is_package = read_snapshot(NAME, "package-pages.json")
    seen = set()
    for e in _index_entries(index):
        name = e["name"]
        seen.add(name)
        url = f"{INDEX_URL}{name}/"
        book_snap = snapshot_path(NAME, f"book-{name}.html")
        page = book_snap.read_text()
        repo = (re.search(r'name="github-repo" content="([^"]+)"', page) or [None, ""])[1]
        thumb = (re.search(r'property="og:image" content="(https?://[^"]+)"', page) or [None, ""])[
            1
        ]
        yield _obs(
            name,
            e["title"],
            url,
            rel(book_snap),
            description=e["description"],
            people=[
                {"name": a.strip(), "role": "author"} for a in e["authors"].split(",") if a.strip()
            ],
            license=e["license"],
            thumbnail=thumb,
            ids={
                **({"package": name} if is_package.get(name) else {}),
                **({"github": repo.lower()} if repo else {}),
            },
            urls=[f"https://github.com/{repo}"] if repo else [],
            extra={"bioconductor_release": release, "maintainer": e["maintainer"]},
        )
        for ch in _chapters(page):
            yield _obs(
                f"{name}/{re.sub(r'\.html$', '', ch['href'])}",
                ch["title"],
                urljoin(url, ch["href"]),
                rel(book_snap),
                kind="lesson",
                relations=[{"type": "part-of", "target": f"{NAME}:{name}"}],
            )
    contents_snap = rel(snapshot_path(NAME, "book-contents-OSCA.html"))
    contents = read_snapshot(NAME, "book-contents-OSCA.html", as_json=False)
    for sub in sorted(set(_SUBBOOK.findall(contents))):
        found = re.search(rf'books/[\d.]+/{re.escape(sub)}">(.*?)</a>', contents)
        yield _obs(
            sub,
            f"{OSCA_TITLE}: {_text(found[1] if found else sub)}",
            f"{INDEX_URL}{sub}/",
            contents_snap,
            ids={"package": sub} if is_package.get(sub) else {},
            relations=[{"type": "part-of", "target": f"{NAME}:OSCA"}],
        )
    # External books, and Bioconductor ones the release index does not list.
    help_snap = rel(snapshot_path(NAME, "help-books.html"))
    for link in _help_links(read_snapshot(NAME, "help-books.html", as_json=False)):
        href = link["href"]
        local = re.match(r"^/books/(?:release/)?([^/]+)/?$", href)
        if local and local[1] not in seen:
            seen.add(local[1])
            yield _obs(local[1], link["title"], f"{INDEX_URL}{local[1]}/", help_snap)
        elif href.startswith("http"):
            yield _obs(_slug(href), link["title"], href, help_snap)
