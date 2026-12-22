"""The s(CASP) reader: round trips of the writer's output, hand-written programs, published
programs, and refusals (docs/DECISIONS.md D17).

The checker test needs the `scasp` solver (see tests/test_scasp.py); it shows that each
program the reader refuses is s(CASP) that loads, so a refusal is about the subset.
"""

import re
import subprocess
from pathlib import Path

import pytest
from conftest import ROOT, fixture_names
from helpers import check_expected, load_reading, outcome_document, scope_document
from test_scasp import SOLVER, kitchen_sink, needs_solver

from panformal import FORMATS, convert, model, read, validate
from panformal.cli import main
from panformal.constructs import occurrences
from panformal.formats import scasp
from panformal.formats.scasp_read import parse_link
from panformal.formats.scasp_read import read as read_scasp
from panformal.formats.scasp_syntax import Atom, Compound, Num, ScaspError, Str, Var, parse
from panformal.report import ImportLog

EXAMPLES = ROOT / "tests" / "scasp-examples"
COVERAGE = FORMATS["scasp"].coverage


def described() -> dict:
    """The kitchen sink with descriptions, and a constitutive statement with a bearer."""
    doc = kitchen_sink()
    doc["statements"][0]["description"] = "The buyer pays.\nIt's 'quoted' \\ too."
    constitutive = next(s for s in doc["statements"] if s.get("modality", "") is None)
    constitutive |= {"bearer": doc["roles"][0]["key"], "description": "A status."}
    return doc


def documents() -> list[tuple[str, dict]]:
    return [(name, load_reading(name)) for name in fixture_names()] + [
        ("kitchen-sink", kitchen_sink()),
        ("described", described()),
        ("scope", scope_document()),
        ("outcomes", outcome_document()),
    ]


def ids(cases: list[tuple[str, dict]]) -> list[str]:
    return [name for name, _ in cases]


def full_view(doc: dict) -> dict:
    """What the code carries: the model without provenance, which is in comments
    (`partial`), and without `base`, which the writer does not carry."""

    def strip(value):
        if isinstance(value, dict):
            dropped = ("source", "is_defined_by", "jurisdiction", "base")
            return {k: strip(v) for k, v in value.items() if k not in dropped}
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value

    return strip(model.canonical(doc))


def strip_comments(text: str) -> str:
    return "\n".join(line for line in text.split("\n") if not line.startswith("%"))


# --- panformal's own output -------------------------------------------------------


def test_the_scasp_format_reads_and_writes(capsys):
    main(["--list-formats"])
    assert re.search(r"^scasp\s+rw\s", capsys.readouterr().out, re.M)


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_own_output_reads_back_and_writes_the_same_bytes(name, doc):
    text = convert(doc, "scasp").text
    back = read(text, "scasp")
    assert convert(back, "scasp").text == text
    assert full_view(back) == full_view(doc)


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_full_constructs_survive_without_any_comment(name, doc):
    """Without comments a relation the text states has no quote, so the model fails
    validation (convert.read refuses it), but the code alone gives every full construct."""
    back = read_scasp(strip_comments(convert(doc, "scasp").text))
    assert full_view(back) == full_view(doc)


def test_every_full_construct_is_in_a_round_trip_document():
    """full_view keeps every construct the table marks full, so each must occur somewhere."""
    full = {name for name, support in COVERAGE.items() if support.level == "full"}
    seen = {construct for _, doc in documents() for construct, _ in occurrences(doc)}
    assert full <= seen


def merged_sources(doc: dict) -> dict:
    """The model as the writer keeps it: one input per kind, words and target, carrying the
    source of its first occurrence (statements in order, alternatives first, then the
    conditions and the requirements, depth first)."""
    doc = model.canonical(doc)
    doc.pop("base", None)
    first: dict[tuple, dict | None] = {}

    def node(formula: dict) -> None:
        if formula["op"] != "atom":
            for child in formula["formulas"]:
                node(child)
            return
        key = (formula["kind"], formula["rel"], formula.get("target"))
        source = first.setdefault(key, formula.get("source"))
        formula.pop("source", None)
        if source is not None:
            formula["source"] = source

    def statement(item: dict) -> None:
        for alternative in item.get("alternatives", []):
            statement(alternative["statement"])
        for field in ("scope", "if", "requirements"):
            if item.get(field):
                node(item[field])

    for item in doc["statements"]:
        statement(item)
    return model.canonical(doc)


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_provenance_comments_come_back_except_where_inputs_merge(name, doc):
    """Comments in the writer's regular form give back every source link, except that a
    condition used in several places is one input, with the first place's source."""
    assert read(convert(doc, "scasp").text, "scasp") == merged_sources(doc)


