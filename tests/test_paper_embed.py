"""The embedded paper view stays consistent with the manuscript it frames.

Pattern (from PolicyBench's /paper page): /paper/ is a shelled wrapper —
site nav, paper header, action links, a versioned sandboxed iframe of the
raw manuscript at /paper/web/, and a back-to-top footer. The raw Quarto
render syncs to app/public/paper/web/, never to /paper/ itself.
"""

import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "app/public/paper"
# Base-path-absolute, so the URL works from /paper with no trailing slash
# (tests/test_wrapper_urls.py checks every URL on the page).
MANUSCRIPT = "/us/snap-payment-error-simulator/paper/web/index.html"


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


def _wrapper() -> _Links:
    page = _Links()
    page.feed((PAPER / "index.html").read_text())
    return page


def test_wrapper_embeds_versioned_manuscript():
    page = _wrapper()
    assert not page.repeats, page.repeats
    assert len(page.iframes) == 1, "exactly one embedded manuscript iframe"
    (frame,) = page.iframes
    assert "srcdoc" not in frame, "the iframe loads its src document"
    src = frame.get("src") or ""
    assert re.fullmatch(rf"{re.escape(MANUSCRIPT)}\?v=r\d+-\d{{8}}", src), src
    # Both standalone-manuscript links carry the iframe's exact URL.
    links = [href for href in page.hrefs if "web/index.html" in href]
    assert links == [src, src], links
    assert "allow-same-origin" in (frame.get("sandbox") or "").split()


def test_revision_label_matches_the_manuscript_date():
    # The tag, the description and the cache key name one revision, dated
    # as the manuscript is.
    html = (PAPER / "index.html").read_text()
    (tag,) = re.findall(r"Revision (\d+) · (\d{4}-\d{2}-\d{2})", html)
    (described,) = re.findall(
        r"This page embeds revision (\d+) \((\d{4}-\d{2}-\d{2})\)", html
    )
    page = _wrapper()
    keys = {
        match.groups()
        for url in [frame.get("src") or "" for frame in page.iframes] + page.hrefs
        if (match := re.search(r"web/index\.html\?v=r(\d+)-(\d{8})$", url))
    }
    (date,) = re.findall(
        r"^date: (\d{4}-\d{2}-\d{2})$",
        (ROOT / "paper/index.qmd").read_text(),
        flags=re.MULTILINE,
    )
    assert tag == described == (tag[0], date)
    assert keys == {(tag[0], date.replace("-", ""))}


def test_manuscript_and_pdf_exist_under_web():
    assert (PAPER / "web/index.html").exists()
    assert (PAPER / "web/index.pdf").exists()
    # The wrapper is the only index at /paper/ — the raw render must not
    # overwrite it.
    wrapper = (PAPER / "index.html").read_text()
    assert "pe-shell-header" in wrapper


def test_old_pdf_path_still_serves():
    rewrites = (ROOT / "app/public/vercel.json").read_text()
    assert '"/paper/index.pdf"' in rewrites
    assert '"/paper/web/index.pdf"' in rewrites
