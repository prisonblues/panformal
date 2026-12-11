"""The Catala writer: names and strings, a document that uses every construct, and Catala.

The checker tests need the `catala` command from Catala 1.3.2. Set PANFORMAL_CATALA to its
path, or put it on PATH; without it those tests are skipped.
"""

import itertools
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import fixture_names
from helpers import load_reading

from panformal import convert, validate
from panformal.formats import catala

CHECKER = os.environ.get("PANFORMAL_CATALA") or shutil.which("catala")
needs_catala = pytest.mark.skipif(
    CHECKER is None,
    reason="[needs:catala] Catala is missing: set PANFORMAL_CATALA, or put `catala` 1.3.2 on PATH",
)

SOURCE = "http://example.org/act"


def prov(quote: str, provision: str = "Section 1") -> dict:
    return {"system_source": SOURCE, "ref_id": provision, "quote": quote}


def atom(text: str, kind: str = "fact", **extra) -> dict:
    return {"op": "atom", "kind": kind, "rel": text, "source": prov(text), **extra}


def statement(sid: str, modality: str | None = None, **extra) -> dict:
    body = {"key": sid, "modality": modality, "bearer": None, "action": {"text": f"{sid} holds"}}
    return {**body, "source": prov(f"The rule {sid}."), **extra}


def overrides(target: str) -> dict:
    return {"type": "override", "target": target, "inferred": True}


def document(statements: list[dict]) -> dict:
    """A minimal document with these statements."""
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE},
        "statements": statements,
    }


def kitchen_sink() -> dict:
    """A small made-up document that uses every construct the writer handles."""
    return {
        "profile_version": "0.1",
        "primary_source": {
            "same_as": SOURCE,
            "title": "An Act",
            "version_date": "2020-01-01",
            "language": "en",
        },
        "roles": [
            {"key": "person", "label": "person", "sub_class_of": None},
            {"key": "seller", "label": "seller", "sub_class_of": "person", "source": prov("x")},
            {"key": "buyer", "label": "Yes", "sub_class_of": "person"},
        ],
        "terms": [
            {
                "key": "goods",
                "label": "goods",
                "is_defined_by": {"system_source": "http://example.org/other", "ref_id": "s 2"},
            }
        ],
        "statements": [
            {
                "key": "s1",
                "modality": "obligation",
                "paraphrase": "shall",
                "bearer": "buyer",
                "auxiliary_party": "seller",
                "action": {"text": "pay the price", "source": prov("pay the price")},
                "object": {"text": 'the "price"', "source": prov("the price")},
                "if": {
                    "op": "and",
                    "formulas": [
                        atom("the goods are delivered"),
                        {"op": "neg", "formulas": [atom("the goods are faulty", "judgement")]},
                    ],
                },
                "closed": True,
                "requirements": atom("in"),
                "times": [
                    {
                        "kind": "deadline",
                        "paraphrase": "within 2 weeks of delivery",
                        "duration": {"numeric_duration": 2, "unit_type": "week"},
                        "comparator": "<=",
                        "has_beginning": "delivery",
                        "conforms_to": "uk-interpretation-act-1978",
                        "qualifier": "where feasible",
                        "source": prov("within 2 weeks"),
                    },
                    {
                        "kind": "standard",
                        "paraphrase": "promptly",
                        "duration": None,
                        "comment": "no number",
                    },
                    {
                        "kind": "until",
                        "paraphrase": "until 2030",
                        "duration": None,
                        "comment": "a date",
                        "date": "2030-12-31",
                    },
                    {
                        "kind": "period",
                        "paraphrase": "for 72 hours",
                        "duration": {"numeric_duration": 72, "unit_type": "hour"},
                    },
                ],
                "source": prov("# The buyer must pay.\nIn full."),
                "jurisdiction": "https://w3id.org/panformal/ns/profile#extentEW",
            },
            {
                "key": "S-2",
                "modality": "prohibition",
                "bearer": "seller",
                "action": {"text": "resell the goods"},
                "if": atom("the price is paid"),
                "relations": [
                    {"type": "reparation", "target": "s1", "inferred": True},
                    {
                        "type": "override",
                        "target": "http://example.org/other#s9",
                        "inferred": False,
                        "source": prov("despite section 9"),
                    },
                ],
                "source": prov("> The seller must not resell."),
            },
            {
                "key": "s4",
                "question": "Is it a right?",
                "alternatives": [
                    {
                        "primary": True,
                        "answer": "yes",
                        "statement": {
                            "key": "s4.r1",
                            "modality": "right",
                            "bearer": "buyer",
                            "action": {"text": "reject the goods"},
                            "if": {
                                "op": "or",
                                "formulas": [
                                    atom("the goods are faulty", "judgement"),
                                    atom("see s1", "holds", target="s1"),
                                ],
                            },
                            "relations": [overrides("s1")],
                            "source": prov("The buyer may reject."),
                        },
                    },
                    {
                        "primary": False,
                        "answer": "no",
                        "statement": {
                            "key": "s4.r2",
                            "modality": "permission",
                            "bearer": "buyer",
                            "action": {"text": "reject the goods"},
                            "relations": [overrides("S-2")],
                            "source": prov("The buyer may reject."),
                        },
                    },
                ],
                "source": prov("The buyer may reject."),
            },
            statement(
                "s5",
                bearer="seller",
                action={"text": "the seller is a trader"},
                relations=[overrides("s4.r1"), overrides("s7")],
                times=[
                    {
                        "kind": "from_date",
                        "paraphrase": "from 2021",
                        "duration": None,
                        "comment": "a date",
                        "date": "2021-01-01",
                    },
                    {
                        "kind": "recurring",
                        "paraphrase": "every month",
                        "duration": {"numeric_duration": 1, "unit_type": "month"},
                    },
                ],
                **{"if": atom("the seller sells in the course of business")},
            ),
            statement(
                "a",
                closed=True,
                relations=[overrides("b"), overrides("s7")],
                **{"if": atom("x")},
            ),
            statement("b", closed=True, relations=[overrides("a")], **{"if": atom("y")}),
            statement("s7"),
        ],
    }