def test_provenance_comment_forms():
    src = "http://example.org/act"
    assert parse_link(' Article 1: "a: "b""', src) == {
        "system_source": src,
        "ref_id": "Article 1",
        "quote": 'a: "b"',
    }
    assert parse_link(' "a, http://x.org: y"', src) == {
        "system_source": src,
        "quote": "a, http://x.org: y",
    }
    other = parse_link(' Article 4(1), point (1), http://x.org/oj: "q"', src)
    assert other == {
        "system_source": "http://x.org/oj",
        "ref_id": "Article 4(1), point (1)",
        "quote": "q",
    }
    assert parse_link(" http://x.org/oj", src) == {"system_source": "http://x.org/oj"}
    assert parse_link(' A: "q" (after "p ")', src) == {
        "system_source": src,
        "ref_id": "A",
        "quote": "q",
        "prefix": "p ",
    }


def art34() -> str:
    return convert(load_reading("gdpr-art34-3"), "scasp").text


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("statement('art34-1', obligation).", "statement('art34-1', permission)."),
        ("met('art34-1') :- judgement(", "met('art34-1') :- fact("),
        ("-applies('art34-1') :- ab('art34-1').\n", ""),
        ("choose(nothing).", "choose(nothing).\nextra(clause)."),
    ],
    ids=["kind", "input-kind", "rule-removed", "clause-added"],
)
def test_own_output_edited_after_writing_is_refused(old, new):
    edited = art34().replace(old, new, 1)
    assert edited != art34()
    with pytest.raises(
        ScaspError, match="edited after it was written|no may/2 rule|is a judgement input"
    ):
        read_scasp(edited)


def test_an_edit_names_another_output_version():
    current = f"(output version {scasp.OUTPUT_VERSION})"
    edited = art34().replace(current, "(output version 2)", 1)
    edited = edited.replace("-applies('art34-1') :- ab('art34-1').\n", "", 1)
    with pytest.raises(
        ScaspError, match=f"names output version 2; this reader reads {scasp.OUTPUT_VERSION}"
    ):
        read_scasp(edited)


def test_a_consistent_edit_of_the_facts_reads():
    """An action's words reach the code only in action/2, so editing them is consistent."""
    old = "action('art34-1', 'communicate the personal data breach to the data subject')"
    edited = art34().replace(old, "action('art34-1', 'tell the data subject')", 1)
    back = read_scasp(edited)
    assert back["statements"][0]["action"]["text"] == "tell the data subject"


# --- the syntax ---------------------------------------------------------------------


def test_terms_quoted_atoms_numbers_and_comments():
    text = (
        "% a comment\n"
        "p('it''s', 'a\\x41\\b\\u00e9', \"s\", 0'a, -3, 1.5e3, X, _).  /* block\n comment */\n"
        "q:-r,not -s.\n"
        "#pred t(X) :: '@(X) is t'.\n"
    )
    first, second, third = parse(text)
    assert first.comments == (" a comment",)
    p = first.term
    assert p == Compound(
        "p",
        (
            Atom("it's"),
            Atom("aAbé"),
            Str("s"),
            Num("0'a"),
            Num("-3"),
            Num("1.5e3"),
            Var("X"),
            Var("_"),
        ),
    )
    q = second.term
    not_s = Compound("not", (Compound("-", (Atom("s"),)),))
    assert q == Compound(":-", (Atom("q"), Compound(",", (Atom("r"), not_s))))
    pred = Compound("pred", (Compound("::", (Compound("t", (Var("X"),)), Atom("@(X) is t"))),))
    assert third.term == Compound("#", (pred,))
    assert third.line == 5


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("p(X :- q.\n", "line 1: expected"),
        ("p.\n\nq('a\n", "line 3: a quoted text runs over a line end"),
        ("p :- q /* open\n", "never closed"),
        ("p :- q\n", "expected an operator or the end of a clause"),
    ],
)
def test_text_that_is_not_prolog_is_refused_with_its_line(text, message):
    with pytest.raises(ScaspError, match=re.escape(message)):
        parse(text)


# --- hand-written programs ----------------------------------------------------------

HAND_WRITTEN = """\
% Who may vote: a made-up rule with an exception and a judgement.
:- use_module(library(scasp)).
#pred may_vote(X) :: '@(X) may vote'.
#pred citizen(X) :: '@(X:person) is a citizen'.
#pred ab(X) :: '@(X) is excluded'.
#abducible resident(X).

may_vote(X) :- citizen(X), adult(X), not ab(X).
ab(X) :- detained(X).
ab(X) :- -resident(X).
adult(X) :- of_age(X), not -adult(X).
-adult(X) :- under_guardianship(X).
citizen(X) :- resident(X), well_settled(X).
citizen(alice).
well_settled(X) :- not unsettled(X).
unsettled(X) :- not well_settled(X).

?- may_vote(alice).
"""


