"""The Catala reader: round trips of the writer's output, hand-written Catala, real
examples and refusals.

The checker tests need the `catala` command (see tests/test_catala.py). They show that
every input the reader refuses is valid Catala outside the subset, so a refusal is about
the subset and never about a syntax error.
"""

import io
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ROOT, fixture_names
from helpers import check_expected, load_reading, scope_document
from test_catala import (
    cycle_document,
    keyword_document,
    kitchen_sink,
    needs_catala,
    run_catala,
)

from panformal import FORMATS, convert, model, read, validate
from panformal.cli import main
from panformal.formats import catala
from panformal.formats.catala_read import read as read_catala
from panformal.formats.catala_syntax import CatalaError
from panformal.report import ImportLog

EXAMPLES = ROOT / "tests" / "catala-examples"
COVERAGE = FORMATS["catala"].coverage
MADE_UP = {
    "kitchen-sink": kitchen_sink,
    "keywords": keyword_document,
    "cycle": lambda: cycle_document([("a", "b"), ("b", "c"), ("c", "a"), ("d", "a")]),
    "scope": scope_document,
}


def documents() -> list[tuple[str, dict]]:
    made_up = [(name, make()) for name, make in MADE_UP.items()]
    return [(name, load_reading(name)) for name in fixture_names()] + made_up


def ids(cases: list[tuple[str, dict]]) -> list[str]:
    return [name for name, _ in cases]


def lenient(text: str) -> dict:
    """The model of hand-written Catala, whatever the reader approximates or loses."""
    return read_catala(text, ImportLog("catala"))


def round_trip(doc: dict) -> dict:
    return read(convert(doc, "catala").text, "catala")


def test_the_catala_format_reads_and_writes(capsys):
    assert FORMATS["catala"].reader is not None
    main(["--list-formats"])
    assert re.search(r"^catala\s+rw\s", capsys.readouterr().out, re.M)


# --- model -> Catala -> model: what the coverage table marks full -------------------


def _bodies(doc: dict) -> list[dict]:
    """Every statement with content: plain statements, and every reading of an
    ambiguous one (the writer writes each reading as a statement of its own)."""
    found = []
    for statement in doc["statements"]:
        if "alternatives" in statement:
            found += [a["statement"] for a in statement["alternatives"]]
        else:
            found.append(statement)
    return found


def _shape(node: dict | None) -> object:
    """A condition tree as the writer carries it, with a group of one child replaced
    by that child. Atoms keep their kind, words and target."""
    if node is None:
        return None
    if node["op"] == "atom":
        return (node["kind"], node["rel"], node.get("target"))
    if node["op"] in ("and", "or") and len(node["formulas"]) == 1:
        return _shape(node["formulas"][0])
    return [node["op"], [_shape(c) for c in node["formulas"]]]


def _view(statement: dict, party: dict[str, str]) -> dict:
    """The full constructs of one statement, with each party named by its constructor."""
    view = {
        "scope": _shape(statement.get("scope")),
        "if": _shape(statement.get("if")),
        "closed": bool(statement.get("closed")) if statement.get("if") else None,
        "bearer": party.get(statement["bearer"] or ""),
        "auxiliary_party": party.get(statement.get("auxiliary_party") or ""),
        "dates": [(t["kind"], t["date"]) for t in statement.get("times", []) if "date" in t],
        "quote": statement["source"].get("quote"),
    }
    if statement["modality"] is None:
        view["constitutive"] = True
    return view


def _hierarchy(doc: dict, party: dict[str, str]) -> dict[str, str]:
    return {
        party[r["key"]]: party[r["sub_class_of"]]
        for r in doc.get("roles", [])
        if r.get("sub_class_of")
    }


FULL_CHECKED = {
    "constitutive_statement",
    "rule.scope",
    "rule.if",
    "neg",
    "fact",
    "judgement",
    "rule.closed",
    "time.date",
    "description",
}


