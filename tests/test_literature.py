"""Check that the literature notes identify the limits of their evidence."""

from pathlib import Path

import pytest

NOTES = (Path(__file__).parents[1] / "analysis" / "LITERATURE.md").read_text(
    encoding="utf-8"
)


def row(author):
    (line,) = (line for line in NOTES.splitlines() if line.startswith(f"| {author},"))
    return line.strip("|").lower().split("|")


def test_press_and_tanur_scope():
    _, subject, relevance = row("Press & Tanur")
    assert "title" in subject
    assert "retrospective" not in subject
    assert "related reading" in relevance and "nrc 1988" in relevance


def test_developments_verification_scope():
    intro = NOTES.split("## Developments", 1)[1].split("|", 1)[0]
    assert "each row was read" not in " ".join(intro.split())
    assert "unconfirmed" in intro.lower()


@pytest.mark.parametrize(
    "author, claim",
    [("S. 5526", "pending, not enacted"), ("Bergh & Rosenbaum", "11 jurisdictions")],
)
def test_unconfirmed_claims(author, claim):
    _, summary, relevance = row(author)
    cell = summary if claim in summary else relevance
    assert claim in cell and "unconfirmed" in cell
    assert "review rounds" in summary


@pytest.mark.parametrize("passage", ["summary", "relevance", "synthesis"])
def test_figure_a8_units(passage):
    _, summary, relevance = row("Wu & Meyer")
    synthesis = NOTES.split("### What the sweep changes", 1)[1].split("\n2.", 1)[0]
    text = {"summary": summary, "relevance": relevance, "synthesis": synthesis}[passage]
    text = " ".join(text.lower().split())
    for term in ("a8", "axis", "benefit dollars", "note", "section 6.1"):
        assert term in text
    assert "shares of cases" in text
    assert "unresolved" in text
