"""The app's pages request only URLs that the deployment serves.

policyengine.org proxies /us/snap-payment-error-simulator/* to this Vercel
app and redirects /paper/ to /paper, so a paper wrapper is served from a
URL with no trailing slash. A relative URL such as web/index.html then
resolves one level too high, to /us/snap-payment-error-simulator/web/...,
which 404s. That is how /paper lost its embedded manuscript in November
2026.

Rather than emulate every browser and server rule, this test holds the
pages to a closed contract that a small model checks exactly:

- Markup. Each page uses only the tags and attributes in TAGS and
  ATTRIBUTES, so it has no srcset, srcdoc, template, noscript, object or
  style attribute. An inline <style> holds no url(, @import, image-set(
  or escape. No tag opens inside <title> or <iframe>, and no element
  other than a void one is written self-closing. Anything else fails as
  markup this test does not model.
- URL form. Each href and src is a fragment, an exact entry in
  OFF_APP_LINKS (on <a>) or OFF_APP_RESOURCES (on anything else), or a
  plain app path. The wrappers carry no <base>; their app paths are the
  base path followed by plain segments and an optional ?v= cache key. The
  front page's <base href> is exactly the base path with a slash, and its
  app paths are plain relative segments. A plain segment holds only
  unreserved characters and never starts with a dot, so no URL needs
  percent-decoding, dot-segment removal or whitespace stripping, and
  urljoin resolves it as a browser does.
- Routing. Each app path resolves, from every address the page is served
  at, to a file the deployment serves. policyengine.org strips a trailing
  slash and forwards only the base path. Vercel collapses repeated
  slashes and serves a deployed static file: case-sensitive, with or
  without one trailing slash, or a directory's index.html. Otherwise it
  runs vercel.json's rewrites in order as check routes. Files that
  Vercel's CLI ignores or its static builder drops, such as vercel.json,
  are not deployed.
- Targets. Each wrapper's URLs, in document order, serve the files in
  EXPECTED, so no URL can move to another real file unnoticed.

It covers the pages' own href and src attributes only. The manuscripts'
internal asset links, the stylesheets' own url() references and redirect
status codes are not checked here.
"""

from __future__ import annotations

import fnmatch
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

# The tags and attributes these pages use. Add one only after checking
# that a browser requests no URL through it that href and src miss.
TAGS = frozenset(
    [
        "a",
        "base",
        "body",
        "button",
        "details",
        "div",
        "em",
        "footer",
        "h1",
        "h2",
        "head",
        "header",
        "html",
        "iframe",
        "img",
        "input",
        "label",
        "li",
        "link",
        "main",
        "meta",
        "nav",
        "option",
        "p",
        "script",
        "section",
        "select",
        "span",
        "strong",
        "style",
        "summary",
        "table",
        "tbody",
        "th",
        "thead",
        "title",
        "tr",
        "ul",
    ]
)
ATTRIBUTES = frozenset(
    [
        "alt",
        "aria-label",
        "async",
        "charset",
        "class",
        "content",
        "data-k",
        "for",
        "height",
        "hidden",
        "href",
        "id",
        "lang",
        "loading",
        "max",
        "min",
        "name",
        "open",
        "property",
        "referrerpolicy",
        "rel",
        "role",
        "sandbox",
        "scope",
        "selected",
        "src",
        "step",
        "title",
        "type",
        "value",
    ]
)
VOID_TAGS = frozenset(["base", "img", "input", "link", "meta"])
TEXT_TAGS = ("title", "iframe")
STYLE_REQUESTS = ("url(", "@import", "image-set(", "\\")

# URLs that leave the app on purpose, matched exactly.
OFF_APP_RESOURCES = frozenset(
    {"https://www.googletagmanager.com/gtag/js?id=G-2YHG89FY0N"}
)
OFF_APP_LINKS = frozenset(
    {
        "mailto:hello@policyengine.org",
        "https://policyengine.org",
        "https://policyengine.org/us",
        "https://policyengine.org/us/api",
        "https://policyengine.org/us/dev-tools",
        "https://policyengine.org/us/donate",
        "https://policyengine.org/us/model/rules",
        "https://policyengine.org/us/privacy",
        "https://policyengine.org/us/research",
        "https://policyengine.org/us/team",
        "https://policyengine.org/us/terms",
        "https://github.com/PolicyEngine/snap-qc-sim",
        "https://github.com/PolicyEngine/snap-qc-sim/blob/main/analysis/ENGINE_COMPARISON.md",
        "https://github.com/PolicyEngine/snap-qc-sim/blob/main/analysis/FY2025_MOVEMENT.md",
        "https://github.com/PolicyEngine/snap-qc-sim/blob/main/analysis/QUASI_EXPERIMENTS.md",
        "https://github.com/PolicyEngine/snap-qc-sim/blob/main/analysis/component_targets.json",
        "https://github.com/PolicyEngine/snap-qc-sim/blob/main/analysis/event_study_results.json",
        "https://github.com/PolicyEngine/snap-qc-sim/blob/main/analysis/riky_event_study_results.json",
        "https://github.com/PolicyEngine/snap-qc-sim/tree/main/paper/snapshot/oracle-suites",
        "https://github.com/TheAxiomFoundation/axiom-oracles",
        "https://snapqcdata.net/datafiles",
        "https://www.fns.usda.gov/snap/qc/per",
    }
)
FRAGMENT = re.compile(r"#[A-Za-z0-9_-]+")
_PLAIN = r"[A-Za-z0-9_~-][A-Za-z0-9._~-]*"
_KEY = r"(?:\?v=[A-Za-z0-9-]+)?"
WRAPPER_PATH = re.compile(rf"{re.escape(BASE)}(?:/{_PLAIN})*{_KEY}")
FRONT_PATH = re.compile(rf"{_PLAIN}(?:/{_PLAIN})*/?{_KEY}")