# The writer's text.


def test_kitchen_sink_is_valid_model():
    assert [i for i in validate(kitchen_sink()) if i.level == "error"] == []


def test_kitchen_sink_carries_each_construct():
    text = convert(kitchen_sink(), "catala").text
    expected = [
        "# An Act",
        "Source: http://example.org/act, 2020-01-01, en.",
        '  -- Seller  # id: "seller"',
        '  -- Yes_2  # id: "buyer"',
        "    -- Seller: Present content Person",
        "    -- Person: Absent",
        "# Term “goods” (id goods).",
        "## A judgement: an open-textured standard a person decides.",
        "## A reference: decided by `s1`, supplied here.",
        "  input the_goods_are_faulty content Answer",
        "  input in_2 content Answer",
        "  output s1_bearer content Party",
        "  definition s1_counterparty equals Seller",
        "  definition s1_deadline equals 14 day",
        "  definition s1_until equals |2030-12-31|",
        "  definition s5_from equals |2021-01-01|",
        "  definition s5_recurring equals 1 month",
        "# As drafted: “shall”.",
        '# Object from Section 1: "the\\u00a0price"',
        "# Jurisdiction: https://w3id.org/panformal/ns/profile#extentEW.",
        "  label s1_holds definition s1 equals s1_conditions",
        "# Timing (period): “for 72 hours”; 72 hours; not a duration output, as Catala has",
        "  label s4_holds definition s4 equals s4_r1",
        "  definition s_2_conditions equals the_price_is_paid",
        "  label s_2_open definition s_2 equals Unknown",
        "    under condition s5_applies = Yes",
        "    under condition s4_applies = Yes",
        '# The law text exactly: "# The buyer must pay.\\nIn full."',
        "“> The seller must not resell.”",
        "Reading r2 (an alternative). Question: Is it a right? Answer: no",
        "(stated in the text): it is outside this",
        "Catala has no breach of a duty",
        "it belongs to a reading that is not the",
        "the overrides form a cycle",
        "  label s7_holds definition s7 equals Yes",
        "    under condition any_of of [s5_applies; a_applies] = Yes",
    ]
    missing = [line for line in expected if line not in text]
    assert missing == []


