"""Every `full` in every coverage table is true (DECISIONS D22).

A writer's table says `full` only when a reader can get the construct back exactly. This
test makes that checkable for every format that reads and writes, and every construct:
documents built to be awkward (keys that differ from labels, characters each format
treats specially, reserved words, every construct) go model -> format -> model, and every
place that changes must be accounted for by the loss report under the strict rule of
test_chains (the construct that owns the changed field, at its place). A `full`
construct gives no report entry, so any change to it fails here. For L4 the code alone
is read: panformal's own `-- panformal-model:` comments are deleted first, since the
table describes the L4 code.

The fixtures go through the same check as the first leg of every chain in test_chains.
"""

import pytest
from helpers import outcome_document, scope_document
from test_catala import check_text as catala_check
from test_catala import keyword_document, needs_catala
from test_catala import kitchen_sink as catala_kitchen_sink
from test_chains import entries, l4_code, readable, silent
from test_l4 import check_text as l4_check
from test_l4 import kitchen_sink as l4_kitchen_sink
from test_l4 import needs_checker, reading_doc
from test_lean import _awkward as lean_awkward
from test_lean import _compile, built_kernel  # noqa: F401 (a fixture)
from test_scasp import kitchen_sink as scasp_kitchen_sink
from test_scasp import needs_solver, proved

from panformal import convert, model, read_with_imports, validate
from panformal.constructs import CONSTRUCTS, occurrences

ACT = "http://example.org/act/2099/1"
OTHER = "http://example.org/other-act"
ODD = 'say "hi" \\ now % ] -- /- -/ {x} @(y) ’ é\u00a0end  two\tspaces\r\nnext '


def link(quote: str | None = None, ref_id: str | None = "s. 1(2)", **extra) -> dict:
    out = {"system_source": ACT}
    if ref_id:
        out["ref_id"] = ref_id
    if quote:
        out["quote"] = quote
    return out | extra


def atom(rel: str, kind: str = "fact", **extra) -> dict:
    return {"op": "atom", "kind": kind, "rel": rel} | extra


def times() -> list[dict]:
    """One time item of every kind, with every field somewhere."""
    hours = {"numeric_duration": 72, "unit_type": "hour"}
    return [
        {"kind": "standard", "paraphrase": "without undue delay", "duration": None}
        | {"comment": "no number: a person judges what is undue", "source": link("undue")},
        {"kind": "deadline", "paraphrase": "not later than 72 hours", "duration": hours}
        | {"comparator": "<=", "has_beginning": "becoming aware", "conforms_to": "eu-1182-71"}
        | {"qualifier": "where feasible"},
        {"kind": "period", "paraphrase": "for 2.5 working days", "duration": None}
        | {"comment": "a fraction", "conforms_to": "uk-interpretation-act-1978"}
        | {
            "has_beginning": "the earlier of the two",
            "beginnings": {"op": "earliest", "events": ['the "first" day', ODD]},
        },
        {"kind": "recurring", "paraphrase": "every month"}
        | {"duration": {"numeric_duration": 1, "unit_type": "month"}, "comparator": ">="},
        {"kind": "from_date", "paraphrase": "from 1 April 2099", "duration": None}
        | {"comment": "a date, no bound", "date": "2099-04-01"},
        {"kind": "until", "paraphrase": "until 1e3 days, and no later than 1 January 2100"}
        | {"duration": {"numeric_duration": 1000, "unit_type": "day"}, "date": "2100-01-01"},
    ]


def duty() -> dict:
    """An obligation with every statement field, and words full of odd characters."""
    conditions = {
        "op": "and",
        "formulas": [
            atom("TRUE"),
            atom("x  y"),
            atom("x y"),
            atom("X Y", "judgement"),
            atom("the step is reasonable", "judgement", source=link("reasonable")),
            {"op": "neg", "formulas": [atom("per p-2", "holds", target="p-2")]},
            atom("per the other act", "holds", target=f"{OTHER}#s-3"),
        ],
    }
    return {
        "key": "o-1",
        "description": f"Line one.\nLine two: {ODD}",
        "modality": "obligation",
        "paraphrase": "shall",
        "bearer": "child_1",
        "auxiliary_party": "legal-parent",
        "action": {"text": ODD, "source": link("notify", prefix="shall ")},
        "object": {"text": "the “thing”", "source": link("thing")},
        "scope": {"op": "neg", "formulas": [atom("the body is public")]},
        "if": conditions,
        "closed": True,
        "requirements": {"op": "or", "formulas": [atom("by post"), atom("promptly", "judgement")]},
        "times": times(),
        "relations": [
            {"type": "override", "target": "p-2", "inferred": False, "source": link("despite")},
            {"type": "override", "target": f"{OTHER}#s-4", "inferred": True},
        ],
        "source": link("the whole duty", prefix="1 "),
        "jurisdiction": "https://w3id.org/panformal/ns/profile#extentEW",
    }


def others() -> list[dict]:
    plain = {"source": link()}
    return [
        plain | {"key": "p-2", "modality": "prohibition", "bearer": None}
        | {"action": {"text": "sell"}, "relations": [
            {"type": "reparation", "target": "o-1", "inferred": True}]},
        plain | {"key": "perm", "modality": "permission", "bearer": "MUST"}
        | {"action": {"text": "def"}, "if": atom("scope")},
        plain | {"key": "r", "modality": "right", "bearer": "legal-parent"}
        | {"auxiliary_party": "child_1", "action": {"text": "rule"}},
        plain | {"key": "c.1", "modality": None, "bearer": "child_1"}
        | {"action": {"text": "a status"}, "if": atom("x"), "closed": True}
        | {"requirements": atom("y", "judgement"), "times": times()[:1]}
        | {"presumption": {"kind": "rebuttable", "burden": "legal-parent",
                           "source": link(ODD, prefix="and ")}},
    ]  # fmt: skip