def test_hand_written_program_reads_as_documented():
    log = ImportLog("scasp")
    doc = read_scasp(HAND_WRITTEN, log)
    assert validate(doc) == []
    assert [e.construct for e in log.approximated] == ["s(CASP) variable"]
    assert [e.construct for e in log.lost] == ["s(CASP) query"]
    source = doc["primary_source"]["same_as"]
    assert source.startswith("ni:///sha-256;") and doc == read_scasp(
        HAND_WRITTEN, ImportLog("scasp")
    )
    statements = {s["key"]: s for s in doc["statements"]}
    assert list(statements) == [
        "may_vote",
        "ab.1",
        "ab.2",
        "adult",
        "neg_adult",
        "citizen.1",
        "citizen.2",
    ]
    vote = statements["may_vote"]
    assert vote["action"] == {"text": "X may vote"} and vote["modality"] is None
    citizen = [
        {"op": "atom", "kind": "holds", "rel": "X is a citizen", "target": "citizen.1"},
        {"op": "atom", "kind": "holds", "rel": "X is a citizen", "target": "citizen.2"},
    ]
    adult = {"op": "atom", "kind": "holds", "rel": "adult(X)", "target": "adult"}
    assert vote["if"] == {"op": "and", "formulas": [{"op": "or", "formulas": citizen}, adult]}
    assert vote["closed"] is True  # the only rule for may_vote/1: s(CASP) closes it
    override = {"type": "override", "target": "may_vote", "inferred": True}
    assert statements["ab.1"]["relations"] == [override]
    resident = {"op": "atom", "kind": "fact", "rel": "resident(X)"}
    assert statements["ab.2"]["if"] == {"op": "neg", "formulas": [resident]}
    assert "closed" not in statements["ab.2"]  # ab/1 has two rules
    assert statements["neg_adult"]["relations"] == [
        {"type": "override", "target": "adult", "inferred": True}
    ]
    assert statements["adult"]["if"] == {"op": "atom", "kind": "fact", "rel": "of_age(X)"}
    settled = {"op": "atom", "kind": "judgement", "rel": "well_settled(X)"}
    assert statements["citizen.1"]["if"] == {"op": "and", "formulas": [resident, settled]}
    assert statements["citizen.2"]["action"] == {"text": "alice is a citizen"}
    assert "if" not in statements["citizen.2"]


def test_a_literal_names_only_the_clauses_its_arguments_match():
    doc = read_scasp("p(a) :- x.\np(b) :- y.\nq :- p(b).\nr(Z) :- p(Z).\n", ImportLog("scasp"))
    by_key = {s["key"]: s for s in doc["statements"]}
    assert by_key["q"]["if"]["target"] == "p.2"
    assert [f["target"] for f in by_key["r"]["if"]["formulas"]] == ["p.1", "p.2"]


def test_an_abducible_with_rules_is_an_input_or_a_rule():
    doc = read_scasp("#abducible p.\np :- q.\nr :- p.\n")
    r = doc["statements"][1]
    assert r["if"] == {
        "op": "or",
        "formulas": [
            {"op": "atom", "kind": "fact", "rel": "p"},
            {"op": "atom", "kind": "holds", "rel": "p", "target": "p"},
        ],
    }
    assert "closed" not in doc["statements"][0]  # p may also be assumed


def test_the_cli_reads_a_hand_written_program(tmp_path):
    source = tmp_path / "vote.pl"
    source.write_text(HAND_WRITTEN, "utf-8")
    out = tmp_path / "vote.panformal.json"
    assert main(["-f", "scasp", str(source), "-t", "json", "-o", str(out)]) == 3
    assert main(["-f", "scasp", str(source), "-t", "json", "-o", str(out), "--accept", "loss"]) == 0
    assert model.load(out.read_text("utf-8")) == read_scasp(HAND_WRITTEN, ImportLog("scasp"))
    assert main(["-f", "scasp", str(source), "-t", "json", "--strict"]) == 1