def test_judgements_are_inputs_never_defaults():
    text = convert(kitchen_sink(), "catala").text
    assert "  input the_goods_are_faulty content Answer" in text
    assert "definition the_goods_are_faulty" not in text
    assert "context" not in re.sub(r"#.*", "", text)


def test_the_same_condition_is_one_input():
    text = convert(kitchen_sink(), "catala").text
    assert text.count("input the_goods_are_faulty content Answer") == 1


def test_fragments_are_the_statement_sections_of_the_text():
    result = convert(kitchen_sink(), "catala")
    assert list(result.fragments) == ["s1", "S-2", "s4", "s5", "a", "b", "s7"]
    for sid, fragment in result.fragments.items():
        assert fragment.startswith(f"## Section 1 ({sid})\n")
        assert fragment in result.text


@pytest.mark.parametrize("name", fixture_names())
def test_every_quote_is_carried_exactly(name):
    """Every quote is in the output unchanged, as law text or a JSON string. A reader
    gets back only those of the parts the code carries, so `association` is partial."""
    doc = load_reading(name)
    text = convert(doc, "catala").text
    for quote in _quotes(doc):
        assert quote in text.splitlines() or catala.literal(quote) in text, quote


def _quotes(value):
    if isinstance(value, dict):
        if "quote" in value:
            yield value["quote"]
        for child in value.values():
            yield from _quotes(child)
    elif isinstance(value, list):
        for child in value:
            yield from _quotes(child)


# Names and strings.


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("art33-1", "art33_1"),
        ("art34-3.r1", "art34_3_r1"),
        ("S-2", "s_2"),
        ("Café déjà vu", "cafe_deja_vu"),
        ("“quoted” words, here", "quoted_words_here"),
        ("", "unnamed"),
        ("¶", "unnamed"),
        (
            "one two three four five six seven eight nine ten",
            "one_two_three_four_five_six_seven_eight",
        ),
        ("a" * 60, "a" * 60),
    ],
)
def test_snake_names(raw, expected):
    assert catala.snake(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("data subject", "DataSubject"),
        ("supervisory authority", "SupervisoryAuthority"),
        ("3rd party", "P3rdParty"),
        ("", "Unnamed"),
    ],
)
def test_camel_names(raw, expected):
    assert catala.camel(raw) == expected


def test_names_avoid_keywords_and_clashes():
    names = catala.Names(catala.KEYWORDS)
    assert [names.claim(n) for n in ("rule", "x", "x", "x_2", "in")] == [
        "rule_2",
        "x",
        "x_2",
        "x_2_2",
        "in_2",
    ]


@pytest.mark.parametrize(
    "raw", ['plain "quoted" \\ back', "no-break space", "line\nbreak\ttab", "sep x"]
)
def test_literal_is_one_line_and_exact(raw):
    text = catala.literal(raw)
    assert "\n" not in text and " " not in text and " " not in text
    assert json.loads(text) == raw


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ("The controller shall notify.", True),
        ("# heading", False),
        ("> Include: x", False),
        ("```catala", False),
        ("two\nlines", False),
        ("", False),
    ],
)
def test_law_text_safety(raw, safe):
    assert catala._safe_law_text(raw) is safe


def test_a_document_with_no_parties_or_terms_has_no_party_type():
    doc = kitchen_sink()
    doc["roles"], doc["terms"] = [], []
    doc["statements"] = [doc["statements"][-1]]
    text = convert(doc, "catala").text
    assert "Party" not in text and "label s7_holds definition s7 equals Yes" in text


