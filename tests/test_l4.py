"""The L4 writer: names and strings, a document that uses every construct, and L4's checker.

The checker tests need the `l4` command from a legalese/l4-ide release. Set PANFORMAL_L4
to its path, or put it on PATH; without it those tests are skipped.
"""

import copy
import itertools
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import fixture_names
from helpers import load_reading

from panformal import convert, validate
from panformal.formats import l4

CHECKER = os.environ.get("PANFORMAL_L4") or shutil.which("l4")
needs_checker = pytest.mark.skipif(
    CHECKER is None,
    reason="[needs:l4] L4's checker is missing: set PANFORMAL_L4, or put `l4` from a "
    "legalese/l4-ide release on PATH",
)

SOURCE = "http://example.org/act"


def run_l4(command: str, path: Path) -> dict:
    """Run `l4 <command> --json` and return its envelope, with the problems it reported."""
    out = subprocess.run(
        [CHECKER, command, "--json", str(path)], capture_output=True, text=True, timeout=120
    )
    envelope = json.loads(out.stdout)
    text = "\n".join(envelope["diagnostics"])
    envelope["problems"] = [
        part
        for part in text.split("File:")
        if "Severity: DiagnosticSeverity_Error" in part
        or "Severity: DiagnosticSeverity_Warning" in part
    ]
    return envelope


def check_text(text: str, tmp_path: Path) -> None:
    path = tmp_path / "output.l4"
    path.write_text(text, "utf-8")
    envelope = run_l4("check", path)
    assert envelope["ok"], "\n".join(envelope["problems"])
    assert envelope["problems"] == []


def prov(quote: str, provision: str = "Section 1") -> dict:
    return {"system_source": SOURCE, "ref_id": provision, "quote": quote}


def atom(text: str, kind: str = "fact", **extra) -> dict:
    return {"op": "atom", "kind": kind, "rel": text, "source": prov(text), **extra}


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
            {"key": "buyer", "label": "pay the price", "sub_class_of": "person"},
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
                "bearer": "buyer",
                "auxiliary_party": "seller",
                "action": {"text": "pay the price", "source": prov("pay the price")},
                "object": {"text": 'the `price` "agreed"', "source": prov("price")},
                "if": {
                    "op": "and",
                    "formulas": [
                        atom("the goods are delivered"),
                        {"op": "neg", "formulas": [atom("the goods are faulty", "judgement")]},
                    ],
                },
                "closed": True,
                "requirements": atom("the payment is in full"),
                "times": [
                    {
                        "kind": "deadline",
                        "paraphrase": "within 14 days of delivery",
                        "duration": {"numeric_duration": 14, "unit_type": "day"},
                        "comparator": "<=",
                        "has_beginning": "delivery",
                        "conforms_to": "uk-interpretation-act-1978",
                        "source": prov("within 14 days"),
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
                ],
                "source": prov("The buyer must pay."),
                "jurisdiction": "https://w3id.org/panformal/ns/profile#extentEW",
            },
            {
                "key": "s2",
                "modality": "obligation",
                "bearer": None,
                "action": {"text": "pay the price"},
                "times": [
                    {
                        "kind": "deadline",
                        "paraphrase": "within 1.5 weeks",
                        "duration": {"numeric_duration": 1.5, "unit_type": "week"},
                        "comparator": "<",
                    },
                    {
                        "kind": "recurring",
                        "paraphrase": "every month",
                        "duration": {"numeric_duration": 1, "unit_type": "month"},
                    },
                ],
                "relations": [
                    {
                        "type": "reparation",
                        "target": "s1",
                        "inferred": False,
                        "source": prov("if the buyer does not pay"),
                    },
                ],
                "source": prov("A late fee is payable."),
            },
            {
                "key": "s3",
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
                "source": prov("The seller must not resell."),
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
                            "auxiliary_party": "seller",
                            "action": {"text": "reject the goods"},
                            "if": {
                                "op": "or",
                                "formulas": [
                                    atom("the goods are faulty", "judgement"),
                                    atom("see s1", "holds", target="s1"),
                                ],
                            },
                            "relations": [
                                {"type": "override", "target": "s1", "inferred": True},
                                {"type": "reparation", "target": "s5", "inferred": True},
                            ],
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
                            "source": prov("The buyer may reject."),
                        },
                    },
                ],
                "source": prov("The buyer may reject."),
            },
            {
                "key": "s5",
                "modality": None,
                "bearer": "seller",
                "action": {"text": "the seller is a trader [registered] at 100%"},
                "if": atom("the seller sells in the course of business"),
                "requirements": atom("the seller is registered"),
                "relations": [{"type": "override", "target": "s4.r1", "inferred": True}],
                "times": [
                    {
                        "kind": "from_date",
                        "paraphrase": "from 2021",
                        "duration": None,
                        "comment": "a date",
                        "date": "2021-01-01",
                    }
                ],
                "source": prov("A seller is a trader."),
            },
            {
                "key": "s6",
                "modality": None,
                "bearer": None,
                "action": {"text": "a contract exists"},
                "if": atom("there is an offer"),
                "closed": True,
                "source": prov("A contract exists."),
            },
            {
                "key": "s7",
                "modality": None,
                "bearer": None,
                "action": {"text": "the Act applies"},
                "source": prov("This Act applies."),
            },
        ],
    }


