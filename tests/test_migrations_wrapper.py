"""Lock the migrations-paper wrapper to its rendered manuscript and routes."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WRAPPER = ROOT / "app" / "public" / "paper-migrations" / "index.html"
WEB = ROOT / "app" / "public" / "paper-migrations" / "web"
VERCEL = ROOT / "app" / "public" / "vercel.json"
QMD = ROOT / "paper-causal" / "index.qmd"
REVISION = 3
# Base-path-absolute, so the URL works from /paper-migrations with no
# trailing slash (tests/test_wrapper_urls.py checks every URL on the page).
MANUSCRIPT = "/us/snap-payment-error-simulator/paper-migrations/web/index.html"


class _Links(HTMLParser):
    """The wrapper's iframes and anchor hrefs, as a browser reads them.

    A browser keeps the first of two same-named attributes, so this does
    too, and it records each repeat.
    """

    def __init__(self) -> None:
        super().__init__()
        self.iframes: list[dict[str, str | None]] = []
        self.hrefs: list[str] = []
        self.repeats: list[str] = []

    def handle_starttag(self, tag, attrs):
        found: dict[str, str | None] = {}
        for name, value in attrs:
            if name in found:
                self.repeats.append(f"<{tag}> {name}")
            found.setdefault(name, value)
        if tag == "iframe":
            self.iframes.append(found)
        if tag == "a" and found.get("href"):
            self.hrefs.append(found["href"])


def test_wrapper_frames_versioned_manuscript() -> None:
    html = WRAPPER.read_text()
    date = re.search(r"^date: (\S+)$", QMD.read_text(), re.MULTILINE).group(1)
    assert f"Revision {REVISION} · {date}" in html
    expected = f"{MANUSCRIPT}?v=m{REVISION}-{date.replace('-', '')}"
    page = _Links()
    page.feed(html)
    assert not page.repeats, page.repeats
    # The one iframe loads the manuscript through src, and both
    # standalone-manuscript links carry the same URL.
    assert [frame.get("src") for frame in page.iframes] == [expected]
    assert "srcdoc" not in page.iframes[0], "the iframe loads its src document"
    links = [href for href in page.hrefs if "web/index.html" in href]
    assert links == [expected, expected], links
    assert (WEB / "index.html").is_file() and (WEB / "index.pdf").is_file()
    assert "three SNAP eligibility-system migrations" in html


def test_wrapper_describes_this_paper_not_its_companion() -> None:
    html = WRAPPER.read_text()
    assert "verification oracle" not in html
    assert "6,081" not in html
    assert "SNAP system migrations working paper (embedded manuscript)" in html


def test_rendered_manuscript_matches_source_title_and_verdicts() -> None:
    rendered = (WEB / "index.html").read_text()
    source = QMD.read_text()
    assert "What a system replacement does to measured error" in rendered
    for phrase in (
        "bundled system replacement as implemented",
        "no_protocol_defined_signal",
        "signal_family_adjusted",
        "verdict-inert",
    ):
        assert phrase in source and phrase in rendered, phrase


def test_vercel_routes_the_migrations_paper() -> None:
    rewrites = json.loads(VERCEL.read_text())["rewrites"]
    sources = {r["source"] for r in rewrites}
    assert "/us/snap-payment-error-simulator/paper-migrations/" in sources
    assert "/us/snap-payment-error-simulator/paper-migrations/:rest*" in sources


def test_events_section_links_the_migrations_paper() -> None:
    index = (ROOT / "app" / "public" / "index.html").read_text()
    section = re.search(
        r'<section class="chart-card" id="events">.*?</section>', index, re.DOTALL
    )
    assert section and 'href="paper-migrations/"' in section.group(0)
