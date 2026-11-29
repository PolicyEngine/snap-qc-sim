"""Every same-site URL on the app's pages resolves to a deployed file.

policyengine.org proxies /us/snap-payment-error-simulator/* to this Vercel
app and redirects /paper/ to /paper, so a paper wrapper is served from a
URL with no trailing slash. A relative URL such as web/index.html then
resolves one level too high, to /us/snap-payment-error-simulator/web/...,
which 404s. That is how /paper lost its embedded manuscript in November
2026. This test resolves each URL a page requests, the way a browser does,
from every address the page is served at. It routes the result the way
Vercel routes this app's vercel.json and requires a file under app/public.

It covers the pages' own URLs only: the manuscripts' internal asset links
are not checked here.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "app" / "public"
BASE = "/us/snap-payment-error-simulator"
SITE = "www.policyengine.org"
PE_HOSTS = {SITE, "policyengine.org"}
VERCEL_HOST = "snap-qc-sim.vercel.app"

# Each page and the addresses it is served at. policyengine.org redirects
# a trailing slash away, so it serves pages only at slashless URLs. The
# Vercel deployment serves the paper pages with and without the slash,
# under the base path and bare, and serves the front page at the bare
# base path and at /, but 404s at the base path with a slash. A URL that
# works from only some of these addresses fails.
PAGES = {
    "index.html": [
        (SITE, BASE),
        (VERCEL_HOST, BASE),
        (VERCEL_HOST, "/"),
    ],
    "paper/index.html": [
        (SITE, f"{BASE}/paper"),
        (VERCEL_HOST, f"{BASE}/paper"),
        (VERCEL_HOST, f"{BASE}/paper/"),
        (VERCEL_HOST, "/paper"),
        (VERCEL_HOST, "/paper/"),
    ],
    "paper-migrations/index.html": [
        (SITE, f"{BASE}/paper-migrations"),
        (VERCEL_HOST, f"{BASE}/paper-migrations"),
        (VERCEL_HOST, f"{BASE}/paper-migrations/"),
        (VERCEL_HOST, "/paper-migrations"),
        (VERCEL_HOST, "/paper-migrations/"),
    ],
}
WRAPPERS = ["paper", "paper-migrations"]
SKIPPED_SCHEMES = ("#", "mailto:", "tel:", "javascript:", "data:")


class _Page(HTMLParser):
    """The URLs a browser would request, plus markup that misleads a parser.

    Browsers keep the first of two same-named attributes and the first
    <base href>, so this does too, and it records each repeat.
    """

    def __init__(self) -> None:
        super().__init__()
        self.base: str | None = None
        self.urls: list[tuple[str, str, str]] = []
        self.iframes: list[dict[str, str | None]] = []
        self.anchors: list[str] = []
        self.problems: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found: dict[str, str | None] = {}
        for name, value in attrs:
            if name in found:
                self.problems.append(f"<{tag}> repeats {name}; browsers use the first")
            found.setdefault(name, value)
        if tag == "base":
            if self.base is None and "href" in found:
                self.base = found["href"] or ""
            return
        if tag == "iframe":
            if "srcdoc" in found:
                self.problems.append("<iframe srcdoc> replaces the src document")
            self.iframes.append(found)
        if tag == "a" and found.get("href"):
            self.anchors.append(found["href"] or "")
        for name in ("href", "src", "poster"):
            if found.get(name) is not None:
                self.urls.append((tag, name, found[name] or ""))
        if tag == "object" and found.get("data"):
            self.urls.append((tag, "data", found["data"] or ""))
        for name in ("srcset", "imagesrcset"):
            for candidate in (found.get(name) or "").split(","):
                if candidate.split():
                    self.urls.append((tag, name, candidate.split()[0]))

    handle_startendtag = handle_starttag


def _parse(page: str) -> _Page:
    parsed = _Page()
    parsed.feed((PUBLIC / page).read_text())
    return parsed


_SEGMENT = r"[A-Za-z0-9._~-]+"


def _rewrite_pattern(source: str) -> re.Pattern[str]:
    """Translate a vercel.json source the way Vercel compiles it.

    Vercel compiles sources with path-to-regexp 6, strict and case
    sensitive. This file uses literal paths, some ending in a slash, and
    literal paths ending in "/:name*". A literal path matches only itself,
    slash included. "/:name*" matches nothing or one or more non-empty
    segments, and never a trailing slash, so /paper/:rest* matches /paper
    and /paper/web/index.pdf but not /paper/ or /paper-migrations.
    """
    match = re.fullmatch(rf"((?:/{_SEGMENT})*/?)(?:(?<!/)/:(\w+)\*)?", source)
    assert match, f"vercel.json source {source!r} uses syntax this test does not model"
    prefix, name = match.groups()
    regex = re.escape(prefix)
    if name:
        regex += rf"(?:/(?P<{name}>[^/#?]+(?:/[^/#?]+)*))?"
    return re.compile(regex)


REWRITES = [
    (_rewrite_pattern(rule["source"]), rule["destination"])
    for rule in json.loads((PUBLIC / "vercel.json").read_text())["rewrites"]
]


def _substitute(destination: str, groups: dict[str, str | None]) -> str:
    return re.sub(r":(\w+)\*", lambda m: groups.get(m.group(1)) or "", destination)


def _children(directory: Path) -> set[str]:
    return (
        {child.name for child in directory.iterdir()} if directory.is_dir() else set()
    )


def _file_at(path: str) -> Path | None:
    """The static file Vercel serves at a path, or None.

    Case sensitive, as on Vercel, even on a case-insensitive disk. Vercel
    serves a file at its path with or without one trailing slash, and a
    directory's index.html at the directory with or without one.
    """
    node = PUBLIC
    for part in unquote(path).split("/"):
        if not part:
            continue
        if part not in _children(node):
            return None
        node = node / part
    if node.is_file():
        return node
    if "index.html" in _children(node):
        return node / "index.html"
    return None


def _served_file(host: str, path: str) -> Path | None:
    """The app/public file a request returns, or None for a 404 or another app.

    policyengine.org redirects a trailing slash away, then forwards only
    the app's base path, unchanged, to the Vercel deployment. Vercel
    redirects repeated slashes to one, then serves a static file if one
    matches. Otherwise it runs the rewrites in file order. Each rewrite
    is a "check" route: Vercel serves the destination if it is a file and
    otherwise carries the rewritten path on to the later rewrites.
    """
    host = host.lower()
    if host in PE_HOSTS:
        path = path.rstrip("/") or "/"
        if path != BASE and not path.startswith(f"{BASE}/"):
            return None
    elif host != VERCEL_HOST:
        return None
    path = re.sub(r"/{2,}", "/", path)
    if (found := _file_at(path)) is not None:
        return found
    for pattern, destination in REWRITES:
        match = pattern.fullmatch(path)
        if match:
            path = _substitute(destination, match.groupdict())
            if (found := _file_at(path)) is not None:
                return found
    return None


def _resolve(page: _Page, host: str, page_path: str, url: str) -> tuple[str, str, str]:
    document = f"https://{host}{page_path}"
    if page.base is not None:
        document = urljoin(document, page.base)
    parts = urlsplit(urljoin(document, url))
    return parts.scheme, (parts.hostname or "").lower(), parts.path


def _app_request(url: str, scheme: str, host: str, path: str) -> bool | None:
    """True if the URL is a request into the app, None if it leaves the app.

    A relative URL always counts, wherever it lands. An absolute URL
    counts when it names the Vercel host or the base path on
    policyengine.org; links to the rest of policyengine.org do not.
    """
    if url.startswith(SKIPPED_SCHEMES):
        return None
    raw = urlsplit(url)
    if not raw.scheme and not raw.netloc:
        return True
    if host == VERCEL_HOST:
        return True
    if host in PE_HOSTS and (path == BASE or path.startswith(f"{BASE}/")):
        return True
    return None


CASES = [
    pytest.param(page, host, page_path, id=f"{page}@{host}{page_path}")
    for page, addresses in PAGES.items()
    for host, page_path in addresses
]


@pytest.mark.parametrize(("page", "host", "page_path"), CASES)
def test_every_same_site_url_resolves_to_a_deployed_file(
    page: str, host: str, page_path: str
) -> None:
    parsed = _parse(page)
    assert _served_file(host, page_path) == PUBLIC / page, "page address"
    checked = 0
    broken = []
    for tag, attr, url in parsed.urls:
        scheme, netloc, path = _resolve(parsed, host, page_path, url)
        if not _app_request(url, scheme, netloc, path):
            continue
        checked += 1
        if scheme != "https" or _served_file(netloc, path) is None:
            broken.append(f"<{tag} {attr}={url!r}> -> {scheme}://{netloc}{path}")
    assert checked, "no same-site URLs found"
    assert not broken, "\n".join(broken)


@pytest.mark.parametrize("page", list(PAGES))
def test_pages_hold_no_markup_that_hides_a_url(page: str) -> None:
    # A repeated attribute or base, or an iframe srcdoc, makes the browser
    # use a different URL from the one a parser would check.
    parsed = _parse(page)
    assert not parsed.problems, parsed.problems


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_wrapper_iframe_serves_its_own_manuscript(wrapper: str) -> None:
    parsed = _parse(f"{wrapper}/index.html")
    assert len(parsed.iframes) == 1, "exactly one iframe"
    (frame,) = parsed.iframes
    assert "srcdoc" not in frame, "the iframe loads its src document"
    src = frame.get("src")
    assert src, "the iframe loads through src"
    assert urlsplit(src).query.startswith("v="), "the iframe URL carries a cache key"
    for host, page_path in PAGES[f"{wrapper}/index.html"]:
        _, netloc, path = _resolve(parsed, host, page_path, src)
        assert _served_file(netloc, path) == PUBLIC / wrapper / "web" / "index.html", (
            host,
            page_path,
        )


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_wrapper_pdf_link_serves_its_own_pdf(wrapper: str) -> None:
    parsed = _parse(f"{wrapper}/index.html")
    pdfs = [href for href in parsed.anchors if urlsplit(href).path.endswith(".pdf")]
    assert len(pdfs) == 1, pdfs
    for host, page_path in PAGES[f"{wrapper}/index.html"]:
        _, netloc, path = _resolve(parsed, host, page_path, pdfs[0])
        assert _served_file(netloc, path) == PUBLIC / wrapper / "web" / "index.pdf", (
            host,
            page_path,
        )


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_wrapper_urls_are_base_path_absolute(wrapper: str) -> None:
    # The wrappers carry no <base>, so a relative URL depends on the
    # trailing slash; URLs that start with the base path work everywhere.
    parsed = _parse(f"{wrapper}/index.html")
    assert parsed.base is None
    relative = [
        url
        for _, _, url in parsed.urls
        if not url.startswith(SKIPPED_SCHEMES)
        and not urlsplit(url).netloc
        and url != BASE
        and not url.startswith(f"{BASE}/")
    ]
    assert not relative, relative


@pytest.mark.parametrize(
    ("host", "path", "served"),
    [
        # Live probes, 2026-11-29 (the PR's saved evidence).
        (SITE, f"{BASE}/web/index.html", None),
        (SITE, "/us/tokens.css", None),
        (SITE, f"{BASE}/", "index.html"),
        (SITE, f"{BASE}/paper/index.pdf", "paper/web/index.pdf"),
        (VERCEL_HOST, f"{BASE}/web/index.html", None),
        (VERCEL_HOST, f"{BASE}/", None),
        (VERCEL_HOST, f"{BASE}/tokens.css/", None),
        (VERCEL_HOST, f"{BASE}/TOKENS.css", None),
        (VERCEL_HOST, "/TOKENS.css", None),
        (VERCEL_HOST, "/tokens.css/", "tokens.css"),
        (VERCEL_HOST, f"{BASE}/paper/index.pdf", "paper/web/index.pdf"),
        (VERCEL_HOST, "/paper/index.pdf", "paper/web/index.pdf"),
        (VERCEL_HOST, f"{BASE}//tokens.css", "tokens.css"),
        (VERCEL_HOST, "/web/index.html", None),
        ("example.invalid", "/tokens.css", None),
    ],
)
def test_router_matches_live_routing(host: str, path: str, served: str | None) -> None:
    assert _served_file(host, path) == (PUBLIC / served if served else None)


def test_resolver_rejects_the_relative_urls_that_broke_paper() -> None:
    # The pre-fix wrapper: a relative iframe from the slashless address
    # lands outside the paper directory, and a ../ stylesheet lands
    # outside the app.
    page = _Page()
    _, host, frame = _resolve(page, SITE, f"{BASE}/paper", "web/index.html?v=r1")
    assert frame == f"{BASE}/web/index.html"
    assert _served_file(host, frame) is None
    _, host, css = _resolve(page, SITE, f"{BASE}/paper", "../tokens.css")
    assert css == "/us/tokens.css"
    assert _app_request("../tokens.css", "https", host, css)
    assert _served_file(host, css) is None
    pattern = _rewrite_pattern(f"{BASE}/paper/:rest*")
    assert pattern.fullmatch(f"{BASE}/paper-migrations") is None
    assert pattern.fullmatch(f"{BASE}/paper/") is None
