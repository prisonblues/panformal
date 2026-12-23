"""The Lean reader: round trips of the writer's output, hand-written files, and refusals.

The checker tests need Lean (see tests/test_lean.py). They show that every file the
reader refuses compiles against Panformal.Kernel, so each refusal is about the subset
the reader reads, not a mistake in the Lean, and that each hand-written example compiles.
"""

import re
import subprocess
import sys

import pytest
from conftest import FIXTURES, ROOT, fixture_names
from helpers import check_expected, load_reading, outcome_document, scope_document
from test_lean import LEAN_DIR, _awkward, _compile, built_kernel  # noqa: F401 (a fixture)

from panformal import FORMATS, convert, model, read, read_with_imports
from panformal.cli import main
from panformal.constructs import CONSTRUCTS
from panformal.formats.lean import OUTPUT_VERSION
from panformal.formats.lean_read import INDUCTIVES, STRUCTURES, digest, show
from panformal.formats.lean_syntax import LeanError

EXAMPLES = ROOT / "tests" / "lean-examples"
PREAMBLE = "import Panformal.Kernel\nopen Panformal\n\n"


def documents() -> list[tuple[str, dict]]:
    made_up = [("awkward", _awkward()), ("scope", scope_document())]
    made_up.append(("outcomes", outcome_document()))
    return [(name, load_reading(name)) for name in fixture_names()] + made_up


def ids(cases: list[tuple[str, dict]]) -> list[str]:
    return [name for name, _ in cases]


# --- panformal to panformal ----------------------------------------------------------


def test_the_lean_format_reads_and_writes(capsys):
    assert FORMATS["lean"].reader is not None
    main(["--list-formats"])
    assert re.search(r"^lean\s+rw\s", capsys.readouterr().out, re.M)


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_model_to_lean_to_model_is_lossless(name, doc):
    """Every construct, including base, quote prefixes and odd strings, round-trips exactly."""
    result = convert(doc, "lean")
    assert result.report.lossless
    assert read(result.text, "lean") == model.canonical(doc)


@pytest.mark.parametrize("name", fixture_names())
def test_lean_to_model_to_lean_is_byte_identical(name):
    text = (FIXTURES / name / "expected" / "lean" / "output.lean").read_text("utf-8")
    assert convert(read(text, "lean"), "lean").text == text


def test_awkward_document_reads_back_to_the_same_file():
    text = convert(_awkward(), "lean").text
    assert convert(read(text, "lean"), "lean").text == text


def _strip_comments(text: str) -> str:
    """The writer's Lean without its module header comment (the only comment it writes)."""
    from panformal.formats.lean_syntax import parse

    stripped = re.sub(r"^/-!.*?-/\n?", "", text, count=1, flags=re.M | re.S)
    assert parse(stripped).comments == []
    return stripped


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_every_construct_is_read_from_the_code(name, doc):
    """With every comment deleted, the model still comes back identically."""
    text = _strip_comments(convert(doc, "lean").text)
    assert read(text, "lean") == model.canonical(doc)


def test_every_construct_is_full():
    coverage = FORMATS["lean"].coverage
    assert coverage is not None
    assert set(coverage) == set(CONSTRUCTS)
    assert {name for name, support in coverage.items() if support.level != "full"} == set()


def test_a_file_from_another_writer_version_is_refused_by_name():
    text = convert(load_reading("gdpr-art33-1"), "lean").text
    old = text.replace(f"(output version {OUTPUT_VERSION})", "(output version 1)")
    with pytest.raises(LeanError, match="output version 1 of panformal's Lean writer"):
        read(old, "lean")


# --- hand-written files ----------------------------------------------------------------


def examples() -> list[str]:
    return sorted(p.name for p in EXAMPLES.glob("*.lean"))


def import_entries(log) -> list[dict]:
    """A reading's import entries, by level, with their places in the input and the model."""
    levels = (("lost", log.lost), ("approximated", log.approximated))
    return [{"level": level, **e.to_dict()} for level, entries in levels for e in entries]