# Vercel's CLI leaves names matching CLI_IGNORED out of an upload at any
# depth, and its static builder drops the root files in BUILDER_DROPPED
# and anything under .git/, node_modules/ or a root name starting .env
# (vercel/dist: the CLI's default ignore list and static-builder.ts).
CLI_IGNORED = [
    ".hg",
    ".git",
    ".gitmodules",
    ".svn",
    ".cache",
    ".next",
    ".now",
    ".vercel",
    ".npmignore",
    ".dockerignore",
    ".gitignore",
    ".*.swp",
    ".DS_Store",
    ".wafpicke-*",
    ".lock-wscript",
    ".env.local",
    ".env.*.local",
    ".venv",
    ".pnp*",
    "npm-debug.log",
    "config.gypi",
    "node_modules",
    "__pycache__",
    "venv",
    "CVS",
]
BUILDER_DROPPED = [
    "vercel.json",
    "vercel.toml",
    "vercel.ts",
    "vercel.mts",
    "vercel.js",
    "vercel.mjs",
    "vercel.cjs",
    ".vercelignore",
    "now.json",
    ".nowignore",
    ".gitignore",
    "package.json",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "README.md",
]


class _Page(HTMLParser):
    """The href and src URLs on a page, and any markup outside the contract.

    Browsers keep the first of two same-named attributes and the first
    <base href>, so this does too, and it records each repeat.
    """

    def __init__(self) -> None:
        super().__init__()
        self.base: str | None = None
        self.urls: list[tuple[str, str, str, str]] = []
        self.iframes: list[dict[str, str | None]] = []
        self.anchors: list[str] = []
        self.problems: list[str] = []
        self._open: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._open in TEXT_TAGS:
            self.problems.append(f"<{tag}> opens inside <{self._open}>")
        if tag not in TAGS:
            self.problems.append(f"<{tag}> is markup this test does not model")
        found: dict[str, str | None] = {}
        for name, value in attrs:
            if name not in ATTRIBUTES:
                self.problems.append(f"<{tag} {name}> is not modelled")
            if name in found:
                self.problems.append(f"<{tag}> repeats {name}; browsers use the first")
            found.setdefault(name, value)
        if tag in (*TEXT_TAGS, "style"):
            self._open = tag
        if tag == "base":
            if self.base is None and "href" in found:
                self.base = found["href"] or ""
            return
        if tag == "iframe":
            self.iframes.append(found)
        if tag == "a" and found.get("href") is not None:
            self.anchors.append(found["href"] or "")
        for name in ("href", "src"):
            if found.get(name) is not None:
                self.urls.append((tag, name, found.get("rel") or "", found[name] or ""))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in VOID_TAGS:
            self.problems.append(f"<{tag}/>: browsers ignore the slash on this tag")
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == self._open:
            self._open = None

    def handle_data(self, data: str) -> None:
        if self._open == "style":
            for token in STYLE_REQUESTS:
                if token in data.lower():
                    self.problems.append(f"<style> holds {token!r}")


def _parse_text(text: str) -> _Page:
    parsed = _Page()
    parsed.feed(text)
    parsed.close()
    return parsed


def _parse(page: str) -> _Page:
    return _parse_text((PUBLIC / page).read_text())


def _kind(page: str, tag: str, url: str) -> str:
    """Classify a URL as "fragment", "off-app", "app" or "unmodelled"."""
    if FRAGMENT.fullmatch(url):
        return "fragment"
    if url in (OFF_APP_LINKS if tag == "a" else OFF_APP_RESOURCES):
        return "off-app"
    form = FRONT_PATH if page == "index.html" else WRAPPER_PATH
    return "app" if form.fullmatch(url) else "unmodelled"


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


