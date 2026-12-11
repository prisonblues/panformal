"""The steel thread (DECISIONS D25): no silent loss, checked on every run.

Every format goes through the contract; no error is swallowed in src/; every construct
is one the ledger counts; every fixture through every writer keeps the ledger's
invariant and passes the check after writing; and a writer or reader that drops
something without saying so is caught.
"""

import ast
import inspect
import json
from pathlib import Path

import pytest
from conftest import FIXTURES, ROOT, fixture_names
from helpers import load_reading
from test_full_claims import documents
from test_plugins import install

from panformal import FORMATS, SteelThreadBroken, convert, formats, model, read_with_imports
from panformal.cli import main
from panformal.constructs import CONSTRUCTS
from panformal.convert import loss_report
from panformal.formats import Format, Support, Written, panjson
from panformal.ledger import account
from panformal.report import EXIT_INTERNAL, Entry

ART33 = str(FIXTURES / "gdpr-art33-1" / "reading.lrml")
SRC = ROOT / "src" / "panformal"
NAMES = sorted(FORMATS)

# Each `except` that catches everything and is allowed anyway, as (file, function),
# with the reason. None today.
BROAD_EXCEPT_ALLOWED: dict[tuple[str, str], str] = {}


# The contract


@pytest.mark.parametrize("name", NAMES)
def test_every_format_goes_through_the_contract(name):
    fmt = FORMATS[name]
    assert fmt.reader or fmt.writer
    if fmt.reader is not None:
        assert len(inspect.signature(fmt.reader).parameters) == 2, "a reader takes (text, log)"
    if fmt.writer is not None:
        assert fmt.coverage is not None and set(fmt.coverage) == set(CONSTRUCTS)
        assert {s.level for s in fmt.coverage.values()} <= {"full", "partial", "none"}
        assert fmt.output_version


def _broad(handler: ast.ExceptHandler) -> bool:
    if handler.type is None:
        return True
    names = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(isinstance(n, ast.Name) and n.id in ("Exception", "BaseException") for n in names)


def _handled(handler: ast.ExceptHandler) -> bool:
    """Whether a handler re-raises, or turns the error into a refusal or an entry."""
    for node in ast.walk(handler):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("lose", "approximate"):
            return True
    return False


def broad_excepts(source: str, file: str) -> list[tuple[str, str, int]]:
    """Each broad `except` in a file that swallows the error: (file, function, line)."""
    tree = ast.parse(source)
    where: dict[ast.ExceptHandler, str] = {}
    for function in [tree, *ast.walk(tree)]:  # outer first, so the innermost name wins
        if isinstance(function, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef):
            name = getattr(function, "name", "<module>")
            where |= {n: name for n in ast.walk(function) if isinstance(n, ast.ExceptHandler)}
    return [
        (file, name, handler.lineno)
        for handler, name in where.items()
        if _broad(handler) and not _handled(handler)
    ]


def test_no_error_is_swallowed_in_src():
    files = sorted(SRC.rglob("*.py"))
    assert len(files) > 20
    found = {f for p in files for f in broad_excepts(p.read_text("utf-8"), p.name)}
    allowed = {f for f in found if f[:2] in BROAD_EXCEPT_ALLOWED}
    assert sorted(found - allowed) == []


def test_the_scan_finds_a_swallowed_error():
    code = (
        "def a():\n try:\n  pass\n except:\n  pass\n"
        "def b():\n try:\n  pass\n except (ValueError, Exception):\n  return 1\n"
        "def c(log):\n try:\n  pass\n except Exception as exc:\n  raise ValueError\n"
        "def d(log):\n try:\n  pass\n except Exception:\n  log.lose('x', 'y', 'z')\n"
    )
    lines = {(name, line) for _, name, line in broad_excepts(code, "probe.py")}
    assert lines == {("a", 4), ("b", 9)}


# The ledger


def test_every_construct_is_one_the_ledger_counts():
    counted = set()
    for _, doc in documents():
        report = convert(doc, "json").report
        counted |= set(report.ledger["constructs"])
    assert counted == set(CONSTRUCTS)


CASES = [(n, f) for n in fixture_names() for f in NAMES]


@pytest.mark.parametrize(("name", "fmt"), CASES, ids=[f"{n}-{f}" for n, f in CASES])
def test_every_conversion_keeps_the_invariant_and_passes_the_check(name, fmt):
    report = convert(load_reading(name), fmt).report
    ledger = report.ledger
    assert report.critical == []
    assert ledger["occurrences"] == ledger["carried"] + ledger["approximated"] + ledger["lost"]
    writer_entries = [e for e in (*report.lost, *report.approximated) if isinstance(e, Entry)]
    assert ledger["approximated"] + ledger["lost"] == len(writer_entries)
    assert report.stages["verify"] == {"done": True, "result": "ok", "read_back_entries": 0}