@pytest.mark.parametrize("example", examples())
def test_lean_example_reads_to_pinned_model(example, update):
    result = read_with_imports((EXAMPLES / example).read_text("utf-8"), "lean")
    expected = EXAMPLES / example.replace(".lean", ".panformal.json")
    check_expected(expected, model.dump(result.doc), update)
    # What the reader could not carry, such as proofs and checks, is pinned too (D21).
    imports = EXAMPLES / example.replace(".lean", ".imports.json")
    check_expected(imports, model.dump(import_entries(result.imports)), update)


@pytest.mark.parametrize("example", examples())
def test_lean_example_writes_and_reads_back_to_the_same_model(example):
    doc = read_with_imports((EXAMPLES / example).read_text("utf-8"), "lean").doc
    assert read(convert(doc, "lean").text, "lean") == doc


@pytest.mark.parametrize("example", examples())
def test_lean_example_compiles(example, built_kernel, tmp_path):  # noqa: F811
    _compile(built_kernel, (EXAMPLES / example).read_text("utf-8"), tmp_path / "Example.lean")


def _statement(extra: str = "", sid: str = "s") -> str:
    return (
        f'def {sid} : Statement := {{\n  id := "{sid}", kind := .obligation, bearer := none,\n'
        f'  action := "act"{extra} }}\n'
    )


def test_a_file_with_no_source_is_named_by_a_digest_of_its_text():
    text = PREAMBLE + _statement()
    doc = read(text, "lean")
    assert doc["primary_source"] == {"same_as": digest(text)}
    assert doc["statements"][0]["source"] == {"system_source": digest(text)}


def test_with_no_document_every_definition_is_read_in_file_order():
    text = PREAMBLE + _statement(sid="b") + _statement(sid="a")
    text += 'def p : Party := .mk "p" "a party" none\n'
    doc = read(text, "lean")
    assert [s["key"] for s in doc["statements"]] == ["b", "a"]
    assert doc["roles"] == [{"key": "p", "label": "a party"}]


def test_a_persons_prose_comments_are_not_read_but_quotes_are():
    text = PREAMBLE + (
        '/-- Plain prose about the rule.\n\nArt. 1: "the words" -/\n'
        'def s : Statement := {\n  id := "s", kind := .obligation, bearer := none,\n'
        "  /- the main action, in my words -/\n"
        '  action := "act",\n'
        "  conditions := some (.and [\n"
        '    /- Art. 1(a): "when it rains" -/ .fact "it rains",\n'
        '    /- just a note -/ .fact "it is cold"]) }\n'
        'def src : Source := { id := "urn:x:act" }\n'
    )
    statement = read(text, "lean")["statements"][0]
    quoted = {"system_source": "urn:x:act", "ref_id": "Art. 1", "quote": "the words"}
    assert statement["source"] == quoted
    assert "source" not in statement["action"]
    rain, cold = statement["if"]["formulas"]
    assert rain["source"] == {"system_source": "urn:x:act", "ref_id": "Art. 1(a)",
                              "quote": "when it rains"}  # fmt: skip
    assert "source" not in cold


def test_a_quote_may_name_another_act_after_its_citation():
    text = PREAMBLE + (
        'def src : Source := { id := "urn:x:act" }\n'
        '/-- Article 4(7), http://data.europa.eu/eli/reg/2016/679/oj: "controller" -/\n'
        'def c : Party := .mk "controller" "controller" none\n'
    )
    result = read_with_imports(text, "lean")
    assert "source" not in result.doc["roles"][0]  # a party's source is a "Defined in" paragraph
    lost = [(e.construct, e.where, e.model) for e in result.imports.lost]
    assert lost == [("Lean comment", "line 5", ("role", "roles[0]"))]
    text = text.replace("/-- Article", "/-- Defined in Article")
    assert read(text, "lean")["roles"][0]["source"] == {
        "system_source": "http://data.europa.eu/eli/reg/2016/679/oj",
        "ref_id": "Article 4(7)",
        "quote": "controller",
    }