def test_kitchen_sink_is_valid():
    assert validate(kitchen_sink()) == []


def test_kitchen_sink_carries_each_construct():
    text = convert(kitchen_sink(), "l4").text.replace("\n-- ", " ")
    expected = [
        "    MUST `pay the price: the 'price' \"agreed\"`",
        "    MUST `pay the price (2)`",
        "WITHIN 14  -- 14 days",
        "WITHIN 1.5  -- 1.5 weeks",
        "LEST `s2` RAND `s3`",
        "    SHANT `resell the goods`",
        "    MAY `reject the goods`",
        "PARTY `no stated bearer`",
        "    WHEN `seller` THEN JUST `person`",
        "        (NOT `s4 applies`)",
        "        (NOT `s5 applies`)",
        "    IF `s5 applies`\n    THEN FULFILLED\n    ELSE IF `s4 applies`",
        "ELSE FULFILLED",
        'ELSE REFUSE "s3: its conditions are an open list, so when they fail it says nothing"',
        "@desc judgement: an open-textured standard a person decides",
        "@desc reference: decided by `s1`",
        "ASSUME `s1 is done promptly` IS A BOOLEAN",
        "@nlg the seller is a trader [registered\\] at 100\\%",
        "DECIDE `s6` IF",
        "DECIDE `s7` IF",
        "@ref Section 1",
        "Jurisdiction: https://w3id.org/panformal/ns/profile#extentEW.",
        "Reading r2 (not carried)",
        "Overrides http://example.org/other#s9 (stated in the text): it is outside this document",
        "Reparation for `s1` (stated in the text): it is the LEST of `s1`.",
        "`s5` is not an obligation or prohibition, so no LEST carries it",
    ]
    missing = [line for line in expected if line not in text]
    assert missing == []


def test_judgements_are_inputs_never_defaults():
    text = convert(kitchen_sink(), "l4").text
    assert "ASSUME `the goods are faulty` IS A BOOLEAN" in text
    assert "MEANS TRUE" not in text and "MEANS FALSE" not in text


def test_the_same_condition_is_one_input():
    text = convert(kitchen_sink(), "l4").text
    assert text.count("ASSUME `the goods are faulty` IS A BOOLEAN") == 1


def test_fragments_are_the_statement_sections_of_the_text():
    result = convert(kitchen_sink(), "l4")
    assert list(result.fragments) == ["s1", "s2", "s3", "s4", "s5", "s6", "s7"]
    for sid, fragment in result.fragments.items():
        assert fragment.startswith(f"§ `{sid}`\n")
        assert fragment in result.text