# The English words Catala 1.3.2's lexer reserves (compiler/surface/lexer_en.cppo.ml):
# keywords, the words of keyword phrases, builtins read from a name, and `as` and
# `external` from module directives.
LEXER_WORDS = """
    all among and anything as assertion boolean but code_location combine condition
    consequence contains content context data date day decimal declaration decreasing
    definition depends down duration each else empty enumeration equals exception exists
    external false for fulfilled have if impossible in increasing initially input integer
    internal is label let list map match maximum minimum money month not number of on
    optional or order output pattern replace round rule scope sort state structure such
    sum that then to true type under up we with xor year
""".split()  # noqa: SIM905 (a word list reads better as text)


def test_every_lexer_word_is_reserved():
    assert set(LEXER_WORDS) <= catala.KEYWORDS


def keyword_document() -> dict:
    """Every reserved word as a statement id and as the text of a condition."""
    statements = [statement(word, **{"if": atom(word)}) for word in LEXER_WORDS]
    return document(statements)


def bound_document(*bounds: dict) -> dict:
    times = [
        {"kind": "deadline", "paraphrase": f"within {k}", "duration": bound}
        for k, bound in enumerate(bounds)
    ]
    return document([statement("s", "obligation", times=times)])


HUGE = 2**62  # one more than the largest integer Catala reads


