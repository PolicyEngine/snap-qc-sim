"""Check that each paper page's embedded manuscript and PDF link work as served.

policyengine.org serves the paper pages without a trailing slash, so a relative
address in a page resolves one level higher than its folder. Requesting the
manuscript at the path we expect does not catch that. This script reads the
address from the served page and resolves it against the page's own address, as a
browser does.

It prints one line per address and exits 1 unless every page returns 200, holds
an embedded frame and a PDF link, and each of those addresses returns 200.

Usage:
    python3 scripts/check_paper_links.py [BASE_URL]
"""

from __future__ import annotations

import subprocess
import sys
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

BASE = "https://www.policyengine.org/us/snap-payment-error-simulator"
PAGES = ("paper", "paper-migrations")


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: dict[str, list[str]] = {"iframe": [], "pdf": []}

    def handle_starttag(self, tag, attrs):
        first: dict[str, str] = {}
        for name, value in attrs:  # a browser keeps the first of two same-named attributes
            first.setdefault(name, (value or "").strip())
        if tag == "iframe":
            self.found["iframe"].append(first.get("src", ""))
        elif tag == "a" and urlsplit(first.get("href", "")).path.endswith(".pdf"):
            self.found["pdf"].append(first["href"])


def fetch(url: str) -> tuple[str, str, str]:
    """Return the status, the address after redirects, and the body."""
    done = subprocess.run(
        ["curl", "-sL", "-w", "\n%{http_code} %{url_effective}", url],
        capture_output=True,
        check=False,
    )
    body, _, last = done.stdout.decode("utf-8", "replace").rpartition("\n")
    status, _, address = last.partition(" ")
    return status, address, body


def check(base: str) -> bool:
    ok = True
    for page in PAGES:
        status, address, body = fetch(f"{base}/{page}")
        print(f"{status} {page} page {address}")
        ok &= status == "200"
        links = _Links()
        links.feed(body)
        for kind, urls in links.found.items():
            if not any(urls):
                print(f"MISSING {page} {kind}")
                ok = False
            for url in filter(None, dict.fromkeys(urls)):
                target = urljoin(address, url)
                status, _, _ = fetch(target)
                print(f"{status} {page} {kind} {target}")
                ok &= status == "200"
    return ok


if __name__ == "__main__":
    passed = check(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else BASE)
    print("paper links OK" if passed else "paper links FAILED")
    sys.exit(0 if passed else 1)