def shapes() -> dict:
    """Condition trees a format might flatten: groups of one, a double negation, a group
    inside a group of the same kind, and one atom used in several places."""

    def group(op: str, *formulas: dict) -> dict:
        return {"op": op, "formulas": list(formulas)}

    def neg(formula: dict) -> dict:
        return {"op": "neg", "formulas": [formula]}

    a, b, c = atom("a"), atom("b", "judgement"), atom("per r", "holds", target="r")
    conditions = group(
        "and",
        group("or", a),
        neg(neg(b)),
        group("and", group("and", a, c), c),
        group("or", group("or", a, b), neg(group("and", b))),
    )
    return {
        "key": "shapes",
        "modality": None,
        "bearer": None,
        "action": {"text": "the shapes hold"},
        "scope": group("and", a),
        "if": conditions,
        "closed": True,
        "requirements": group("or", neg(neg(c))),
        "source": link(),
    }


def ambiguous() -> dict:
    def reading(key: str, modality: str) -> dict:
        body = {"key": key, "modality": modality, "bearer": "child_1"}
        return body | {"action": {"text": "file"}, "if": atom("filing is due"), "source": link()}

    return {
        "key": "amb",
        "question": "Does “file” mean on paper?",
        "alternatives": [
            {"primary": False, "answer": "No", "statement": reading("amb.r1", "obligation")},
            {"primary": True, "answer": "Yes", "statement": reading("amb.r2", "permission")},
        ],
        "source": link("file"),
        "jurisdiction": "https://w3id.org/panformal/ns/profile#extentEWS",
    }


def awkward() -> dict:
    """Keys that differ from their labels, reserved words of each format, odd characters,
    and every construct."""
    return {
        "profile_version": model.VERSION,
        "base": "https://example.org/readings/odd/",
        "primary_source": {"same_as": ACT, "title": f"An act: {ODD}"}
        | {"version_date": "2099-01-02", "language": "en"},
        "roles": [
            {"key": "legal-parent", "label": "Parent  label "},
            {"key": "child_1", "label": 'Child "quoted" label', "sub_class_of": "legal-parent"}
            | {"source": link("child")},
            {"key": "MUST", "label": "def", "sub_class_of": "child_1"},
        ],
        "terms": [
            {"key": "t-1", "label": "the “term”", "source": link("term")}
            | {"is_defined_by": {"system_source": OTHER, "ref_id": "s. 9", "quote": "means"}},
        ],
        "statements": [duty(), *others(), shapes(), ambiguous()],
    }


def documents() -> list[tuple[str, dict]]:
    return [
        ("awkward", awkward()),
        ("scope", scope_document()),
        ("outcomes", outcome_document()),
        ("lean-awkward", lean_awkward()),
        ("catala-kitchen-sink", catala_kitchen_sink()),
        ("catala-keywords", keyword_document()),
        ("l4-kitchen-sink", l4_kitchen_sink()),
        ("l4-readings", reading_doc()),
        ("scasp-kitchen-sink", scasp_kitchen_sink()),
    ]


CASES = [(name, fmt) for name, _ in documents() for fmt in readable()]


def test_the_awkward_documents_are_valid():
    for name, doc in documents():
        assert [i for i in validate(doc) if i.level == "error"] == [], name


def test_the_awkward_documents_hold_every_construct():
    seen = {construct for _, doc in documents() for construct, _ in occurrences(doc)}
    assert set(CONSTRUCTS) - seen == set()


@pytest.mark.parametrize(("name", "fmt"), CASES, ids=[f"{n}-{f}" for n, f in CASES])
def test_every_full_construct_comes_back_exactly(name, fmt):
    doc = dict(documents())[name]
    written = convert(doc, fmt)
    text = l4_code(written.text) if fmt == "l4" else written.text
    back = read_with_imports(text, fmt)
    assert silent([model.canonical(doc), back.doc], [entries(written, back.imports)]) == [[]]


# Each tool accepts what the writers make of the awkward document.


def test_the_lean_output_compiles(built_kernel, tmp_path):  # noqa: F811
    _compile(built_kernel, convert(awkward(), "lean").text, tmp_path / "Awkward.lean")


@needs_catala
def test_the_catala_output_typechecks(tmp_path):
    catala_check(convert(awkward(), "catala").text, tmp_path)


@needs_checker
def test_the_l4_output_passes_l4s_checker(tmp_path):
    l4_check(convert(awkward(), "l4").text, tmp_path)


@needs_solver
def test_the_scasp_output_loads_and_answers(tmp_path):
    program = convert(awkward(), "scasp").text
    facts = ["-fact(the_body_is_public).", "fact(x).", "judgement(y)."]
    assert proved(program, facts, "applies('c.1')", tmp_path)
    shapes = ["fact(a).", "judgement(b).", "reference(per_r)."]
    assert proved(program, shapes, "applies(shapes)", tmp_path)
    assert proved(program, [*shapes[:2], "-reference(per_r)."], "-applies(shapes)", tmp_path)