@pytest.mark.parametrize(("name", "doc"), documents(), ids=[n for n, _ in documents()])
def test_every_made_up_document_passes_the_check(name, doc):
    for fmt in NAMES:
        assert convert(doc, fmt).report.critical == [], fmt


def _art34_without_alternatives():
    coverage = {name: Support("full") for name in CONSTRUCTS} | {"alternatives": Support("none")}
    doc = load_reading("gdpr-art34-3")
    return doc, coverage


def test_an_occurrence_no_entry_names_cannot_be_placed():
    """What the ledger found in loss_report: a format that cannot carry alternatives lost
    the ambiguous statement's question with no entry at the statement."""
    doc, coverage = _art34_without_alternatives()
    fmt = Format(
        "x", "", (), writer=lambda d: Written("", {}), output_version="1", coverage=coverage
    )
    report = loss_report(doc, fmt, "model")
    old = [e for e in report.lost if e.where != "statements[1]"]
    ledger = account(doc, coverage, old, [])
    assert [(c.construct, c.where) for c in ledger.critical] == [("alternatives", "statements[1]")]
    assert "no entry names it" in ledger.critical[0].detail
    fixed = account(doc, coverage, report.lost, [])
    assert fixed.critical == []
    assert fixed.counts()["lost"] > 1  # the statement, and everything in the dropped reading


def test_an_occurrence_in_two_buckets_is_critical():
    doc = load_reading("gdpr-art33-1")
    coverage = {name: Support("full") for name in CONSTRUCTS}
    twice = Entry("base", "base", "x")
    ledger = account(doc, coverage, [twice], [twice])
    assert [(c.construct, c.where) for c in ledger.critical] == [("base", "base")]
    assert "more than one bucket" in ledger.critical[0].detail


def test_an_entry_that_names_no_occurrence_is_critical():
    doc = load_reading("gdpr-art33-1")
    coverage = {name: Support("full") for name in CONSTRUCTS}
    ledger = account(doc, coverage, [Entry("role", "roles[9]", "x")], [])
    assert [(c.construct, c.where) for c in ledger.critical] == [("role", "roles[9]")]


def test_the_ledger_records_the_read_stage_by_level():
    text = Path(ART33).read_text("utf-8")
    got = read_with_imports(text, "legalruleml")
    report = convert(got.doc, "lean", source_format="legalruleml", imports=got.imports).report
    assert report.ledger["read"] == {"lost": 0, "approximated": 0}
    assert report.stages["read"] == {
        "format": "legalruleml",
        "import_entries": 0,
        "check": {"done": True, "result": "exact"},
    }


def test_the_report_keeps_its_keys_and_adds_the_envelope():
    report = convert(load_reading("gdpr-art33-1"), "l4").report
    assert list(report.to_dict()) == [
        "from", "to", "panformal", "writer_version", "lost", "approximated",
        "stages", "ledger", "critical",
    ]  # fmt: skip
    assert list(report.stages) == ["read", "model", "write", "verify"]
    line = report.to_text().splitlines()[-1]
    assert line.startswith("  ledger: 35 occurrences = 3 carried + 32 approximated + 0 lost")
    assert line.endswith("; verify ok")


# A writer that claims what it does not do, and a reader that drops what it reads


def _without_descriptions(doc: dict) -> dict:
    out = json.loads(json.dumps(doc))
    for statement in out["statements"]:
        statement.pop("description", None)
    return out


def _json_writer_that_drops(doc: dict) -> Written:
    return panjson.write(_without_descriptions(doc))


def _json_reader_that_drops(text: str, log) -> dict:
    return _without_descriptions(panjson.read(text, log))


FULL = {name: Support("full") for name in CONSTRUCTS}
BROKEN_WRITER = Format(
    "broken-writer", "claims full, drops descriptions", (".bw.json",),
    reader=panjson.read, writer=_json_writer_that_drops, output_version="1", coverage=FULL,
)  # fmt: skip
BROKEN_READER = Format(
    "broken-reader", "drops descriptions, logs nothing", (".br.json",),
    reader=_json_reader_that_drops, writer=panjson.write, output_version="1", coverage=FULL,
)  # fmt: skip


@pytest.fixture
def broken(monkeypatch):
    install(monkeypatch)
    formats.load_plugins()
    formats.FORMATS |= {f.name: f for f in (BROKEN_WRITER, BROKEN_READER)}