def test_no_placeholder_party_when_every_rule_has_a_bearer():
    doc = kitchen_sink()
    doc["statements"] = [s for s in doc["statements"] if s["key"] not in ("s2",)]
    doc["statements"][1]["relations"] = []
    assert validate(doc) == []
    assert "no stated bearer" not in convert(doc, "l4").text


def test_a_document_with_only_constitutive_rules_needs_no_types():
    doc = kitchen_sink()
    doc["roles"], doc["terms"] = [], []
    doc["statements"] = [doc["statements"][-1]]
    text = convert(doc, "l4").text
    assert "DECLARE" not in text and "DECIDE `s7` IF\n    TRUE" in text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("plain words", "`plain words`"),
        ("a `quoted` word", "`a 'quoted' word`"),
        ("  spread\n over\tlines here ", "`spread over lines here`"),
        ("bell\x07 and null\x00", "`bell and null`"),
        ("\n\t ", "`unnamed`"),
        ("‘curly’ — dash 50% (a)", "`‘curly’ — dash 50% (a)`"),
    ],
)
def test_identifiers_are_quoted_and_single_line(raw, expected):
    assert l4.ident(raw) == expected


def test_strings_escape_quotes_and_backslashes():
    assert l4.string('say "no" \\ then\nstop') == '"say \\"no\\" \\\\ then stop"'


def test_nlg_escapes_percent_and_close_bracket():
    assert l4.nlg("50% [of] it\n") == "50\\% [of\\] it"


def test_comments_wrap_at_a_fixed_width():
    lines = l4.comment("word " * 60 + "\nend")
    assert all(line.startswith("-- ") and len(line) <= 88 for line in lines)
    assert l4.comment("") == ["--"]


def test_names_that_clash_get_numbered_in_order():
    names = l4.Names()
    assert [names.claim(t) for t in ("a", "b", "a", "a ", "a (2)")] == [
        "`a`",
        "`b`",
        "`a (2)`",
        "`a (3)`",
        "`a (2) (2)`",
    ]


def test_expression_layout():
    tree = {
        "op": "and",
        "formulas": [
            {"op": "atom", "rel": "a"},
            {
                "op": "neg",
                "formulas": [
                    {
                        "op": "or",
                        "formulas": [{"op": "atom", "rel": "b"}, {"op": "atom", "rel": "c"}],
                    }
                ],
            },
        ],
    }
    assert l4.expression(tree, lambda a: a["rel"]) == ["    a", "AND (NOT (b OR c))"]
    assert l4.expression(tree["formulas"][1], lambda a: a["rel"]) == ["(NOT (b OR c))"]


@needs_checker
@pytest.mark.parametrize("name", fixture_names())
def test_fixture_output_passes_the_l4_checker(name, tmp_path):
    check_text(convert(load_reading(name), "l4").text, tmp_path)


@needs_checker
def test_kitchen_sink_passes_the_l4_checker(tmp_path):
    check_text(convert(kitchen_sink(), "l4").text, tmp_path)


@needs_checker
def test_awkward_text_passes_the_l4_checker(tmp_path):
    doc = kitchen_sink()
    awkward = 'it\'s `odd` -- {- not a comment -} "quoted" \\ 100% [x] <<y>> § ^ ...'
    doc["statements"][0]["action"]["text"] = awkward
    doc["statements"][0]["if"]["formulas"][0]["rel"] = awkward
    doc["roles"][0]["label"] = awkward
    doc["statements"][4]["action"]["text"] = awkward
    doc["statements"][0]["description"] = f"{awkward}\n{awkward}"
    doc["statements"][4]["description"] = awkward
    check_text(convert(doc, "l4").text, tmp_path)