def test_a_definition_the_document_does_not_use_is_reported_lost():
    text = PREAMBLE + 'def spare : Cond := .fact "never used"\n' + _statement()
    result = read_with_imports(text, "lean")
    lost = [(e.construct, e.where, e.model) for e in result.imports.lost]
    assert lost == [("Lean def", "line 4", None)]
    with pytest.raises(ValueError, match="strict mode"):
        read(text, "lean")


def test_comments_nothing_reads_are_reported_with_their_place_in_the_model():
    conditions = (
        ', conditions := some (/- Art. 2: "both" -/ .and [\n'
        '    /-- my note on the rain -/ .fact "it rains", .fact "it is cold"])'
    )
    result = read_with_imports(PREAMBLE + _statement(conditions), "lean")
    lost = [(e.construct, e.where, e.model) for e in result.imports.lost]
    assert lost == [
        ("Lean comment", "line 6", ("rule.if", "statements[0].if")),
        ("Lean doc comment", "line 7", ("fact", "statements[0].if.formulas[0]")),
    ]


def test_a_persons_block_comment_prose_is_not_reported():
    text = PREAMBLE + _statement(', conditions := some (/- my note -/ .fact "it rains")')
    assert read_with_imports(text, "lean").imports.empty


def test_quote_comments_on_non_text_fields_and_records_are_reported_lost():
    text = PREAMBLE + (
        'def t : Term := { /- "lost on term" -/ id := "t", term := "term" }\n'
        'def s : Statement := {\n  id := "s", kind := .obligation, bearer := none,\n'
        '  action := "act",\n  /- "lost on conditions" -/ conditions := none }\n'
    )
    result = read_with_imports(text, "lean")
    lost = [(e.construct, e.where, e.model) for e in result.imports.lost]
    assert lost == [
        ("Lean comment", "line 4", ("term", "terms[0]")),
        ("Lean comment", "line 8", ("rule.if", "statements[0].if")),
    ]


def test_deep_party_hierarchy_reads_without_recursion_error():
    depth = 1100
    roles = [
        {
            "key": "p0",
            "label": "party 0",
            "sub_class_of": None,
            "source": {"system_source": "urn:example:deep", "ref_id": "s. 0"},
        }
    ] + [
        {
            "key": f"p{i}",
            "label": f"party {i}",
            "sub_class_of": f"p{i - 1}",
            "source": {"system_source": "urn:example:deep", "ref_id": f"s. {i}"},
        }
        for i in range(1, depth)
    ]
    doc = {
        "profile_version": "0.1",
        "primary_source": {"same_as": "urn:example:deep"},
        "roles": roles,
        "statements": [
            {
                "key": "s1",
                "modality": "obligation",
                "bearer": f"p{depth - 1}",
                "action": {"text": "act"},
                "source": {"system_source": "urn:example:deep"},
            }
        ],
    }
    back = read(convert(doc, "lean", verify=False).text, "lean")
    assert len(back["roles"]) == depth
    assert back["roles"][-1]["sub_class_of"] == f"p{depth - 2}"
    assert back["roles"][-1]["source"] == {
        "system_source": "urn:example:deep",
        "ref_id": f"s. {depth - 1}",
    }


def test_conflicting_legacy_comments_are_logged_not_dropped_or_reinterpreted():
    for comment in ("/-- Jurisdiction: urn:old -/", "/- Jurisdiction: urn:old -/"):
        text = PREAMBLE + (
            f"{comment}\n"
            'def s : Statement := {\n  id := "s", kind := .obligation, bearer := none,\n'
            '  action := "act", jurisdiction := some "urn:new" }\n'
        )
        result = read_with_imports(text, "lean")
        stmt = result.doc["statements"][0]
        assert stmt["jurisdiction"] == "urn:new"
        assert "description" not in stmt
        lost = [(e.construct, e.where, e.model) for e in result.imports.lost]
        assert lost == [("Lean comment", "line 4", ("jurisdiction", "statements[0].jurisdiction"))]

    text = PREAMBLE + (
        "/-- old description -/\n"
        'def s : Statement := {\n  id := "s", kind := .obligation, bearer := none,\n'
        '  action := "act", description := some "new" }\n'
    )
    result = read_with_imports(text, "lean")
    assert result.doc["statements"][0]["description"] == "new"
    assert [(e.construct, e.where, e.model) for e in result.imports.lost] == [
        ("Lean doc comment", "line 4", ("description", "statements[0].description"))
    ]
    assert "`description` is set as data" in result.imports.lost[0].detail


