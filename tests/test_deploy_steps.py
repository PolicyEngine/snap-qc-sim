"""The README's deploy steps stop when a tool is missing or a command fails.

Each step's bash block runs in an empty folder with stand-in commands. PATH holds
nothing else, so no test can reach a real repository, Quarto or Vercel.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SECTION = (ROOT / "README.md").read_text().split("\n## Deploying\n")[1]
STEPS = re.findall(r"^   ```bash\n(.*?)^   ```$", SECTION, re.MULTILINE | re.DOTALL)
PAPERS = {"paper": "site_libs/", "paper-migrations": "index_files/libs/"}
REAL = ("cat", "cmp", "cp", "cut", "grep", "mkdir", "rm", "sort")
STUBS = {
    "git": """case "$*" in
  "rev-parse --git-common-dir") echo "$TOP/main/.git" ;;
  rev-parse*) echo abc ;;
  "worktree add"*) mkdir -p ../snap-qc-sim-deploy ;;
esac""",
    "quarto": """if [ "$1" = --version ]; then echo 1.9.36; exit; fi
case "$PWD" in
  */paper) out=out; libs=out/site_libs/quarto-html; name=paper ;;
  *) out=.; libs=index_files/libs/quarto-html; name=paper-migrations ;;
esac
mkdir -p "$out" "$libs"
cp "../app/public/$name/web/index.html" "../app/public/$name/web/index.pdf" "$out"
echo js > "$libs/quarto.js\"""",
    "pdftotext": 'cat "$1"',
    "rsync": 'mkdir -p "$4" && cp -R "$3." "$4"',
    "vercel": 'echo "$1" >> "$TOP/vercel.log"',
    "python3": "exit 0",
    "curl": """for url; do :; done
path=${url#https://snap-qc-sim.vercel.app}
path=${path#https://www.policyengine.org/us/snap-payment-error-simulator}
case "$*" in
  *http_code*) if [ -e "$TOP/live$path" ]; then printf 200; else printf 404; fi ;;
  *) cat "$TOP/live$path" ;;
esac""",
}


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture(params=["bash", "zsh"])
def run(request, tmp_path):
    """Return a function that runs one step and says whether it printed its OK line."""
    shell = shutil.which(request.param)
    if shell is None:
        pytest.skip(f"{request.param} is not installed")
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in REAL:
        (tools / name).symlink_to(shutil.which(name))
    for name, body in STUBS.items():
        _write(tools / name, f"#!/bin/sh\n{body}\n")
        (tools / name).chmod(0o755)

    checkout = tmp_path / "checkout"
    (checkout / "paper").mkdir(parents=True)
    (checkout / "paper-causal").mkdir()
    public = checkout / "app" / "public"
    _write(public / "index.html", "front page")
    _write(public / "app.js", "app")
    for paper, libs in PAPERS.items():
        html = f'<script src="{libs}quarto-html/quarto.js"><img src="figures/a.png">'
        _write(public / paper / "index.html", f"{paper} page")
        _write(public / paper / "web" / "index.html", html)
        _write(public / paper / "web" / "index.pdf", f"{paper} text")
        _write(public / paper / "web" / "figures" / "a.png", "figure")

    def _shell(script: str, folder: Path) -> str:
        # ZDOTDIR: a personal ~/.zshenv could put the real commands back on PATH.
        env = {"PATH": str(tools), "TOP": str(tmp_path), "ZDOTDIR": str(tmp_path)}
        return subprocess.run(
            [shell, "-c", script],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        ).stdout

    assert _shell('echo "$PATH"', tmp_path) == f"{tools}\n"

    def _run(step: int, folder: Path = checkout) -> bool:
        return _shell(STEPS[step - 1], folder).endswith(f"step {step} OK\n")

    _run.top, _run.tools, _run.checkout, _run.public = tmp_path, tools, checkout, public
    return _run


