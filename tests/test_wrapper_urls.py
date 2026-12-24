"""Every link on the two paper pages works without a trailing slash.

policyengine.org redirects /paper/ to /paper, so a relative link such as
web/index.html resolves one level too high there and returns 404. Links to our
own files therefore start with the app's full base path.
"""

import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest

PUBLIC = Path(__file__).resolve().parent.parent / "app" / "public"
BASE = "/us/snap-payment-error-simulator"
SITES = ("policyengine.org", "www.policyengine.org")  # where BASE is this app
APP = "snap-qc-sim.vercel.app"  # every page there is this app's
REWRITES = {
    rule["source"]: rule["destination"]
    for rule in json.loads((PUBLIC / "vercel.json").read_text())["rewrites"]
}


class _Urls(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []
        self.anchors: list[str] = []
        self.tags: set[str] = set()
        self.share = None

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        urls = [
            (value or "").strip() for name, value in attrs if name in ("href", "src")
        ]
        self.found += urls
        self.anchors += urls if tag == "a" else []
        if dict(attrs).get("property") == "og:url":
            self.share = dict(attrs).get("content")


def _page(name: str) -> _Urls:
    page = _Urls()
    page.feed((PUBLIC / name / "index.html").read_text())
    return page


def _own_path(url: str) -> str | None:
    """The path a link asks this app for, or None if it leads elsewhere."""
    link = urlsplit(url)
    if link.hostname in SITES:  # lowercase, and without a port
        return link.path if f"{link.path}/".startswith(f"{BASE}/") else None
    if link.hostname == APP or not (link.scheme or link.netloc):
        # Only a link within the page, such as "#paper-top", has no path.
        return link.path or None
    return None


@pytest.mark.parametrize("name", ["paper", "paper-migrations"])
def test_own_links_use_the_full_path_and_reach_a_file(name: str) -> None:
    page = _page(name)
    # A <base> tag would change what every other link means, "#paper-top" included.
    assert "base" not in page.tags
    assert "" not in page.found
    own = [path for path in map(_own_path, page.found) if path]
    assert f"{BASE}/{name}/web/index.pdf" in map(_own_path, page.anchors)
    for path in own:
        assert f"{path}/".startswith(f"{BASE}/"), path
        served = REWRITES.get(path, path.removeprefix(BASE))
        assert (PUBLIC / served.lstrip("/")).is_file(), path


@pytest.mark.parametrize("name", ["paper", "paper-migrations"])
def test_share_link_names_the_page_itself(name: str) -> None:
    assert _page(name).share == f"https://policyengine.org{BASE}/{name}"