def test_every_full_construct_has_a_round_trip_check():
    full = {name for name, support in COVERAGE.items() if support.level == "full"}
    assert full == FULL_CHECKED


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_full_constructs_come_back(name, doc):
    """Statement by statement, by key: kinds, conditions and their atoms, closed,
    bearers, dates, the role hierarchy and each statement's own quote."""
    back = round_trip(doc)
    assert [i for i in validate(back) if i.level == "error"] == []
    party = {k: v.replace("_", "") for k, v in catala._context(doc).party.items()}  # noqa: SLF001
    back_party = {r["key"]: catala.camel(r["label"]) for r in back.get("roles", [])}
    by_key = {s["key"]: s for s in back["statements"]}
    for statement in _bodies(doc):
        mine = _view(by_key[statement["key"]], back_party)
        want = _view(statement, party)
        if "constitutive" not in want:
            mine.pop("constitutive")
        assert mine == want, statement["key"]
    assert _hierarchy(back, back_party) == _hierarchy(doc, party)


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_reading_the_writers_output_is_a_fixed_point(name, doc):
    """What the reader makes of the writer's output, written and read again, is the same.
    The first pass is lossy (D16); after it nothing more is lost."""
    once = round_trip(doc)
    assert round_trip(once) == once


def test_overrides_come_back_as_relations_of_the_overrider():
    back = round_trip(load_reading("gdpr-art34-3"))
    by_key = {s["key"]: s for s in back["statements"]}
    relation = by_key["art34-3"]["relations"]
    assert relation == [{"type": "override", "target": "art34-1", "inferred": True}]
    assert by_key["art34-3"]["if"] == {
        "op": "atom",
        "kind": "holds",
        "rel": "art34_3_r1",
        "target": "art34-3.r1",
    }


def test_an_override_quote_comes_back_from_the_writers_note():
    doc = cycle_document([("a", "b")])
    doc["statements"][0]["relations"][0] |= {"inferred": False, "source": _quote("a over b")}
    back = round_trip(doc)
    assert back["statements"][0]["relations"] == [
        {"type": "override", "target": "b", "inferred": False, "source": _quote("a over b")}
    ]


def _quote(text: str) -> dict:
    return {"system_source": "http://example.org/act", "ref_id": "Section 1", "quote": text}


def test_a_cycle_of_overrides_comes_back():
    back = round_trip(cycle_document([("a", "b"), ("b", "a")]))
    relations = {
        s["key"]: [r["target"] for r in s.get("relations", [])] for s in back["statements"]
    }
    assert relations == {"a": ["b"], "b": ["a"]}


def test_requirements_parties_and_times_come_back():
    back = round_trip(kitchen_sink())
    s1 = back["statements"][0]
    assert s1["bearer"] == "yes_2" and s1["auxiliary_party"] == "seller"
    assert s1["requirements"] == {"op": "atom", "kind": "fact", "rel": "in", "source": _quote("in")}
    standard = "a standard with no number, which Catala holds as a judgement in the requirements"
    assert s1["times"] == [
        {"kind": "standard", "paraphrase": "promptly", "duration": None, "comment": standard},
        {"kind": "deadline", "paraphrase": "14 day", "duration": _days(14)},
        {"kind": "until", "paraphrase": "|2030-12-31|", "duration": None}
        | {"comment": "Catala states a date here, not a bound", "date": "2030-12-31"},
    ]
    assert s1["action"] == {"text": "s1", "source": _quote("pay the price")}
    assert s1["source"]["quote"] == "# The buyer must pay.\nIn full."


def test_a_description_comes_back_from_the_outputs_docstring():
    doc = kitchen_sink()
    doc["statements"][0]["description"] = 'Pay "in full".\n\nOr else.'
    assert round_trip(doc)["statements"][0]["description"] == doc["statements"][0]["description"]


def test_a_hand_written_outputs_docstring_is_its_description():
    text = (
        "```catala\ndeclaration scope S:\n  input a content boolean\n"
        "  ## Whether the claim is allowed.\n  ## Two lines.\n  output ok content condition\n\n"
        "scope S:\n  rule ok under condition a consequence fulfilled\n```\n"
    )
    assert read(text, "catala")["statements"][0]["description"] == (
        "Whether the claim is allowed.\nTwo lines."
    )


def _days(n: int) -> dict:
    return {"numeric_duration": n, "unit_type": "day"}


def test_what_the_code_does_not_carry_is_not_read_from_comments():
    """Modalities, objects, reparations, terms and alternatives are comments in the
    writer's output, so they do not come back."""
    back = round_trip(kitchen_sink())
    assert all(s["modality"] is None for s in back["statements"])
    assert "terms" not in back
    assert not any("object" in s or "alternatives" in s for s in back["statements"])
    s2 = next(s for s in back["statements"] if s["key"] == "S-2")
    assert "relations" not in s2  # a reparation and an override of an external rule


# --- hand-written Catala ------------------------------------------------------------