def test_quote_comments_on_source_fields_and_inside_source_link_are_logged():
    text = PREAMBLE + (
        'def s : Statement := {\n  id := "s", kind := .obligation, bearer := none,\n'
        '  action := "act",\n'
        '  /- "lost1" -/\n  actionSource := some { quote := some "data" },\n'
        '  /- "lost2" -/\n  objectSource := none,\n'
        '  source := some {\n    /- "lost3" -/\n    ref := some "Art. 1" } }\n'
    )
    result = read_with_imports(text, "lean")
    lost = [(e.construct, e.where, e.model) for e in result.imports.lost]
    assert lost == [
        ("Lean comment", "line 7", ("association", "statements[0].action.source")),
        ("Lean comment", "line 9", ("association", "statements[0].object.source")),
        ("Lean comment", "line 12", ("association", "statements[0].source")),
    ]


def test_shared_source_link_helper_is_reachable_and_empty_ref_id_round_trips():
    text = PREAMBLE + (
        'def shared : SourceLink := { ref := some "", quote := some "quoted" }\n'
        + _statement(", source := some shared", "a")
        + _statement(", actionSource := some shared", "b")
    )
    result = read_with_imports(text, "lean")
    assert result.imports.empty
    assert result.doc["statements"][0]["source"]["ref_id"] == ""
    assert result.doc["statements"][1]["action"]["source"]["ref_id"] == ""
    assert read(convert(result.doc, "lean").text, "lean") == result.doc


def test_string_escapes_are_read_as_lean_reads_them():
    action = r"say \"hi\"\u00a0now\\then \x41\tdone, \
        joined"
    doc = read(PREAMBLE + _statement().replace('"act"', f'"{action}"'), "lean")
    assert doc["statements"][0]["action"]["text"] == 'say "hi"\u00a0now\\then A\tdone, joined'


def test_raw_strings_and_qualified_names_are_read():
    text = PREAMBLE + _statement(', conditions := some (Panformal.Cond.fact r#"a "b""#)')
    atom = read(text, "lean")["statements"][0]["if"]
    assert atom == {"op": "atom", "kind": "fact", "rel": 'a "b"'}


def test_decimals_are_exact():
    bound = '{ kind := .period, text := "t", bound := some ⟨⟨125, 2⟩, .week⟩ }'
    doc = read(PREAMBLE + _statement(f", timing := [{bound}]"), "lean")
    assert doc["statements"][0]["times"][0]["duration"] == {
        "numeric_duration": 1.25,
        "unit_type": "week",
    }


def test_theorems_examples_and_eval_are_skipped():
    text = (
        PREAMBLE
        + _statement()
        + (
            "theorem t : s.applies {} = .true := by\n  simp [Statement.applies]\n\n"
            "example : (2.5 : Float) > 1 := by native_decide\n"
            '#eval s!"{s.id} has {s.timing.length} items"\n'
        )
    )
    result = read_with_imports(text, "lean")
    assert [s["key"] for s in result.doc["statements"]] == ["s"]
    lost = [(e.construct, e.where) for e in result.imports.lost]
    assert lost == [
        ("Lean theorem", "line 7"),
        ("Lean example", "line 10"),
        ("Lean #eval", "line 11"),
    ]
    with pytest.raises(ValueError, match="strict mode"):
        read(text, "lean")


def test_cli_reads_lean(tmp_path, capsys):
    path = tmp_path / "rules.lean"
    path.write_text(PREAMBLE + _statement(), "utf-8")
    assert main(["-f", "lean", str(path), "-t", "json"]) == 0
    assert '"key": "s"' in capsys.readouterr().out


def test_importing_panformal_does_not_load_the_reader():
    code = "import sys, panformal; print('panformal.formats.lean_read' in sys.modules)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.stdout.strip() == "False", done.stderr