TREES = [
    {
        "op": "and",
        "formulas": [
            {"op": "atom", "rel": "a"},
            {"op": "neg", "formulas": [{"op": "atom", "rel": "b"}]},
        ],
    },
    {
        "op": "or",
        "formulas": [
            {"op": "and", "formulas": [{"op": "atom", "rel": "a"}, {"op": "atom", "rel": "b"}]},
            {
                "op": "neg",
                "formulas": [
                    {
                        "op": "or",
                        "formulas": [
                            {"op": "atom", "rel": "c"},
                            {
                                "op": "and",
                                "formulas": [
                                    {"op": "atom", "rel": "a"},
                                    {"op": "neg", "formulas": [{"op": "atom", "rel": "c"}]},
                                ],
                            },
                        ],
                    }
                ],
            },
        ],
    },
    {
        "op": "neg",
        "formulas": [
            {
                "op": "and",
                "formulas": [
                    {"op": "atom", "rel": "a"},
                    {"op": "atom", "rel": "b"},
                    {"op": "atom", "rel": "c"},
                ],
            }
        ],
    },
]


def evaluate(node: dict, values: dict) -> bool:
    if node["op"] == "atom":
        return values[node["rel"]]
    results = [evaluate(child, values) for child in node["formulas"]]
    return {"and": all, "or": any}.get(node["op"], lambda r: not r[0])(results)


@needs_checker
@pytest.mark.parametrize("tree", TREES)
def test_expression_layout_means_what_the_tree_means(tree, tmp_path):
    lines = [
        "GIVEN a IS A BOOLEAN, b IS A BOOLEAN, c IS A BOOLEAN",
        "GIVETH A BOOLEAN",
        "DECIDE `f` a b c IF",
    ]
    lines += ["    " + line for line in l4.expression(tree, lambda a: a["rel"])]
    for a, b, c in itertools.product([True, False], repeat=3):
        args = " ".join("TRUE" if v else "FALSE" for v in (a, b, c))
        want = evaluate(tree, {"a": a, "b": b, "c": c})
        lines.append(f"#ASSERT `f` {args} EQUALS {'TRUE' if want else 'FALSE'}")
    path = tmp_path / "tree.l4"
    path.write_text("\n".join(lines) + "\n", "utf-8")
    envelope = run_l4("run", path)
    assert envelope["ok"], "\n".join(envelope["problems"])
    assert [r["value"] for r in envelope["results"]] == [True] * 8


def test_kitchen_sink_is_not_changed_by_writing():
    doc = kitchen_sink()
    before = copy.deepcopy(doc)
    convert(doc, "l4")
    assert doc == before


def overridden_doc() -> dict:
    """T applies when a or b, unless S (c) or U (a and not b) applies."""
    statement = {"modality": "obligation", "bearer": "p", "action": {"text": "act"}}
    tree_t = {"op": "or", "formulas": [atom("a"), atom("b")]}
    tree_u = {"op": "and", "formulas": [atom("a"), {"op": "neg", "formulas": [atom("b")]}]}
    overrides = [{"type": "override", "target": "t", "inferred": True}]
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE},
        "roles": [{"key": "p", "label": "p", "sub_class_of": None}],
        "statements": [
            {**statement, "key": "t", "if": tree_t, "source": prov("T")},
            {
                **statement,
                "key": "s",
                "if": atom("c"),
                "relations": overrides,
                "source": prov("S"),
            },
            {
                **statement,
                "key": "u",
                "if": tree_u,
                "relations": overrides,
                "source": prov("U"),
            },
        ],
    }


@needs_checker
@pytest.mark.parametrize("values", list(itertools.product([True, False], repeat=3)))
def test_an_override_makes_applies_false(values, tmp_path):
    a, b, c = values
    text = convert(overridden_doc(), "l4").text
    for name, value in zip("abc", values, strict=True):
        constant = f"`{name}` MEANS {'TRUE' if value else 'FALSE'}"
        text = text.replace(f"ASSUME `{name}` IS A BOOLEAN", constant)
    want = (a or b) and not (c or (a and not b))
    text += f"\n#ASSERT `t applies` EQUALS {'TRUE' if want else 'FALSE'}\n"
    path = tmp_path / "overrides.l4"
    path.write_text(text, "utf-8")
    envelope = run_l4("run", path)
    assert envelope["ok"], "\n".join(envelope["problems"])
    assert [r["value"] for r in envelope["results"]] == [True]