HAND_WRITTEN = """\
# The Example Act

Source: https://example.org/act, 2024-01-01, en.

## Declarations

```catala-metadata
declaration enumeration Category:
  -- Small
  -- Large

declaration structure Firm:
  data turnover content money
  data founded content date

declaration scope Eligibility:
  input firm content Firm
  input today content date
  ## Judgement: whether the firm acts in good faith.
  input good_faith content boolean
  input registered content boolean
  input exempt content boolean
  output category content Category
  output eligible condition
  output reportable content boolean
```

## Section 1

A firm is small if its turnover is no more than $1,000,000, and large otherwise.

```catala
scope Eligibility:
  label small definition category
    under condition firm.turnover <= $1,000,000
    consequence equals Small

  label large definition category
    under condition firm.turnover > $1,000,000
    consequence equals Category.Large
```

## Section 2

A registered small firm that acts in good faith is eligible.

```catala
scope Eligibility under condition registered:
  rule eligible
    under condition category with pattern Category.Small and good_faith
    consequence fulfilled
```

## Section 3

But a firm founded less than two years ago is not eligible, unless it is exempt.

```catala
scope Eligibility:
  label young exception rule eligible
    under condition today < firm.founded + 2 year
    consequence not fulfilled

  exception young rule eligible
    under condition exempt
    consequence fulfilled
```

## Section 4

An eligible firm must report from 1 January 2025.

```catala
scope Eligibility:
  definition reportable equals false

  exception definition reportable
    under condition eligible and today >= |2025-01-01|
    consequence equals true
```
"""

ACT = "https://example.org/act"


def _atom(rel: str, section: str, kind: str = "fact") -> dict:
    return {"op": "atom", "kind": kind, "rel": rel, "source": _at(section)}


def _at(section: str, quote: str | None = None) -> dict:
    link = {"system_source": ACT, "ref_id": section}
    return link | {"quote": quote} if quote else link


def _overrides(target: str) -> list[dict]:
    return [{"type": "override", "target": target, "inferred": True}]


def test_hand_written_catala_reads_as_documented():
    doc = lenient(HAND_WRITTEN)
    assert validate(doc) == []
    assert doc["primary_source"] == {
        "same_as": ACT,
        "title": "The Example Act",
        "version_date": "2024-01-01",
        "language": "en",
    }
    small, large, eligible, young, unless, reportable = doc["statements"]
    assert (small["key"], small["action"]["text"]) == ("small", "category is Small")
    assert small["if"] == _atom("firm.turnover <= $1,000,000", "Section 1")
    assert large["action"]["text"] == "category is Large"
    assert eligible["if"] == {
        "op": "and",
        "formulas": [
            _atom("registered", "Section 2"),
            {"op": "atom", "kind": "holds", "rel": "category with pattern Category.Small"}
            | {"target": "small"},
            _atom("good_faith", "Section 2", "judgement"),
        ],
    }
    assert eligible["closed"] is True  # a condition is false when no rule applies
    assert eligible["source"] == _at(
        "Section 2", "A registered small firm that acts in good faith is eligible."
    )
    assert young["if"] == _atom("today < firm.founded + 2 year", "Section 3")
    assert young["action"]["text"] == "eligible is not fulfilled"
    assert young["relations"] == _overrides("eligible")
    assert unless["key"] == "eligible_exception" and unless["relations"] == _overrides("young")
    holds = {"op": "atom", "kind": "holds", "rel": "eligible", "target": "eligible"}
    assert reportable["if"] == {
        "op": "and",
        "formulas": [holds, _atom("today >= |2025-01-01|", "Section 4")],
    }
    assert reportable["closed"] is True  # a default of false


@needs_catala
def test_hand_written_catala_typechecks(tmp_path):
    _typechecks(HAND_WRITTEN, tmp_path)


def test_a_file_with_no_source_line_is_named_by_its_digest():
    text = HAND_WRITTEN.replace("Source: https://example.org/act, 2024-01-01, en.\n", "")
    doc = lenient(text)
    digest = doc["primary_source"]["same_as"]
    assert (
        digest.startswith("ni:///sha-256;") and digest == lenient(text)["primary_source"]["same_as"]
    )
    assert doc["statements"][0]["source"]["system_source"] == digest


def test_two_scopes_prefix_their_keys():
    second = HAND_WRITTEN.replace("Eligibility", "Other").split("## Declarations", 1)[1]
    second = second.replace("Category", "Kind").replace("Firm", "Company")
    doc = lenient(HAND_WRITTEN + second.replace("# The Example Act", ""))
    keys = [s["key"] for s in doc["statements"]]
    assert keys[:2] == ["Eligibility.small", "Eligibility.large"]
    assert "Other.small" in keys