# --- the kernel's types ---------------------------------------------------------------


def _kernel() -> str:
    return (LEAN_DIR / "Panformal" / "Kernel.lean").read_text("utf-8")


def test_the_readers_structures_match_the_kernel():
    found = {}
    for name, body in re.findall(r"^structure (\w+) where\n((?:  .*\n)+)", _kernel(), re.M):
        lines = [line for line in body.split("\n") if re.match(r"  \w+ :", line)]
        found[name] = [re.match(r"  (\w+) : (.+?)(?: :=|$)", line).groups() for line in lines]
    found.pop("Inputs")  # what a person supplies to evaluate a statement, not data
    expected = {n: [(f, show(t)) for f, t, _ in fields] for n, fields in STRUCTURES.items()}
    assert found == expected


def test_the_readers_inductives_match_the_kernel():
    found = {}
    pattern = r"^inductive (\w+) where\n((?:  \|.*\n)+)"
    for name, body in re.findall(pattern, _kernel(), re.M):
        ctors = {}
        for ctor in re.split(r"\s*\|\s*", body.strip())[1:]:
            head, *args = re.findall(r"^\w+|\(\w+ : ([^)]+)\)", ctor)
            ctors[re.match(r"\w+", ctor).group()] = tuple(a for a in args if a)
        found[name] = ctors
    found.pop("Belnap")  # values of an evaluation, not data
    expected = {n: {c: tuple(map(show, a)) for c, a in cs.items()} for n, cs in INDUCTIVES.items()}
    expected.pop("Bool")
    assert found == expected


# --- refusals ------------------------------------------------------------------------

TWO = _statement(sid="a") + _statement(sid="b")
READING = '⟨"{id}", {primary}, "{question}", "an answer", {sid}⟩'


def _ambiguous(ids_: tuple[str, ...], questions: tuple[str, ...]) -> str:
    readings = [
        READING.format(id=i, primary="true" if k == 0 else "false", question=q, sid=s)
        for k, (i, q, s) in enumerate(zip(ids_, questions, ("a", "b"), strict=False))
    ]
    return TWO + f'def amb : Ambiguous := ⟨"amb", [{", ".join(readings)}], none, none⟩\n'


