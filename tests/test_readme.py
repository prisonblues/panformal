"""Code blocks in the README marked with a fixture comment must match that fixture."""

import re

from conftest import ROOT

MARKED_BLOCK = re.compile(r"<!-- fixture: (\S+) -->\n```[a-z]*\n(.*?)```", re.S)


def marked_blocks(path):
    return MARKED_BLOCK.findall(path.read_text("utf-8"))


def test_readme_has_fixture_examples():
    assert marked_blocks(ROOT / "README.md")


def unindent(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines())


def test_readme_examples_match_their_fixtures():
    """A block may quote part of a file, at any indentation, but never change it."""
    for target, block in marked_blocks(ROOT / "README.md"):
        content = (ROOT / target).read_text("utf-8")
        assert unindent(block) in unindent(content), f"README block for {target} has drifted"
