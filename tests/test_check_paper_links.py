"""The deploy procedure's paper-link check catches a frame that a browser can't load."""

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "app" / "public"
BASE = "/us/snap-payment-error-simulator"
REWRITES = {
    rule["source"]: rule["destination"]
    for rule in json.loads((PUBLIC / "vercel.json").read_text())["rewrites"]
}
ABSOLUTE = f'"{BASE}/'.encode()


def _run(change=lambda path, body: body) -> tuple[int, str]:
    """Run the script on app/public, served as policyengine.org does.

    /paper/ redirects to /paper. `change` edits a file's bytes as it is served;
    None gives a 404.
    """

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.partition("?")[0]
            if path.endswith("/"):
                self.send_response(308)
                self.send_header("Location", path.rstrip("/"))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = None
            if path.startswith(BASE):
                name = REWRITES.get(path, path.removeprefix(BASE)).lstrip("/")
                if (PUBLIC / name).is_file():
                    body = change(name, (PUBLIC / name).read_bytes())
            self.send_response(404 if body is None else 200)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        done = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "check_paper_links.py"),
                f"http://127.0.0.1:{server.server_port}{BASE}",
            ],
            capture_output=True,
            text=True,
            env={"PATH": "/usr/bin:/bin:/usr/local/bin", "NO_PROXY": "127.0.0.1"},
            timeout=60,
            check=False,
        )
    finally:
        server.shutdown()
        server.server_close()
    assert not done.stderr, done.stderr
    return done.returncode, done.stdout


def test_the_committed_pages_pass() -> None:
    code, out = _run()
    assert code == 0, out
    assert out.count("200 ") == 6, out  # a page, a frame and a PDF for each paper


@pytest.mark.parametrize("page", ["paper", "paper-migrations"])
def test_relative_addresses_fail(page: str) -> None:
    """The fault of 23 December 2026: web/index.html resolves above the page's folder."""

    def relative(name, body):
        if name != f"{page}/index.html":
            return body
        return body.replace(ABSOLUTE + f"{page}/web/".encode(), b'"web/')

    code, out = _run(relative)
    assert code == 1
    assert f"404 {page} iframe " in out and f"{BASE}/web/index.html" in out, out
    assert f"404 {page} pdf " in out and f"{BASE}/web/index.pdf" in out, out


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda n, b: None if n == "paper/web/index.pdf" else b, "404 paper pdf "),
        (lambda n, b: None if n == "paper/index.html" else b, "404 paper page "),
        (lambda n, b: b.replace(b"<iframe", b"<div"), "MISSING paper iframe"),
        (lambda n, b: b.replace(b"index.pdf", b"index.html"), "MISSING paper pdf"),
    ],
    ids=["missing PDF", "missing page", "no frame", "no PDF link"],
)
def test_anything_missing_fails(change, expected: str) -> None:
    code, out = _run(change)
    assert code == 1 and expected in out, out