# Each is valid Lean against the kernel (test_what_the_reader_refuses_compiles), and
# outside what the reader reads.
REFUSED = {
    "parameters": ("def f (x : String) : Cond := .fact x\n", "parameters"),
    "no type": ('def c := Cond.fact "a"\n', "a definition without a type"),
    "interpolation": ('def c : Cond := .fact s!"a {1}"\n', "an interpolated string"),
    "append": ('def c : Cond := .fact ("a" ++ "b")\n', "`\\+\\+`"),
    "arithmetic": ("def d : Date := ⟨2020, 2 * 3, 1⟩\n", "`\\*` is outside"),
    "if": ('def c : Cond := if true then .fact "a" else .fact "b"\n', "`if`"),
    "let": ('def c : Cond := let x := "a"; .fact x\n', "`let`"),
    "fun": ("def c : String → Cond := fun x => .fact x\n", "`→`"),
    "pipe": ('def c : Cond := .not <| .fact "a"\n', "`<\\|`"),
    "tactic": ('def c : Cond := by exact .fact "a"\n', "tactics"),
    "local where": ('def c : Cond := x\n  where x : Cond := .fact "a"\n', "`where`"),
    "function call": ("def t : String := toString 5\n", "found an application"),
    "projection": (_statement() + "def t : String := s.action\n", "`s.action` is not defined"),
    "structure": ("structure Extra where\n  x : Nat\n", "`structure` is outside"),
    "instance": (
        'instance : Inhabited Term := ⟨{ id := "t", term := "t" }⟩\n',
        "`instance` is outside",
    ),
    "abbrev": ('abbrev c : Cond := .fact "a"\n', "`abbrev` is outside"),
    "private": ('private def c : Cond := .fact "a"\n', "`private` is outside"),
    "set_option": ("set_option maxRecDepth 2000\n", "`set_option` is outside"),
    "attribute": ('@[reducible] def c : Cond := .fact "a"\n', "found `@\\[`"),
    "inputs": ("def i : Inputs := {}\n", "type Inputs is not data"),
    "named arguments": (
        'def p : Party := Party.mk (id := "a") (label := "b") (parent := none)\n',
        "expected `\\)`",
    ),
    "empty and": (_statement(", conditions := some (.and [])"), "empty `.and \\[\\]`"),
    "closed without conditions": (
        _statement(", conditionsClosed := true"),
        "conditionsClosed := true needs conditions",
    ),
    "statement id": (
        _statement().replace('id := "s"', 'id := "has space"'),
        "'has space' is not a model key",
    ),
    "statement id twice": (_statement() + _statement(sid="t").replace('"t"', '"s"'), "twice"),
    "one reading": (
        _statement(sid="a")
        + 'def amb : Ambiguous := ⟨"amb", [⟨"r1", true, "q", "x", a⟩], none, none⟩\n',
        "at least two readings",
    ),
    "reading ids": (_ambiguous(("first", "second"), ("q", "q")), 'must have the id "r1"'),
    "reading questions": (_ambiguous(("r1", "r2"), ("q", "another q")), "share their question"),
    "text basis without a quote": (
        _statement(sid="a")
        + _statement(', relations := [{ type := .overrides, target := "a", basis := .text }]', "b"),
        "basis := .text needs a quote",
    ),
    "unknown target": (
        _statement(', conditions := some (.reference "x" "nowhere")'),
        "'nowhere' is not a statement id",
    ),
    "time with neither bound nor reason": (
        _statement(', timing := [{ kind := .standard, text := "soon" }]'),
        "needs a boundReason",
    ),
    "time with bound and reason": (
        _statement(
            ', timing := [{ kind := .deadline, text := "t", bound := some ⟨3, .day⟩,'
            ' boundReason := some "why" }]'
        ),
        "a bound or a boundReason, not both",
    ),
    "two documents": (
        'def src : Source := { id := "urn:x" }\n'
        "def d1 : Document := { source := src }\ndef d2 : Document := { source := src }\n",
        "one Document",
    ),
    "two sources": (
        'def s1 : Source := { id := "urn:x" }\ndef s2 : Source := { id := "urn:y" }\n',
        "one Source",
    ),
    "source id": ('def src : Source := { id := "my act" }\n', "not an absolute IRI"),
    "source version": (
        'def src : Source := { id := "urn:x", version := "May 2020" }\n',
        "YYYY-MM-DD",
    ),
    "party clash": (
        'def p : Party := .mk "p" "one" none\ndef q : Party := .mk "p" "two" none\n',
        "two different parties",
    ),
    "unlisted statement": (
        TWO + 'def d : Document := { source := { id := "urn:x" }, norms := [.single a] }\n',
        "`b` is defined but is not in the Document",
    ),
    "inexact decimal": (
        _statement(
            ', timing := [{ kind := .period, text := "t",'
            " bound := some ⟨⟨90071992547409931, 1⟩, .week⟩ }]"
        ),
        "cannot be represented without loss",
    ),
    "explicit document repeats reading as norm": (
        _ambiguous(("r1", "r2"), ("q", "q")) + 'def d : Document := { source := { id := "urn:x" },'
        " norms := [.single a, .ambiguous amb] }\n",
        "the statement id 'a' is used twice",
    ),
    "duplicate defined in": (
        '/-- Defined in Art. 1: "a"\n\nDefined in Art. 2: "b" -/\n'
        'def p : Party := .mk "p" "p" none\n' + _statement(),
        "more than one `Defined in` paragraph",
    ),
    "duplicate jurisdiction": (
        "/-- Jurisdiction: urn:a\n\nJurisdiction: urn:b -/\n" + _statement(),
        "more than one jurisdiction paragraph",
    ),
    "prefix without quote": (
        _statement(', source := some { quotePrefix := some "before" }'),
        "quotePrefix needs a quote",
    ),
    "empty quote": (
        _statement(', source := some { quote := some "" }'),
        "quote cannot be empty",
    ),
    "objectSource without object": (
        _statement(", objectSource := some {}"),
        "objectSource needs object",
    ),
    "sourced non-atom": (
        _statement(', conditions := some (.sourced {} (.and [.fact "a"]))'),
        "wraps a condition atom",
    ),
    "double sourced party": (
        'def p : Party := .sourced (.sourced (.mk "p" "p" none) {}) {}\n' + _statement(),
        "wrapped in `\\.sourced` twice",
    ),
    "empty description": (
        _statement(', description := some ""'),
        "description cannot be empty",
    ),
    "empty base": (
        'def d : Document := { base := some "", source := { id := "urn:x" } }\n',
        "base cannot be empty",
    ),
    "other import": ("", "only Panformal.Kernel is read"),
}


