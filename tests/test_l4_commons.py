"""The L4 reader on real-world L4 written by others: the stress set and L4 Commons.

The stress set (tests/l4-examples/stress/) is AI-written and is not a trusted reading of
any law: see its README. Its pins say only what the reader does with each file, read
(the model and its import entries) or refused (the exact message), so a change to the
reader shows up as a diff to review.

The sweep over every L4 Commons file needs the clone in work/sources/l4-commons (see
work/research/l4-commons.md) and skips without it. Its counts are informative; it
asserts only that the reader never fails other than by refusing (DECISIONS D23).
"""

import collections
import multiprocessing
import os
from pathlib import Path

import pytest
from conftest import ROOT
from test_l4_reader import pin_reading

from panformal import load_modules, validate
from panformal.formats.l4_read import read as read_l4
from panformal.formats.l4_syntax import L4Error
from panformal.report import ImportLog

STRESS = ROOT / "tests" / "l4-examples" / "stress"
COMMONS = ROOT / "work" / "sources" / "l4-commons"


def stress_files() -> list[str]:
    return sorted(p.stem for p in STRESS.glob("*.l4"))


@pytest.mark.parametrize("name", stress_files())
def test_stress_file_reads_to_pinned_model_or_is_refused(name, update):
    pin_reading(STRESS, name, update)


def outcome(path: Path) -> str:
    """What the reader does with a file and the modules beside it (DECISIONS D34): read,
    refused or undecodable; anything else it raises is a crash, and fails the test."""
    try:
        text = path.read_text("utf-8")
    except UnicodeDecodeError:
        return "undecodable"
    try:
        doc = read_l4(text, ImportLog("l4"), load_modules(text, "l4", path.parent))
    except L4Error:
        return "refused"
    assert validate(doc) == [], path
    return "read"


@pytest.mark.skipif(not COMMONS.is_dir(), reason="no L4 Commons clone in work/sources")
def test_every_commons_file_is_read_or_refused(capsys):
    paths = sorted(COMMONS.rglob("*.l4"))
    with multiprocessing.get_context("fork").Pool(min(8, os.cpu_count() or 1)) as pool:
        counts = collections.Counter(pool.map(outcome, paths, chunksize=50))
    with capsys.disabled():
        print(f"\nL4 Commons: {dict(sorted(counts.items()))}")
    assert counts["read"] + counts["refused"] > 0