def _deployed(node: Path) -> bool:
    relative = node.relative_to(PUBLIC).as_posix()
    parts = relative.split("/")
    if any(fnmatch.fnmatchcase(part, p) for part in parts for p in CLI_IGNORED):
        return False
    if relative in BUILDER_DROPPED or relative.startswith(".env"):
        return False
    return not relative.startswith((".git/", "node_modules/", ".yarn/cache/"))


def _file_at(path: str) -> Path | None:
    """The deployed static file Vercel serves at a path, or None.

    Case sensitive, as on Vercel, even on a case-insensitive disk. Vercel
    serves a file at its path with or without one trailing slash, and a
    directory's index.html at the directory with or without one.
    """
    node = PUBLIC
    for part in path.split("/"):
        if not part:
            continue
        if part not in _children(node):
            return None
        node = node / part
    if node.is_dir() and "index.html" in _children(node):
        node = node / "index.html"
    return node if node.is_file() and _deployed(node) else None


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


def _target(
    page: str, parsed: _Page, host: str, page_path: str, tag: str, url: str
) -> str:
    """The file an app URL serves (relative to app/public), or the URL itself."""
    if _kind(page, tag, url) != "app":
        return url
    scheme, netloc, path = _resolve(parsed, host, page_path, url)
    served = _served_file(netloc, path)
    if scheme != "https" or served is None:
        return f"404: {scheme}://{netloc}{path}"
    return served.relative_to(PUBLIC).as_posix()


# Each wrapper's href and src attributes in document order, as (tag,
# attribute, rel, target). An app URL's target is the file it serves, so
# a new cache key changes nothing here; any other URL is its own target.
_SHELL_HEAD = [
    ("script", "src", "", "https://www.googletagmanager.com/gtag/js?id=G-2YHG89FY0N"),
    ("link", "href", "icon", "pe-logo-teal.svg"),
    ("link", "href", "stylesheet", "tokens.css"),
    ("link", "href", "stylesheet", "app.css"),
    ("a", "href", "", "https://policyengine.org/us"),
    ("img", "src", "", "pe-logo-teal.svg"),
    ("img", "src", "", "pe-logo-white.svg"),
    ("a", "href", "", "https://policyengine.org/us/research"),
    ("a", "href", "", "https://policyengine.org/us/model/rules"),
    ("a", "href", "", "https://policyengine.org/us/api"),
    ("a", "href", "", "https://policyengine.org/us/donate"),
]
_SHELL_FOOT = [
    ("a", "href", "", "https://policyengine.org"),
    ("a", "href", "", "mailto:hello@policyengine.org"),
    ("a", "href", "", "https://policyengine.org/us/team"),
    ("a", "href", "", "https://policyengine.org/us/donate"),
    ("a", "href", "", "https://policyengine.org/us/dev-tools"),
    ("a", "href", "", "https://policyengine.org/us/privacy"),
    ("a", "href", "", "https://policyengine.org/us/terms"),
]


def _wrapper_body(
    wrapper: str, companion: str | None
) -> list[tuple[str, str, str, str]]:
    manuscript = f"{wrapper}/web/index.html"
    return [
        ("a", "href", "", manuscript),
        ("a", "href", "", f"{wrapper}/web/index.pdf"),
        ("a", "href", "", "index.html"),
        *([("a", "href", "", companion)] if companion else []),
        ("a", "href", "", "https://github.com/PolicyEngine/snap-qc-sim"),
        ("iframe", "src", "", manuscript),
        ("a", "href", "", "#paper-top"),
        ("a", "href", "", manuscript),
    ]


EXPECTED = {
    "paper": [*_SHELL_HEAD, *_wrapper_body("paper", None), *_SHELL_FOOT],
    "paper-migrations": [
        *_SHELL_HEAD,
        *_wrapper_body("paper-migrations", "paper/index.html"),
        *_SHELL_FOOT,
    ],
}


CASES = [
    pytest.param(page, host, page_path, id=f"{page}@{host}{page_path}")
    for page, addresses in PAGES.items()
    for host, page_path in addresses
]


@pytest.mark.parametrize("page", list(PAGES))
def test_pages_use_only_modelled_markup(page: str) -> None:
    parsed = _parse(page)
    assert not parsed.problems, parsed.problems


@pytest.mark.parametrize("page", list(PAGES))
def test_every_url_has_a_modelled_form(page: str) -> None:
    parsed = _parse(page)
    if page == "index.html":
        assert parsed.base == f"{BASE}/", parsed.base
    else:
        assert parsed.base is None, "the wrappers carry no <base>"
    unmodelled = [
        f"<{tag} {attr}={url!r}>"
        for tag, attr, _, url in parsed.urls
        if _kind(page, tag, url) == "unmodelled"
    ]
    assert not unmodelled, unmodelled