def test_a_bound_too_large_or_not_whole_is_a_comment_that_says_why():
    doc = bound_document(
        {"numeric_duration": 1e20, "unit_type": "day"},
        {"numeric_duration": HUGE, "unit_type": "year"},
        {"numeric_duration": HUGE // 7 + 1, "unit_type": "week"},
        {"numeric_duration": 10**400, "unit_type": "month"},
        {"numeric_duration": 2.5, "unit_type": "day"},
        {"numeric_duration": HUGE - 1, "unit_type": "day"},
    )
    assert [i for i in validate(doc) if i.level == "error"] == []
    text = convert(doc, "catala").text
    prose = text.replace("\n# ", " ")  # comments joined across their wrapping
    assert prose.count("as it is too large for a Catala duration") == 4
    assert "as it is not a whole number" in prose
    assert re.findall(r"definition s_deadline\w* equals .*", text) == [
        f"definition s_deadline equals {HUGE - 1} day"
    ]


def test_atoms_that_differ_only_in_spaces_are_different_inputs():
    doc = kitchen_sink()
    doc["statements"] = [
        statement(
            "s", **{"if": {"op": "and", "formulas": [atom("72 hours"), atom("72\u00a0hours")]}}
        )
    ]
    text = convert(doc, "catala").text
    assert "  input v_72_hours content Answer" in text
    assert "  input v_72_hours_2 content Answer" in text
    assert '  ## "72 hours"' in text and '  ## "72\\u00a0hours"' in text


def test_the_overrides_note_says_an_override_tests_whether_the_overrider_applies():
    note = catala.COVERAGE["override"].note
    assert "No when the overriding statement applies" in note
    assert "statement holds" not in note


# Catala itself.


def run_catala(*args: str) -> subprocess.CompletedProcess:
    assert CHECKER is not None
    command = [CHECKER, *args, "--no-stdlib"]
    return subprocess.run(command, capture_output=True, text=True, timeout=120)


def check_text(text: str, tmp_path: Path) -> None:
    path = tmp_path / "output.catala_en"
    path.write_text(text, "utf-8")
    out = run_catala("typecheck", str(path))
    report = out.stdout + out.stderr
    assert out.returncode == 0, report
    assert "Typechecking successful" in report and "WARNING" not in report, report


@needs_catala
def test_catala_is_the_pinned_version():
    out = subprocess.run([CHECKER, "--version"], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == catala.CATALA_VERSION


@needs_catala
@pytest.mark.parametrize("name", fixture_names())
def test_fixture_output_typechecks(name, tmp_path):
    check_text(convert(load_reading(name), "catala").text, tmp_path)


@needs_catala
def test_kitchen_sink_typechecks(tmp_path):
    check_text(convert(kitchen_sink(), "catala").text, tmp_path)


@needs_catala
def test_every_reserved_word_can_be_an_id_and_an_atom(tmp_path):
    check_text(convert(keyword_document(), "catala").text, tmp_path)


@needs_catala
def test_the_largest_and_too_large_bounds_typecheck(tmp_path):
    doc = bound_document(
        {"numeric_duration": HUGE - 1, "unit_type": "day"},
        {"numeric_duration": 1e20, "unit_type": "day"},
    )
    check_text(convert(doc, "catala").text, tmp_path)


def evaluate(text: str, answers: dict[str, str], tmp_path: Path) -> dict[str, str]:
    """Run the Reading scope with these answers (Unknown for the rest) and return its
    outputs, or {"error": ...} when Catala stops."""
    inputs = re.findall(r"^  input (\w+) content Answer$", text, re.M)
    assert set(answers) <= set(inputs), set(answers) - set(inputs)
    fields = "".join(f"\n    -- {name}: {answers.get(name, 'Unknown')}" for name in inputs)
    test = (
        "\n## Test\n\n```catala\ndeclaration scope Test:\n  output result content Reading\n\n"
        f"scope Test:\n  definition result equals output of Reading with {{{fields}\n  }}\n```\n"
    )
    path = tmp_path / "run.catala_en"
    path.write_text(text + test, "utf-8")
    out = run_catala("interpret", str(path), "--scope=Test")
    if out.returncode != 0:
        return {"error": out.stdout + out.stderr}
    return dict(re.findall(r"-- (\w+): (\S+)", out.stdout))


GDPR_34 = {
    "high_risk": "the_breach_is_likely_to_result_in_a_high",
    "measures": "the_controller_has_implemented",
    "applied": "those_measures_were_applied_to_the",
    "subsequent": "the_controller_has_taken_subsequent",
    "effort": "communicating_to_each_data_subject_would",
}


@needs_catala
@pytest.mark.parametrize(
    ("given", "want"),
    [
        # Article 34(3) applies, so the duty to communicate is overridden.
        ({"high_risk": "Yes", "measures": "Yes", "applied": "Yes"}, ("No", "Yes")),
        # Every point of 34(3) fails: it does not apply, so the duty stands.
        (
            {"high_risk": "Yes", "measures": "No", "subsequent": "No", "effort": "No"},
            ("Yes", "Unknown"),
        ),
        # The judgement in point (a) is not made yet: whether 34(3) applies is
        # unknown, so whether the duty stands is unknown too. Nothing is guessed.
        (
            {"high_risk": "Yes", "applied": "Yes", "subsequent": "No", "effort": "No"},
            ("Unknown", "Unknown"),
        ),
        # The high-risk judgement is not made: Article 34(1) is an open list.
        ({"subsequent": "No", "measures": "No", "effort": "No"}, ("Unknown", "Unknown")),
        # Even unmade, the duty cannot stand when 34(3) applies.
        ({"subsequent": "Yes"}, ("No", "Yes")),
    ],
)
def test_gdpr_34_override_and_judgements(given, want, tmp_path):
    text = convert(load_reading("gdpr-art34-3"), "catala").text
    outputs = evaluate(text, {GDPR_34[k]: v for k, v in given.items()}, tmp_path)
    assert (outputs["art34_1"], outputs["art34_3"]) == want


@needs_catala
@pytest.mark.parametrize(
    ("x", "y", "want"),
    [
        ("Yes", "Yes", None),  # both hold: Belnap both, a conflict error
        ("Yes", "No", ("Yes", "No")),
        ("No", "No", ("No", "No")),
        ("Yes", "Unknown", ("Unknown", "Unknown")),
        ("Unknown", "Unknown", ("Unknown", "Unknown")),
    ],
)
def test_an_override_cycle_is_a_conflict(x, y, want, tmp_path):
    text = convert(kitchen_sink(), "catala").text
    outputs = evaluate(text, {"x": x, "y": y}, tmp_path)
    if want is None:
        assert "conflict" in outputs["error"].lower()
    else:
        assert (outputs["a"], outputs["b"]) == want


@needs_catala
def test_closed_and_open_conditions(tmp_path):
    text = convert(kitchen_sink(), "catala").text
    answers = {"the_goods_are_delivered": "No", "the_price_is_paid": "No", "x": "No", "y": "No"}
    answers["the_seller_sells_in_the_course_of"] = "No"
    outputs = evaluate(text, answers, tmp_path)
    assert outputs["s1"] == "No"  # closed: its conditions fail, so it does not hold
    assert outputs["s_2"] == "Unknown"  # open: failing conditions say nothing
    assert outputs["s7"] == "Yes"  # no conditions, and neither s5 nor a applies


@needs_catala
@pytest.mark.parametrize(
    ("trader", "x", "want"),
    [("No", "No", "Yes"), ("Yes", "No", "No"), ("No", "Yes", "No"), ("Unknown", "No", "Unknown")],
)
def test_two_overrides_of_one_statement(trader, x, want, tmp_path):
    text = convert(kitchen_sink(), "catala").text
    answers = {"the_seller_sells_in_the_course_of": trader, "x": x, "y": "No"}
    assert evaluate(text, answers, tmp_path)["s7"] == want


@needs_catala
def test_a_judgement_decides_only_once_answered(tmp_path):
    text = convert(kitchen_sink(), "catala").text
    base = {"the_goods_are_delivered": "Yes", "see_s1": "No", "x": "No", "y": "No"}
    # s4 takes its primary reading, which s5 overrides when the seller is a trader.
    for faulty, s1, s4 in (("Unknown", "Unknown", "Unknown"), ("No", "Yes", "Unknown")):
        outputs = evaluate(text, {**base, "the_goods_are_faulty": faulty}, tmp_path)
        assert (outputs["s1"], outputs["s4"]) == (s1, s4)
    # s5 does not apply once the seller is known not to be a trader.
    trader = "the_seller_sells_in_the_course_of"
    outputs = evaluate(text, {**base, "the_goods_are_faulty": "Yes", trader: "No"}, tmp_path)
    assert (outputs["s1"], outputs["s4"]) == ("No", "Yes")
    outputs = evaluate(text, {**base, "the_goods_are_faulty": "Yes"}, tmp_path)
    assert (outputs["s1"], outputs["s4"]) == ("No", "Unknown")


@needs_catala
def test_a_document_with_no_statements_typechecks(tmp_path):
    doc = document([])
    text = convert(doc, "catala").text
    assert "```catala\n```" not in text
    check_text(text, tmp_path)


def cycle_document(edges: list[tuple[str, str]]) -> dict:
    """Closed statements, each with one condition named after it, and these overrides."""
    names = sorted({name for edge in edges for name in edge})
    statements = [
        statement(
            name,
            closed=True,
            relations=[overrides(t) for o, t in edges if o == name],
            **{"if": atom(f"c {name}")},
        )
        for name in names
    ]
    return document(statements)


def run_cycle(edges: list[tuple[str, str]], inputs: str, tmp_path: Path) -> str:
    """Run the scope with each `c_<name>` Yes or No as `inputs` gives, in name order;
    return the outputs in that order, or `conflict`."""
    doc = cycle_document(edges)
    names = [s["key"] for s in doc["statements"]]
    answers = {
        f"c_{n}": "Yes" if bit == "1" else "No" for n, bit in zip(names, inputs, strict=True)
    }
    outputs = evaluate(convert(doc, "catala").text, answers, tmp_path)
    if "error" in outputs:
        assert "conflict" in outputs["error"].lower(), outputs["error"]
        return "conflict"
    return " ".join(outputs[n] for n in names)


@needs_catala
@pytest.mark.parametrize(
    ("inputs", "want"),
    [
        # a and b override each other, but c overrides a: a is defeated, so b stands.
        ("111", "No Yes Yes"),
        ("110", "conflict"),  # nothing defeats either: Belnap both
        ("011", "No Yes Yes"),
        ("101", "No No Yes"),
    ],
)
def test_an_overrider_defeated_from_outside_its_cycle_does_not_conflict(inputs, want, tmp_path):
    edges = [("a", "b"), ("b", "a"), ("c", "a")]
    assert run_cycle(edges, inputs, tmp_path) == want


@needs_catala
@pytest.mark.parametrize(
    ("inputs", "want"),
    [
        ("111", "conflict"),  # a beats b beats c beats a: no answer
        ("110", "Yes No No"),  # c does not apply, so a applies and b is overridden
        ("011", "No Yes No"),
        ("101", "No No Yes"),
        ("100", "Yes No No"),
    ],
)
def test_a_cycle_of_three_answers_exactly(inputs, want, tmp_path):
    edges = [("a", "b"), ("b", "c"), ("c", "a")]
    assert run_cycle(edges, inputs, tmp_path) == want


@needs_catala
def test_a_cycle_of_four_is_coarser_than_the_text(tmp_path):
    """d does not apply, so a applies, b is overridden and c stands. The writer only
    looks one step round the cycle, so it reports a conflict (D10)."""
    edges = [("a", "b"), ("b", "c"), ("c", "d"), ("d", "a")]
    assert run_cycle(edges, "1110", tmp_path) == "conflict"


def stable_model(names: list[str], edges: list[tuple[str, str]], met: dict) -> dict | None:
    """The one assignment in which a statement applies exactly when its conditions are
    met and no overrider of it applies; None when there are none or several."""
    models = []
    for bits in itertools.product([False, True], repeat=len(names)):
        applies = dict(zip(names, bits, strict=True))
        overridden = {n: any(applies[o] for o, t in edges if t == n) for n in names}
        if all(applies[n] == (met[n] and not overridden[n]) for n in names):
            models.append(applies)
    return models[0] if len(models) == 1 else None


CYCLES = {
    "two": ([("a", "b"), ("b", "a")], 0),
    "two, one defeated": ([("a", "b"), ("b", "a"), ("c", "a")], 0),
    "three": ([("a", "b"), ("b", "c"), ("c", "a")], 0),
    "two sharing a": ([("a", "b"), ("b", "a"), ("a", "c"), ("c", "a")], 0),
    "three with a chord": ([("a", "b"), ("b", "c"), ("c", "a"), ("a", "c")], 1),
    "four": ([("a", "b"), ("b", "c"), ("c", "d"), ("d", "a")], 4),
}


@needs_catala
@pytest.mark.parametrize("shape", CYCLES)
def test_cycles_never_disagree_with_the_stable_models(shape, tmp_path):
    """For every input of Yes, No and Unknown: a Yes or No agrees with every way of
    answering the Unknowns that has an answer. A conflict where the inputs have one
    answer happens only as often as D10 says."""
    edges, coarse = CYCLES[shape]
    names = sorted({name for edge in edges for name in edge})
    text = convert(cycle_document(edges), "catala").text
    conflicts = 0
    for given in itertools.product(["Yes", "No", "Unknown"], repeat=len(names)):
        outputs = evaluate(text, {f"c_{n}": v for n, v in zip(names, given, strict=True)}, tmp_path)
        open_ = [n for n, v in zip(names, given, strict=True) if v == "Unknown"]
        models = []
        for bits in itertools.product([False, True], repeat=len(open_)):
            met = {n: v == "Yes" for n, v in zip(names, given, strict=True)}
            models.append(stable_model(names, edges, met | dict(zip(open_, bits, strict=True))))
        if "error" in outputs:
            assert "conflict" in outputs["error"].lower()
            conflicts += all(model is not None for model in models)
            continue
        answered = [model for model in models if model is not None]
        for n in names:
            if outputs[n] != "Unknown":
                assert answered and all(m[n] == (outputs[n] == "Yes") for m in answered), given
    assert conflicts == coarse