def _break(run, tool: str, when: str | None = None) -> None:
    """Take a tool away, or make it fail when its arguments match `when`."""
    path = run.tools / tool
    if when is None:
        path.unlink()
        return
    body = path.read_text().removeprefix("#!/bin/sh\n")
    path.write_text(f'#!/bin/sh\ncase "$*" in {when}) exit 1 ;; esac\n{body}')


def _sync(run) -> None:
    """Put the asset folders where step 2 leaves them."""
    for paper, libs in PAPERS.items():
        _write(run.public / paper / "web" / libs / "quarto-html" / "quarto.js", "js")


def _publish(run) -> None:
    """Make the stand-in site serve what the checkout holds."""
    _sync(run)
    shutil.copytree(run.public, run.top / "live")
    _write(run.top / "live" / "paper" / "index.pdf", "alias")


def test_every_step_passes_when_nothing_is_wrong(run) -> None:
    assert len(STEPS) == 5
    (run.top / "main" / ".git").mkdir(parents=True)
    assert run(1) and run(2) and run(3)
    assert (run.top / "vercel.log").read_text().split() == ["link", "deploy"]
    _publish(run)
    assert run(4, run.public) and run(5)


@pytest.mark.parametrize("when", ["fetch*", "worktree*"])
def test_step_1_stops_when_git_fails(run, when: str) -> None:
    _break(run, "git", when)
    assert not run(1)


@pytest.mark.parametrize("tool", ["quarto", "cmp", "pdftotext", "rsync", "rm", "git"])
def test_step_2_stops_without_a_tool(run, tool: str) -> None:
    _break(run, tool)
    assert not run(2)


@pytest.mark.parametrize("body", ["printf '\\f'", "exit 1", 'echo "$1"'])
def test_step_2_stops_unless_both_pdfs_give_the_same_text(run, body: str) -> None:
    """No text at all, text that can't be read, and text that differs."""
    (run.tools / "pdftotext").write_text(f"#!/bin/sh\n{body}\n")
    assert not run(2)


@pytest.mark.parametrize("when", ["fetch*", "status*", "'rev-parse HEAD'"])
def test_step_3_does_not_deploy_when_git_fails(run, when: str) -> None:
    _sync(run)
    _break(run, "git", when)
    assert not run(3)
    assert not (run.top / "vercel.log").exists()


def test_step_3_does_not_deploy_when_main_has_moved(run) -> None:
    """The checkout matches the old origin/main, and only a fetch shows the new one."""
    _sync(run)
    (run.tools / "git").write_text("""#!/bin/sh
case "$*" in
  fetch*) echo new > "$TOP/main" ;;
  "rev-parse origin/main") if [ -f "$TOP/main" ]; then echo new; else echo old; fi ;;
  rev-parse*) echo old ;;
esac
""")
    assert not run(3)
    assert not (run.top / "vercel.log").exists()


@pytest.mark.parametrize("when", ["link*", "deploy*"])
def test_step_3_reports_a_vercel_failure(run, when: str) -> None:
    _sync(run)
    _break(run, "vercel", when)
    assert not run(3)


@pytest.mark.parametrize("tool", ["curl", "cmp", "grep", "cut", "sort", "python3"])
def test_step_4_fails_without_a_tool(run, tool: str) -> None:
    _publish(run)
    _break(run, tool)
    assert not run(4, run.public)


@pytest.mark.parametrize(
    "path", ["paper/web/figures/a.png", "paper/index.pdf", "app.js", "vercel.json"]
)
def test_step_4_fails_when_one_file_is_wrong(run, path: str) -> None:
    """A figure or page that is gone, an old file, and a file that should not be there."""
    _publish(run)
    live = run.top / "live" / path
    if path in ("app.js", "vercel.json"):
        live.write_text("old")
    else:
        live.unlink()
    assert not run(4, run.public)


@pytest.mark.parametrize("when", ["rev-parse*", "'worktree remove'*"])
def test_step_5_stops_when_git_fails(run, when: str) -> None:
    (run.top / "main" / ".git").mkdir(parents=True)
    _break(run, "git", when)
    assert not run(5)