# Regression tests for review findings: reparations, overrides, cycles, names, readings.


def rule(sid: str, kind: str = "obligation", conditions: dict | None = None, **extra) -> dict:
    constitutive = kind == "constitutive"
    statement = {
        "key": sid,
        "modality": None if constitutive else kind,
        "bearer": None if constitutive else "p",
        "action": {"text": f"do {sid}"},
        "source": prov(sid),
        **extra,
    }
    if conditions is not None:
        statement["if"] = conditions
    return statement


def relation(kind: str, target: str) -> dict:
    return {"type": kind, "target": target, "inferred": True}


def small_doc(*statements: dict) -> dict:
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE},
        "roles": [{"key": "p", "label": "person", "sub_class_of": None}],
        "statements": list(statements),
    }


def outcomes(text: str, values: dict, names: list[str], tmp_path: Path) -> list[str]:
    """#EVAL each name with the given inputs (None leaves one unsupplied), in short form."""
    for name, value in values.items():
        if value is not None:
            constant = f"`{name}` MEANS {'TRUE' if value else 'FALSE'}"
            text = text.replace(f"ASSUME `{name}` IS A BOOLEAN", constant)
    text += "".join(f"\n#EVAL {name}" for name in names) + "\n"
    path = tmp_path / "eval.l4"
    path.write_text(text, "utf-8")
    envelope = run_l4("run", path)
    short = {"value": lambda r: r["value"].split("\n")[0], "refused": lambda r: "REFUSE"}
    return [short.get(r["kind"], lambda r: "STUCK")(r) for r in envelope["results"]]


def test_a_constitutive_reparation_is_a_comment_not_a_lest(tmp_path):
    repairs = [relation("reparation", "o1")]
    doc = small_doc(rule("o1"), rule("c1", "constitutive", relations=repairs))
    assert validate(doc) == []
    text = convert(doc, "l4").text
    assert "LEST `" not in text
    assert "`c1` is not one, so none carries it" in text.replace("\n-- ", " ")
    if CHECKER:
        check_text(text, tmp_path)


def overridden_open_doc() -> dict:
    """t (an obligation) and tc (a constitutive), both open on x, overridden by s on y."""
    overrides = [relation("override", "t"), relation("override", "tc")]
    return small_doc(
        rule("t", conditions=atom("x")),
        rule("tc", "constitutive", conditions=atom("x")),
        rule("s", conditions=atom("y"), relations=overrides),
    )


@needs_checker
@pytest.mark.parametrize("values", list(itertools.product([True, False, None], repeat=2)))
def test_an_overridden_open_rule_gives_a_definite_no(values, tmp_path):
    x, y = values
    text = convert(overridden_open_doc(), "l4").text
    names = ["`t`", "`tc`", "`t applies`"]
    if y is None:
        want = ["STUCK"] * 3
    elif y:
        want = ["FULFILLED", "FALSE", "FALSE"]
    elif x is None:
        # #EVAL of a bare boolean shows the unsupplied input instead of stopping.
        want = ["STUCK", "STUCK", "x"]
    else:
        want = ["PARTY person", "TRUE", "TRUE"] if x else ["REFUSE", "REFUSE", "FALSE"]
    assert outcomes(text, {"x": x, "y": y}, names, tmp_path) == want


@needs_checker
def test_gdpr_art34_1_is_not_required_when_art34_3_applies(tmp_path):
    text = convert(load_reading("gdpr-art34-3"), "l4").text
    values = {
        "the controller has implemented appropriate technical and organisational "
        "protection measures": False,
        "the controller has taken subsequent measures which ensure that the high risk is "
        "no longer likely to materialise": False,
        "communicating to each data subject would involve disproportionate effort": True,
    }
    assert outcomes(text, values, ["`art34-1`"], tmp_path) == ["FULFILLED"]