REFUSED = {
    "arithmetic": (
        "p(X) :- q(X), X #> 3.\nq(5).\n?- p(X).\n",
        r"line 1: arithmetic or a comparison \(#>\)",
    ),
    "is": ("p(Y) :- q(X), Y is X + 1.\nq(1).\n?- p(Y).\n", r"arithmetic or a comparison \(is\)"),
    "disequality": ("p(X) :- q(X), X \\= a.\nq(b).\n?- p(X).\n", r"comparison \(\\=\)"),
    "list": ("p(X) :- q([X, b]).\nq([a, b]).\n?- p(X).\n", "line 1: a list used as data"),
    "member": ("p(X) :- q(Y), member(X, Y).\nq(a).\n?- p(X).\n", "the built-in member/2"),
    "cut": ("p :- q, !.\nq.\n?- p.\n", "line 1: a cut"),
    "assert": ("p :- assert(q).\n?- p.\n", r"the built-in assert/1"),
    "findall": ("p(L) :- findall(X, q, L).\nq.\n?- p(L).\n", r"the built-in findall/3"),
    "compound": ("p :- says(a, q(b)).\nsays(a, q(b)).\n?- p.\n", "a compound term as an argument"),
    "string": ('p :- q("text").\nq("text").\n?- p.\n', "a string"),
    "constraint": ("p :- q.\n:- p, r.\nq.\nr.\n?- q.\n", "line 2: the directive or constraint"),
    "include": ("#include('other.pl').\np.\n?- p.\n", "line 1: the directive #include"),
    "not-minus-input": ("p :- not -q.\n?- p.\n", "not -q on an input"),
}


# Not s(CASP) at all: the solver reports an invalid predicate. The reader refuses them too.
NOT_SCASP = {
    "disjunction": ("p :- q ; r.\nq.\nr.\n?- p.\n", r"a disjunction or condition \(;\)"),
    "variable-goal": ("p(X) :- X.\n?- p(q).\n", "a goal that is not a predicate"),
}


@pytest.mark.parametrize("case", sorted(REFUSED | NOT_SCASP))
def test_outside_the_subset_is_refused_with_its_line(case):
    program, message = (REFUSED | NOT_SCASP)[case]
    with pytest.raises(ScaspError, match=message):
        read_scasp(program)


@needs_solver
@pytest.mark.parametrize("case", sorted(REFUSED))
def test_each_refused_program_is_valid_for_the_solver(case, tmp_path: Path):
    """Each refused program loads and answers its query in the solver. A cut, assert/1 or
    member/2 is an ordinary predicate there, which the solver warns is undefined."""
    (tmp_path / "other.pl").write_text("q.\n", "utf-8")
    path = tmp_path / "refused.pl"
    path.write_text(REFUSED[case][0], "utf-8")
    out = subprocess.run(
        [SOLVER, "-n1", str(path)],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=tmp_path,
        stdin=subprocess.DEVNULL,
    )
    assert out.returncode == 0 and "ERROR" not in out.stderr, out.stderr


# --- published programs -------------------------------------------------------------


def examples() -> list[str]:
    return sorted(p.stem for p in EXAMPLES.glob("*.pl"))


@pytest.mark.parametrize("example", examples())
def test_published_program_reads_to_pinned_model_or_refusal(example, update):
    text = (EXAMPLES / f"{example}.pl").read_text("utf-8")
    log = ImportLog("scasp")
    try:
        doc = read_scasp(text, log)
    except ScaspError as error:
        check_expected(EXAMPLES / f"{example}.refused.txt", f"{error}\n", update)
        assert not (EXAMPLES / f"{example}.model.json").exists()
        return
    assert validate(doc) == []
    check_expected(EXAMPLES / f"{example}.model.json", model.dump(doc), update)
    assert not (EXAMPLES / f"{example}.refused.txt").exists()
    # Queries and variables are logged, never dropped silently (DECISIONS D21).
    assert {e.construct for e in log.lost} <= {"s(CASP) query"}
    assert {e.construct for e in log.approximated} <= {"s(CASP) variable"}


@needs_solver
@pytest.mark.parametrize("example", [e for e in examples() if e != "r34"])
def test_published_program_loads_in_the_solver(example):
    """r34.pl includes a file not vendored here; the rest load as they are."""
    out = subprocess.run(
        [SOLVER, "-n1", str(EXAMPLES / f"{example}.pl")],
        capture_output=True,
        text=True,
        timeout=120,
        stdin=subprocess.DEVNULL,
    )
    assert "Syntax error" not in out.stderr, out.stderr


def test_the_word_run_is_the_character_test_it_replaced():
    """The lexer takes a run of word characters with one regex (D27). It must take
    exactly the characters for which `isalnum() or == "_"` holds, at every code point."""
    from panformal.formats.scasp_syntax import WORD

    differ = [
        c for c in map(chr, range(0x110000)) if bool(WORD.fullmatch(c)) != (c.isalnum() or c == "_")
    ]
    assert differ == []