# --- Catala from other authors -------------------------------------------------------


def catala_examples() -> list[str]:
    """Every example, in every dialect: a file in another dialect is pinned as refused."""
    return sorted(p.name for p in EXAMPLES.glob("*.catala_*"))


REFUSED = {
    "section_121.catala_en": (
        "line 11: `output_periods` is an output of type list of Period; the model holds "
        "rules, not computed values (DECISIONS D16)"
    ),
    "section_132.catala_en": (
        "line 12: `gross_profit_percentage` is an output of type decimal; the model holds "
        "rules, not computed values (DECISIONS D16)"
    ),
    "tutorial_end_2_2.catala_en": (
        "line 11: `income_tax` is an output of type money; the model holds rules, not "
        "computed values (DECISIONS D16)"
    ),
    "rozdzial_3.catala_pl": (
        "line 12: this is Polish Catala (`deklaracja`); this reader reads English Catala only"
    ),
    "droit_successions.catala_fr": (
        "line 24: this is French Catala (`déclaration`); this reader reads English Catala only"
    ),
}


def import_entries(log: ImportLog) -> list[dict]:
    """A reading's import entries, by level, with their places in the input and the model."""
    levels = (("lost", log.lost), ("approximated", log.approximated))
    return [{"level": level, **e.to_dict()} for level, entries in levels for e in entries]


def test_at_least_three_examples_are_read():
    assert len(set(catala_examples()) - set(REFUSED)) >= 3


@pytest.mark.parametrize("example", catala_examples())
def test_catala_example_reads_to_pinned_model_or_is_refused(example, update):
    """The model and what the reader could not carry, or the exact refusal."""
    text = (EXAMPLES / example).read_text("utf-8")
    stem = example.rsplit(".", 1)[0]
    if example in REFUSED:
        with pytest.raises(CatalaError) as refused:
            lenient(text)
        assert str(refused.value) == REFUSED[example]
        assert not (EXAMPLES / f"{stem}.model.json").exists()
        return
    log = ImportLog("catala")
    doc = read_catala(text, log)
    assert validate(doc) == []
    check_expected(EXAMPLES / f"{stem}.model.json", model.dump(doc), update)
    check_expected(EXAMPLES / f"{stem}.imports.json", model.dump(import_entries(log)), update)


# Files that typecheck only with Catala's standard library; the tests run `--no-stdlib`.
NEEDS_STDLIB = {"section_121.catala_en", "droit_successions.catala_fr"}


@needs_catala
@pytest.mark.parametrize(
    "example",
    [e for e in catala_examples() if e.endswith(".catala_en") and e not in NEEDS_STDLIB],
)
def test_catala_example_passes_the_checker(example):
    out = run_catala("typecheck", str(EXAMPLES / example))
    assert out.returncode == 0, out.stdout + out.stderr


# --- refusals -----------------------------------------------------------------------


def scope_file(declarations: str, definitions: str, extra: str = "") -> str:
    """A small Catala file: one scope with these variables and definitions."""
    return (
        f"## Law\n\nSome words.\n\n```catala\n{extra}declaration scope S:\n{declarations}\n"
        f"scope S:\n{definitions}\n```\n"
    )