def test_a_writer_that_claims_too_much_exits_5(broken, tmp_path, capsys):
    report = tmp_path / "report.json"
    out = tmp_path / "out.json"
    args = [ART33, "-t", "broken-writer", "-o", str(out), "--report", str(report)]
    assert main(args) == EXIT_INTERNAL
    assert out.exists(), "output and report are written whatever the exit code"
    critical = json.loads(report.read_text())["critical"]
    assert [(c["stage"], c["construct"], c["where"]) for c in critical] == [
        ("verify", "description", "statements[0].description")
    ]
    assert "CRITICAL verify: description at statements[0].description" in capsys.readouterr().err
    with pytest.raises(SteelThreadBroken) as raised:
        convert(load_reading("gdpr-art33-1"), "broken-writer")
    assert raised.value.report.exit_code(["loss"]) == EXIT_INTERNAL


def test_no_verify_skips_the_check(broken, tmp_path):
    report = tmp_path / "report.json"
    args = [ART33, "-t", "broken-writer", "-o", str(tmp_path / "o"), "--report", str(report)]
    assert main([*args, "--no-verify"]) == 0
    stages = json.loads(report.read_text())["stages"]
    assert stages["verify"] == {"done": False, "reason": "verify=False"}


def test_a_reader_that_drops_something_is_caught_as_a_target(broken):
    """The check after writing reads the output with the target's own reader, so a
    reader that drops a `full` construct breaks the thread whenever its format is
    written to."""
    with pytest.raises(SteelThreadBroken) as raised:
        convert(load_reading("gdpr-art33-1"), "broken-reader")
    assert [(c.construct, c.where) for c in raised.value.critical] == [
        ("description", "statements[0].description")
    ]


def test_a_reader_that_drops_something_is_not_proved_as_a_source(broken):
    """Read from, the same reader cannot be convicted: its input has no count in model
    terms, and a text that differs from its re-write may just be written differently.
    What the check can say is that it did not prove the reading, where the honest
    reader of the same text does."""
    text = convert(load_reading("gdpr-art33-1"), "json").text
    honest = read_with_imports(text, "json")
    dropping = read_with_imports(text, "broken-reader")
    assert honest.imports.check == {"done": True, "result": "exact"}
    assert dropping.imports.check == {"done": True, "result": "not exact"}
    assert dropping.imports.critical == []


def test_a_reader_and_writer_that_disagree_are_caught_as_a_source(broken):
    """When the re-write differs, it is read back and checked like any output; a format
    whose reader and writer disagree about a `full` construct breaks the thread."""
    text = convert(load_reading("gdpr-art33-1"), "json").text
    lenient = read_with_imports(text, "broken-writer", raise_critical=False)
    assert lenient.imports.check == {"done": True, "result": "failed"}
    assert [(c.stage, c.construct) for c in lenient.imports.critical] == [("read", "description")]
    with pytest.raises(SteelThreadBroken):
        read_with_imports(text, "broken-writer")


@pytest.mark.parametrize("fmt", sorted(n for n, f in FORMATS.items() if f.reader and f.writer))
def test_every_reader_gives_back_its_own_writers_output(fmt):
    """Re-writing what a reader makes of its own writer's output gives the same text, so
    the check at read time proves the reading. Catala does not: its table approximates
    the modality and the time items, so the model read back is written differently."""
    results = set()
    for name in fixture_names():
        text = convert(load_reading(name), fmt, verify=False).text
        got = read_with_imports(text, fmt)
        assert got.imports.critical == []
        results.add(got.imports.check["result"])
    assert results == ({"not exact"} if fmt == "catala" else {"exact"})


def test_the_check_compares_canonical_models():
    """A document with a field spelt out at its default is the same reading."""
    doc = load_reading("gdpr-art33-1")
    doc["statements"][0]["closed"] = False
    assert convert(doc, "json").report.critical == []
    assert model.canonical(doc) != doc


@pytest.mark.parametrize("fmt", NAMES)
def test_a_reading_with_no_statements_passes_the_check(fmt):
    """Found by the check: the Catala reader refused what its writer makes of it."""
    doc = {"profile_version": model.VERSION, "primary_source": {"same_as": "urn:x"}}
    assert convert(doc | {"statements": []}, fmt).report.critical == []


def test_a_statement_key_l4_renames_comes_back():
    """Found by the check: L4 names a statement keyed TRUE `TRUE (2)`, and the reader
    read that back as the key TRUE_2, a change no construct owns."""
    doc = {"profile_version": model.VERSION, "primary_source": {"same_as": "urn:x"}}
    body = {"modality": None, "bearer": None, "action": {"text": "x"}}
    doc["statements"] = [{"key": "TRUE", **body, "source": {"system_source": "urn:x"}}]
    assert convert(doc, "l4").report.critical == []