def _refused_file(case: str) -> str:
    if case == "other import":
        return "import Panformal.Kernel\nimport Lean\nopen Panformal\n\n" + _statement()
    return PREAMBLE + REFUSED[case][0]


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_reader_refuses_what_it_does_not_read(case):
    with pytest.raises(LeanError, match=REFUSED[case][1]):
        read(_refused_file(case), "lean")


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_what_the_reader_refuses_compiles(case, built_kernel, tmp_path):  # noqa: F811
    _compile(built_kernel, _refused_file(case), tmp_path / "Refused.lean")


def test_refusals_name_the_line():
    text = PREAMBLE + _statement() + _statement(", conditions := some (.and [])", "t")
    with pytest.raises(LeanError, match=r"^Lean line 9: "):
        read(text, "lean")


# Not Lean at all, or not Lean the kernel accepts: the reader refuses them too.
REJECTED = {
    "used before it is defined": (
        _statement(", conditions := some c") + 'def c : Cond := .fact "a"\n',
        "`c` is used before it is defined",
    ),
    "decimal literal": ("def d : Decimal := 2.5\n", "no decimal literals"),
    "unclosed comment": ("/- never closed\n", "comment is not closed"),
    "bad escape": ('def s : String := "\\q"\n', "no string escape"),
    "no import": (None, "starts with `import Panformal.Kernel`"),
    "constructor as an option": (
        _statement(', conditions := .fact "a"'),
        "Lean does not coerce `.fact` to Option Cond",
    ),
    "structure as an option": (
        _statement(', timing := [{ kind := .deadline, text := "t", bound := ⟨3, .day⟩ }]'),
        "does not coerce ⟨…⟩ to Option Bound",
    ),
    "field left of the first": (
        'def t : Term := { id := "t",\n  term := "a term" }\n',
        "starts left of the first field",
    ),
}


@pytest.mark.parametrize("case", sorted(REJECTED))
def test_reader_refuses_what_lean_rejects(case):
    body, message = REJECTED[case]
    text = "open Panformal\n" + _statement() if body is None else PREAMBLE + body
    with pytest.raises(LeanError, match=message):
        read(text, "lean")


@pytest.mark.parametrize("case", sorted(REJECTED))
def test_lean_rejects_it_too(case, built_kernel, tmp_path):  # noqa: F811
    body = REJECTED[case][0]
    text = "open Panformal\n" + _statement() if body is None else PREAMBLE + body
    path = tmp_path / "Rejected.lean"
    path.write_text(text, "utf-8")
    done = subprocess.run(
        [built_kernel, "env", "lean", str(path)], cwd=LEAN_DIR, capture_output=True, text=True
    )
    assert done.returncode != 0, done.stdout


def test_the_lexers_runs_are_the_character_tests_they_replaced():
    """The lexer takes runs of identifier characters and of spaces with one regex each
    (D27). They must take exactly what `_ident_rest` and `isspace` take, at every code
    point."""
    from panformal.formats.lean_syntax import IDENT_REST, SPACE, _ident_rest

    differ = [
        c
        for c in map(chr, range(0x110000))
        if bool(IDENT_REST.fullmatch(c)) != _ident_rest(c)
        or bool(SPACE.fullmatch(c)) != c.isspace()
    ]
    assert differ == []