REFUSALS = {
    "money output": (
        scope_file(
            "  input x content money\n  output y content money\n", "  definition y equals x"
        ),
        "line 8: `y` is an output of type money; the model holds rules, not computed values",
    ),
    "computed value in a condition": (
        scope_file(
            "  input x content money\n  internal doubled content money\n  output ok condition\n",
            "  definition doubled equals x * 2\n"
            "  rule ok under condition doubled > $10 consequence fulfilled",
        ),
        "line 13: the condition depends on `doubled`, which is a money value the program computes",
    ),
    "function variable": (
        scope_file(
            "  input x content integer\n  output f content boolean depends on n content integer\n",
            "  definition f of n equals n > x",
        ),
        "line 8: `depends` is outside the subset the reader reads (a variable that is a function)",
    ),
    "states": (
        scope_file(
            "  input x content boolean\n  output b content boolean state one state two\n",
            "  definition b state one equals x\n  definition b state two equals b",
        ),
        "line 8: `state` is outside the subset the reader reads (a variable with states)",
    ),
    "assertion": (
        scope_file(
            "  input x content integer\n  output b content boolean\n",
            "  definition b equals x > 1\n  assertion x > 0",
        ),
        "line 12: `assertion` is outside the subset the reader reads (an assertion is a check",
    ),
    "exists over a list": (
        scope_file(
            "  input xs content list of integer\n  output b content boolean\n",
            "  definition b equals exists x among xs such that x > 2",
        ),
        "line 11: `exists` is outside the subset the reader reads (an `exists` test over a list)",
    ),
    "if then else": (
        scope_file(
            "  input x content boolean\n  input y content boolean\n  output b content boolean\n",
            "  definition b equals if x then y else false",
        ),
        "line 12: `if x then y else false` is not a condition the reader can read",
    ),
    "xor": (
        scope_file(
            "  input x content boolean\n  input y content boolean\n  output b content boolean\n",
            "  definition b equals x xor y",
        ),
        "line 12: `x xor y` is not a condition the reader can read",
    ),
    "sub-scope": (
        scope_file(
            "  inner scope Inner\n  output b content boolean\n",
            "  definition b equals inner.c",
            "declaration scope Inner:\n  output c content boolean\n\n"
            "scope Inner:\n  definition c equals true\n\n",
        ),
        "line 13: `inner` is outside the subset the reader reads (a sub-scope)",
    ),
    "a value that is not yes or no in an exception": (
        scope_file(
            "  input x content boolean\n  input y content boolean\n  output b content boolean\n",
            "  definition b equals x\n"
            "  exception definition b under condition y consequence equals x",
        ),
        "line 13: an exception that gives `b` a value other than yes or no",
    ),
    "a base definition that says no under a condition": (
        scope_file(
            "  input x content boolean\n  output b content boolean\n",
            "  definition b under condition x consequence equals false",
        ),
        "line 11: a definition of `b` the reader cannot read as a condition",
    ),
    "a top-level function": (
        scope_file(
            "  input x content integer\n  output b content boolean\n",
            "  definition b equals x > 1",
            "declaration double content integer depends on n content integer equals n * 2\n\n",
        ),
        "line 6: a top-level declaration (`double`) is outside the subset",
    ),
    "a context variable's definition": (
        scope_file(
            "  context x content boolean\n  output b content boolean\n",
            "  definition x equals true\n  definition b equals x",
        ),
        "line 11: a definition of a context variable is outside the subset",
    ),
    "an enumeration given another variable": (
        scope_file(
            "  input k content Kind\n  output c content Kind\n",
            "  definition c equals k",
            "declaration enumeration Kind:\n  -- A\n  -- B\n\n",
        ),
        "line 15: `c` is given a value other than a constructor of Kind",
    ),
    "an integer output": (
        scope_file(
            "  input x content integer\n  output n content integer\n", "  definition n equals x + 1"
        ),
        "line 8: `n` is an output of type integer",
    ),
    "a match in a condition": (
        scope_file(
            "  input k content Kind\n  output b content boolean\n",
            "  definition b equals match k with pattern\n  -- A: true\n  -- B: false",
            "declaration enumeration Kind:\n  -- A\n  -- B\n\n",
        ),
        "line 15: `match k with pattern -- A: true -- B: false` is not a condition",
    ),
    "a call": (
        scope_file(
            "  input x content boolean\n  output b content boolean\n",
            "  definition b equals negation of x",
        ),
        "line 11: a call of `negation` is outside the subset",
    ),
}


@pytest.mark.parametrize("case", list(REFUSALS))
def test_outside_the_subset_is_refused_with_its_line(case):
    text, message = REFUSALS[case]
    with pytest.raises(CatalaError, match=re.escape(message)):
        read_catala(text)


CHECK_EXEMPT = {"a call"}  # `negation` is the writer's function; this file has none


@needs_catala
@pytest.mark.parametrize("case", sorted(set(REFUSALS) - CHECK_EXEMPT))
def test_every_refused_input_is_valid_catala(case, tmp_path):
    _typechecks(REFUSALS[case][0], tmp_path)


def _typechecks(text: str, tmp_path: Path) -> None:
    path = tmp_path / "input.catala_en"
    path.write_text(text, "utf-8")
    out = run_catala("typecheck", str(path))
    assert out.returncode == 0, out.stdout + out.stderr


def test_a_writer_file_whose_prelude_differs_is_read_as_plain_catala():
    """Without the writer's exact Belnap functions, `all_of` is just a function, and a
    function declaration is outside the subset."""
    text = convert(load_reading("gdpr-art34-3"), "catala").text
    changed = text.replace(
        "else if answers contains Unknown then Unknown\n    else Yes", "else Yes", 1
    )
    with pytest.raises(CatalaError, match=r"a top-level declaration \(`all_of`\)"):
        read_catala(changed)


