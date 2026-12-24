"""Every link on the two paper pages works without a trailing slash.

policyengine.org redirects /paper/ to /paper, so a relative link such as
web/index.html resolves one level too high there and returns 404. Links to our
own files therefore start with the app's full base path.
"""

import json
from html.parser import HTMLParser
from pathlib import Path

import pytest

PUBLIC = Path(__file__).resolve().parent.parent / "app" / "public"
BASE = "/us/snap-payment-error-simulator"
REWRITES = {
    rule["source"]: rule["destination"]
    for rule in json.loads((PUBLIC / "vercel.json").read_text())["rewrites"]
}


class _Urls(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []
        self.tags: set[str] = set()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.found += [value or "" for name, value in attrs if name in ("href", "src")]


def _page(name: str) -> _Urls:
    page = _Urls()
    page.feed((PUBLIC / name / "index.html").read_text())
    return page


@pytest.mark.parametrize("name", ["paper", "paper-migrations"])
def test_own_links_use_the_full_path_and_reach_a_file(name: str) -> None:
    page = _page(name)
    # A <base> tag would change what every other link means, "#paper-top" included.
    assert "base" not in page.tags
    own = [u for u in page.found if not u.startswith(("https://", "mailto:", "#"))]
    assert f"{BASE}/{name}/web/index.pdf" in own, "the page offers its own PDF"
    for url in own:
        assert url == BASE or url.startswith(f"{BASE}/"), url
        path = url.split("?")[0]
        served = REWRITES.get(path, path.removeprefix(BASE))
        assert (PUBLIC / served.lstrip("/")).is_file(), url


@pytest.mark.parametrize("name", ["paper", "paper-migrations"])
def test_share_link_names_the_page_itself(name: str) -> None:
    html = (PUBLIC / name / "index.html").read_text()
    address = f"https://policyengine.org{BASE}/{name}"
    assert f'<meta property="og:url" content="{address}">' in html
