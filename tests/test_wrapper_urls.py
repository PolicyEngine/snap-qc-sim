"""Every same-site URL on the app's pages resolves to a deployed file.

policyengine.org proxies /us/snap-payment-error-simulator/* to this Vercel
app and redirects /paper/ to /paper, so a paper wrapper is served from a
URL with no trailing slash. A relative URL such as web/index.html then
resolves one level too high, to /us/snap-payment-error-simulator/web/...,
which 404s. That is how /paper lost its embedded manuscript in November
2026. This test resolves each href and src, the way a browser does, from
every address a page is served at. It maps the resulting path through
vercel.json the way Vercel routes it and requires a file under app/public.

It covers the pages' own URLs only: the manuscripts' internal asset links
are not checked here.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "app" / "public"
BASE = "/us/snap-payment-error-simulator"
SITE = "www.policyengine.org"
VERCEL_HOST = "snap-qc-sim.vercel.app"

# Each page and the addresses it is served at. On policyengine.org, the
# slashless form is the one a visitor lands on. The trailing-slash forms
# and the bare Vercel paths are included so that a URL working at only
# one of them still fails.
PAGES = {
    "index.html": [
        (SITE, BASE),
        (SITE, f"{BASE}/"),
        (VERCEL_HOST, "/"),
    ],
    "paper/index.html": [
        (SITE, f"{BASE}/paper"),
        (SITE, f"{BASE}/paper/"),
        (VERCEL_HOST, "/paper"),
        (VERCEL_HOST, "/paper/"),
    ],
    "paper-migrations/index.html": [
        (SITE, f"{BASE}/paper-migrations"),
        (SITE, f"{BASE}/paper-migrations/"),
        (VERCEL_HOST, "/paper-migrations"),
        (VERCEL_HOST, "/paper-migrations/"),
    ],
}
WRAPPERS = ["paper", "paper-migrations"]


class _Page(HTMLParser):
    """Collect <base href>, every href/src and the iframes, skipping comments."""

    def __init__(self) -> None:
        super().__init__()
        self.base: str | None = None
        self.urls: list[tuple[str, str, str]] = []
        self.iframes: list[dict[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = dict(attrs)
        if tag == "base" and found.get("href"):
            self.base = found["href"]
            return
        if tag == "iframe":
            self.iframes.append(found)
        for name in ("href", "src"):
            value = found.get(name)
            if value is not None:
                self.urls.append((tag, name, value))

    handle_startendtag = handle_starttag


def _parse(page: str) -> _Page:
    parsed = _Page()
    parsed.feed((PUBLIC / page).read_text())
    return parsed


def _rewrite_pattern(source: str) -> re.Pattern[str]:
    # vercel.json uses exact paths and trailing "/:name*" segments. A
    # trailing "/:name*" matches the bare prefix or any path below it, on
    # a segment boundary, so /paper/:rest* never matches /paper-migrations.
    regex = ""
    for part in re.split(r"(/:\w+\*)", source):
        name = re.fullmatch(r"/:(\w+)\*", part)
        regex += f"(?:/(?P<{name.group(1)}>.*))?" if name else re.escape(part)
    return re.compile(regex + r"\Z")


REWRITES = [
    (_rewrite_pattern(rule["source"]), rule["destination"])
    for rule in json.loads((PUBLIC / "vercel.json").read_text())["rewrites"]
]


def _file_at(path: str) -> Path | None:
    target = PUBLIC / path.lstrip("/")
    if target.is_file():
        return target
    if target.is_dir() and (target / "index.html").is_file():
        return target / "index.html"
    return None


def _served_file(host: str, path: str) -> Path | None:
    """The app/public file Vercel serves for a request path, or None.

    policyengine.org forwards only the app's base path. Vercel serves a
    static file before it applies rewrites, then takes the first rewrite
    that matches, in file order. For the paths these pages use, the two
    orders give the same answer.
    """
    if host == SITE and path != BASE and not path.startswith(f"{BASE}/"):
        return None
    if (found := _file_at(path)) is not None:
        return found
    for pattern, destination in REWRITES:
        match = pattern.match(path)
        if match:
            return _file_at(_substitute(destination, match.groupdict()))
    return None


def _substitute(destination: str, groups: dict[str, str | None]) -> str:
    return re.sub(r":(\w+)\*", lambda m: groups.get(m.group(1)) or "", destination)


def _resolve(page: _Page, host: str, page_path: str, url: str) -> tuple[str, str]:
    document = f"https://{host}{page_path}"
    if page.base:
        document = urljoin(document, page.base)
    parts = urlsplit(urljoin(document, url))
    return parts.netloc, parts.path


def _is_same_site(url: str) -> bool:
    if url.startswith(("#", "mailto:", "javascript:", "data:")):
        return False
    parts = urlsplit(url)
    if not parts.scheme and not parts.netloc:
        return True
    # An absolute link into the app counts too; links elsewhere do not.
    return parts.netloc in {SITE, "policyengine.org"} and (
        parts.path == BASE or parts.path.startswith(f"{BASE}/")
    )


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
        if not _is_same_site(url):
            continue
        netloc, path = _resolve(parsed, host, page_path, url)
        checked += 1
        if _served_file(netloc, path) is None:
            broken.append(f"<{tag} {attr}={url!r}> -> {netloc}{path}")
    assert checked, "no same-site URLs found"
    assert not broken, "\n".join(broken)


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_wrapper_iframe_serves_its_own_manuscript(wrapper: str) -> None:
    parsed = _parse(f"{wrapper}/index.html")
    assert len(parsed.iframes) == 1, "exactly one iframe"
    src = parsed.iframes[0].get("src")
    assert src, "the iframe loads through src"
    assert urlsplit(src).query.startswith("v="), "the iframe URL carries a cache key"
    for host, page_path in PAGES[f"{wrapper}/index.html"]:
        netloc, path = _resolve(parsed, host, page_path, src)
        assert _served_file(netloc, path) == PUBLIC / wrapper / "web" / "index.html", (
            host,
            page_path,
        )


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_wrapper_urls_are_base_path_absolute(wrapper: str) -> None:
    # The wrappers carry no <base>, so a relative URL depends on the
    # trailing slash; base-path-absolute URLs work at every address.
    parsed = _parse(f"{wrapper}/index.html")
    assert parsed.base is None
    relative = [
        url
        for _, _, url in parsed.urls
        if _is_same_site(url) and not urlsplit(url).netloc and not url.startswith(BASE)
    ]
    assert not relative, relative


def test_resolver_rejects_the_relative_urls_that_broke_paper() -> None:
    # The pre-fix wrapper: a relative iframe from the slashless address
    # lands outside the paper directory, and a ../ stylesheet lands
    # outside the app.
    _, frame = _resolve(_Page(), SITE, f"{BASE}/paper", "web/index.html?v=r1-20260101")
    assert frame == f"{BASE}/web/index.html"
    assert _served_file(SITE, frame) is None
    _, css = _resolve(_Page(), SITE, f"{BASE}/paper", "../tokens.css")
    assert css == "/us/tokens.css"
    assert _served_file(SITE, css) is None
    assert (
        _rewrite_pattern(f"{BASE}/paper/:rest*").match(f"{BASE}/paper-migrations")
        is None
    )