# --- the command line and the package ------------------------------------------------


def test_cli_reads_catala(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("rules.catala_en").write_text(HAND_WRITTEN, "utf-8")
    # The comparisons are read as facts in words: approximated, so exit 4 (DECISIONS D4).
    assert main(["-f", "catala", "rules.catala_en", "-t", "json", "-o", "out.json"]) == 4
    assert model.load(Path("out.json").read_text("utf-8")) == lenient(HAND_WRITTEN)
    monkeypatch.setattr(sys, "stdin", io.StringIO(HAND_WRITTEN))
    args = ["-f", "catala", "-", "-t", "json", "-o", "stdin.json", "--accept", "approx"]
    assert main(args) == 0


def test_cli_reports_a_refusal_with_its_line(tmp_path, capsys):
    path = tmp_path / "money.catala_en"
    path.write_text(REFUSALS["money output"][0], "utf-8")
    assert main(["-f", "catala", str(path), "-t", "json"]) != 0
    assert "line 8: `y` is an output of type money" in capsys.readouterr().err


def test_importing_panformal_does_not_load_the_reader():
    code = (
        "import sys, panformal; "
        "print([m for m in sys.modules if m.startswith('panformal.formats.catala_')])"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


TEST_SCOPE = """

## Tests

```catala
#[test]
declaration scope CheckEligibility:
  output ok content boolean

scope CheckEligibility:
  definition ok equals true
```
"""


def test_a_test_scope_is_reported_lost_or_refused():
    """A test checks the rules and is not one: logged, never dropped (DECISIONS D21)."""
    log = ImportLog("catala")
    doc = read_catala(HAND_WRITTEN + TEST_SCOPE, log)
    assert doc == lenient(HAND_WRITTEN)
    assert [(e.construct, e.where) for e in log.lost] == [("Catala #[test] scope", "line 87")]
    with pytest.raises(ValueError, match="strict mode"):
        read_catala(HAND_WRITTEN + TEST_SCOPE)


# --- what the reader reads past (DECISIONS D21, D23) -----------------------------------


READ_PAST = """\
# An Act

## Part 1

### Section 2

```catala
## The kinds of firm.
declaration enumeration Kind:
  ## A small one.
  -- Small
  -- Large

declaration scope S:
  input a content boolean
  ## Whether the firm is registered.
  ## It says more here.
  input registered content boolean
  input unused content boolean
  #[debug.print]
  internal total content integer
  internal both condition
  output ok condition

scope S:
  definition total equals 2
  definition both equals a and registered
  rule ok under condition both consequence fulfilled
```
"""


def _entries(text: str) -> list[tuple]:
    log = ImportLog("catala")
    read_catala(text, log)
    levels = (("lost", log.lost), ("approximated", log.approximated))
    return [(level, e.construct, e.where, e.model) for level, es in levels for e in es]


def test_what_the_reader_reads_past_is_reported_with_its_place():
    assert _entries(READ_PAST) == [
        ("lost", "Catala docstring", "line 8", None),
        ("lost", "Catala docstring", "line 10", None),
        ("lost", "Catala docstring", "line 16", ("fact", "statements[0].if.formulas[1]")),
        ("lost", "Catala input", "line 19", None),
        ("lost", "Catala attribute", "line 20", None),
        ("lost", "Catala internal variable", "line 21", None),
        ("approximated", "Catala local definition", "line 27", ("rule.if", "statements[0].if")),
        ("approximated", "Catala heading", "line 28", ("association", "statements[0].source")),
    ]
    with pytest.raises(ValueError, match="strict mode"):
        read_catala(READ_PAST)


def test_an_attribute_after_a_scope_declaration_belongs_to_the_next_one():
    text = READ_PAST.replace(
        "scope S:\n  definition total",
        "#[test]\ndeclaration scope T:\n  output z content boolean\n\nscope S:\n  definition total",
    )
    assert ("lost", "Catala #[test] scope", "line 26", None) in _entries(text)


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("déclaration champ d'application S:", "line 2: this is French Catala (`déclaration`)"),
        ("deklaracja zakres S:", "line 2: this is Polish Catala (`deklaracja`)"),
    ],
)
def test_another_dialect_is_refused_by_name(code, message):
    with pytest.raises(CatalaError, match=re.escape(message + "; this reader reads English")):
        read_catala(f"```catala\n{code}\n  entrée x contenu booléen\n```\n")