@pytest.mark.parametrize(("page", "host", "page_path"), CASES)
def test_every_app_url_resolves_to_a_deployed_file(
    page: str, host: str, page_path: str
) -> None:
    parsed = _parse(page)
    assert _served_file(host, page_path) == PUBLIC / page, "page address"
    app = [
        (tag, url) for tag, _, _, url in parsed.urls if _kind(page, tag, url) == "app"
    ]
    assert app, "no app URLs found"
    broken = [
        f"<{tag} {url!r}> -> {target}"
        for tag, url in app
        if (target := _target(page, parsed, host, page_path, tag, url)).startswith(
            "404"
        )
    ]
    assert not broken, "\n".join(broken)


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_wrapper_urls_serve_their_intended_targets(wrapper: str) -> None:
    page = f"{wrapper}/index.html"
    parsed = _parse(page)
    for host, page_path in PAGES[page]:
        actual = [
            (tag, attr, rel, _target(page, parsed, host, page_path, tag, url))
            for tag, attr, rel, url in parsed.urls
        ]
        assert actual == EXPECTED[wrapper], (host, page_path)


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


def test_deployment_reads_no_ignore_file() -> None:
    # The exclusion model above is Vercel's defaults; an ignore file would
    # change the deployed set.
    assert not (PUBLIC / ".vercelignore").exists()
    assert not (PUBLIC / ".nowignore").exists()


@pytest.mark.parametrize(
    ("host", "path", "served"),
    [
        # Live probes, 2026-11-29 (the PR's saved evidence). Each asserts
        # the final routing outcome; a 308 counts as its redirect target.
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
        # Files the deployment leaves out (live, 2026-11-29T12:05Z).
        (VERCEL_HOST, "/vercel.json", None),
        (VERCEL_HOST, f"{BASE}/vercel.json", None),
        (SITE, f"{BASE}/vercel.json", None),
        (VERCEL_HOST, "/.gitignore", None),
        (VERCEL_HOST, f"{BASE}/.gitignore", None),
        ("example.invalid", "/tokens.css", None),
    ],
)
def test_router_matches_live_routing(host: str, path: str, served: str | None) -> None:
    assert _served_file(host, path) == (PUBLIC / served if served else None)


@pytest.mark.parametrize(
    ("snippet", "problem"),
    [
        ('<template><iframe src="/x"></iframe></template>', "<template>"),
        ('<noscript><link rel="stylesheet" href="/x"></noscript>', "<noscript>"),
        ('<img src="/x" srcset="/a.svg?v=2026,11 1x">', "srcset"),
        ('<iframe src="/x" srcdoc="<p>">', "srcdoc"),
        ('<iframe src="/x"/>', "<iframe/>"),
        ("<style>@import url(/x);</style>", "@import"),
        ('<link rel="stylesheet" href="/x" href="/y">', "repeats href"),
        ('<meta http-equiv="refresh" content="0;url=/x">', "http-equiv"),
    ],
)
def test_markup_outside_the_contract_fails(snippet: str, problem: str) -> None:
    # Round-2 reproductions and their relatives: each hides or changes a
    # request that href and src parsing would miss.
    problems = _parse_text(snippet).problems
    assert any(problem in found for found in problems), problems


@pytest.mark.parametrize(
    ("tag", "url"),
    [
        ("link", "https://www.policyengine.org/us/tokens.css"),
        ("a", "https://www.policyengine.org/us/"),
        (
            "link",
            "https://www.policyengine.org/archive/../us/snap-payment-error-simulator/web/index.html",
        ),
        ("link", f"{BASE}/%2e/tokens.css"),
        ("link", f"{BASE}/../tokens.css"),
        ("link", f"{BASE}/tokens.css/"),
        ("link", f"{BASE}/ tokens.css"),
        ("link", f"http://{SITE}{BASE}/tokens.css"),
        ("link", "https://policyengine.org/us"),
        ("iframe", "web/index.html?v=r1"),
    ],
)
def test_urls_outside_the_contract_fail(tag: str, url: str) -> None:
    # An off-app URL must be listed for its element, and an app URL must
    # be plain; anything else is unmodelled, including forms a browser
    # would normalize (%2e, ..) that this test does not try to emulate.
    assert _kind("paper/index.html", tag, url) == "unmodelled"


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
    assert _served_file(host, css) is None
    assert _served_file(VERCEL_HOST, f"{BASE}/vercel.json") is None
    pattern = _rewrite_pattern(f"{BASE}/paper/:rest*")
    assert pattern.fullmatch(f"{BASE}/paper-migrations") is None
    assert pattern.fullmatch(f"{BASE}/paper/") is None