def cycle_doc() -> dict:
    return small_doc(
        rule("a", conditions=atom("x"), relations=[relation("override", "b")]),
        rule("b", conditions=atom("y"), relations=[relation("override", "a")]),
    )


def test_an_override_cycle_is_a_conflict_not_an_exception():
    text = convert(cycle_doc(), "l4").text
    assert "NOT" not in text
    assert 'THEN REFUSE "conflict: a and a rule that overrides it in a cycle both apply"' in text
    assert "it is a conflict" in text.replace("\n-- ", " ")


@needs_checker
@pytest.mark.parametrize(
    ("x", "y", "want"),
    [
        (True, True, ["REFUSE", "REFUSE"]),
        (True, False, ["PARTY person", "REFUSE"]),
        (False, False, ["REFUSE", "REFUSE"]),
    ],
)
def test_an_override_cycle_evaluates_and_ends(x, y, want, tmp_path):
    text = convert(cycle_doc(), "l4").text
    assert outcomes(text, {"x": x, "y": y}, ["`a`", "`b`"], tmp_path) == want


def test_l4_boolean_constants_are_reserved_names():
    names = l4.Names()
    assert [names.claim(t) for t in ("TRUE", "FALSE", "true")] == [
        "`TRUE (2)`",
        "`FALSE (2)`",
        "`true`",
    ]


@needs_checker
def test_conditions_named_true_and_false_pass_the_checker(tmp_path):
    tree = {"op": "and", "formulas": [atom("TRUE"), atom("FALSE")]}
    doc = small_doc(rule("s1", conditions=tree), rule("TRUE", "constitutive"))
    check_text(convert(doc, "l4").text, tmp_path)


def test_coverage_marks_inexact_constructs_partial():
    inexact = [
        "bearer",
        "requirements",
        "rule.if",
        "fact",
        "judgement",
    ]
    assert {c: l4.COVERAGE[c].level for c in inexact} == dict.fromkeys(inexact, "partial")
    assert "from the left" in l4.COVERAGE["rule.if"].note


def reading_doc() -> dict:
    alternatives = [
        {"primary": True, "answer": "a", "statement": rule("amb1")},
        {
            "primary": False,
            "answer": "b",
            "statement": rule("amb2", "permission"),
        },
    ]
    relations = [relation("override", "amb2"), relation("reparation", "amb2")]
    return small_doc(
        {"key": "amb", "question": "q", "alternatives": alternatives, "source": prov("amb")},
        rule("s2", conditions=atom("x", "holds", target="amb2"), relations=relations),
    )


def constitutive_requirements() -> dict:
    """Constitutive statements with requirements, with and without conditions."""
    return small_doc(
        rule("s1", "constitutive", requirements=atom("x")),
        rule("s2", "constitutive", conditions=atom("y"), requirements=atom("z")),
    )


@needs_checker
def test_constitutive_requirements_pass_the_l4_checker(tmp_path):
    """Requirements with no conditions still get an `applies` rule (always true)."""
    text = convert(constitutive_requirements(), "l4").text
    assert "DECIDE `s1 applies` IF\n    TRUE" in text
    check_text(text, tmp_path)


def test_a_relation_to_a_reading_not_carried_is_a_comment(tmp_path):
    doc = reading_doc()
    assert validate(doc) == []
    text = convert(doc, "l4").text
    flat = text.replace("\n-- ", " ")
    assert "`amb applies`" not in text and "LEST `" not in text
    assert flat.count("it names a reading of `amb` that is not carried") == 2
    assert "@desc reference: decided by amb2, a reading of `amb` that is not carried" in text
    if CHECKER:
        check_text(text, tmp_path)
