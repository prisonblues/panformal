"""Questions asked of a valid reading (DECISIONS D36)."""

import pytest
from conftest import FIXTURES, fixture_names
from helpers import load_reading
from oracles.cases import SOURCE, Input, atom, both, document, neg, rule

from panformal import lint, validate
from panformal.cli import main


def fact(text: str) -> dict:
    return atom(Input("fact", text))


def judgement(text: str) -> dict:
    return atom(Input("judgement", text))


def found(*statements: dict, language: str | None = None) -> list[tuple[str, str]]:
    doc = document(*statements)
    if language:
        doc["primary_source"]["language"] = language
    assert [i for i in validate(doc) if i.level == "error"] == []
    issues = lint(doc)
    assert all(i.level == "warning" for i in issues)
    return [(i.where, i.message) for i in issues]


def asked(node: dict, **how) -> list[str]:
    return [message for _, message in found(rule("r", **{"if": node}), **how)]


@pytest.mark.parametrize(
    ("text", "word"),
    [
        ("the delay was unreasonable", "unreasonable"),
        ("the seller took reasonable care", "reasonable"),
        ("there was no undue delay", "undue"),
        ("harm is Likely to follow", "Likely"),
        ("the holder acted in good faith", "good faith"),
        ("the effort is disproportionate", "disproportionate"),
    ],
)
def test_a_fact_that_turns_on_a_standard_is_questioned(text, word):
    (message,) = asked(fact(text))
    assert f"turns on {word!r}" in message and "`judgement`" in message
    assert asked(judgement(text)) == []


@pytest.mark.parametrize(
    ("text", "word"),
    [
        ("the carrier is liable", "is liable"),
        ("the worker was not entitled to leave", "was not entitled"),
        ("the processing is unlawful", "is unlawful"),
        ("the data were unlawfully processed", "unlawfully"),
        ("the tenant has a right to renew", "has a right to"),
        ("the firm is required to register", "is required to"),
    ],
)
def test_a_legal_conclusion_is_questioned_as_a_fact_or_a_judgement(text, word):
    for kind in (fact, judgement):
        (message,) = asked(kind(text))
        assert f"says {word!r}" in message and "`holds`" in message


@pytest.mark.parametrize(
    "text",
    [
        "the goods were delivered on a Friday",
        "the amount due was paid",
        "the residue was weighed",  # `due` inside a word
        "the unfairness claim was filed",
        "the letter arrived on the right day",
        "the validity date is printed on the form",
    ],
)
def test_ordinary_facts_are_not_questioned(text):
    assert asked(fact(text)) == []


def test_a_holds_condition_is_not_questioned():
    node = atom(Input("holds", "the carrier is liable", target="liability"))
    assert found(rule("liability"), rule("r", **{"if": node})) == []


def test_word_lists_are_for_english_sources_only():
    text = "the delay was unreasonable"
    assert len(asked(fact(text), language="en-GB")) == 1
    assert asked(fact(text), language="fr") == []


def test_an_input_that_asks_what_a_statement_establishes_is_questioned():
    status = rule("status", **{"if": fact("a form was sent")})
    status["action"] = {"text": "the person is registered"}
    for language in ("en", "fr"):
        ((where, message),) = found(
            status, rule("r", **{"if": fact("The person is registered")}), language=language
        )
        assert where == "statements[1].if"
        assert "is what status establishes" in message


def test_what_a_duty_requires_is_not_something_it_establishes():
    duty = rule("duty", "obligation")
    duty["action"] = {"text": "send the form"}
    assert found(duty, rule("r", **{"if": fact("send the form")})) == []


@pytest.mark.parametrize("language", ["en", "fr"])
def test_requirements_on_a_constitutive_statement_are_questioned_once(language):
    needs = both("and", fact("it has a constitution"), fact("it has a seat"))
    ((where, message),) = found(rule("status", requirements=needs), language=language)
    assert where == "statements[0].requirements"
    assert "move them to `if`" in message and "a statement of its own" in message


@pytest.mark.parametrize("modality", ["obligation", "prohibition", "permission", "right"])
def test_requirements_on_a_deontic_statement_are_not_questioned(modality):
    assert found(rule("r", modality, requirements=fact("it has a constitution"))) == []


def test_a_constitutive_statement_with_conditions_alone_is_not_questioned():
    needs = fact("it has a constitution")
    assert found(rule("status", **{"if": needs, "scope": needs})) == []


def test_requirements_are_questioned_in_each_reading_and_in_document_order():
    needs = both("and", fact("ok"), fact("the price was fair"))
    readings = [
        {
            "primary": n == 1,
            "answer": str(n),
            "statement": rule(f"p.r{n}", kind, requirements=needs),
        }
        for n, kind in ((1, None), (2, "obligation"))
    ]
    source = {"system_source": SOURCE}
    ambiguous = {"key": "p", "question": "Which?", "alternatives": readings, "source": source}
    first = rule("status", requirements=needs, **{"if": fact("the notice was adequate")})
    assert [where for where, _ in found(first, ambiguous)] == [
        "statements[0].if",
        "statements[0].requirements",
        "statements[0].requirements.formulas[1]",
        "statements[1].alternatives[0].statement.requirements",
        "statements[1].alternatives[0].statement.requirements.formulas[1]",
        "statements[1].alternatives[1].statement.requirements.formulas[1]",
    ]


def test_inputs_that_differ_only_in_kind_or_spelling_are_questioned_once():
    nodes = [fact("a form was sent"), judgement("a form was sent"), fact("A form was sent.")]
    kind, spelling = found(rule("r", **{"if": both("or", *nodes, *nodes)}))
    assert kind[0] == "statements[0].if.formulas[1]"
    assert "differ only in kind" in kind[1]
    assert spelling[0] == "statements[0].if.formulas[2]"
    assert "differ only in spelling" in spelling[1]
    assert asked(both("and", nodes[0], neg(nodes[0]))) == []


def test_every_part_and_every_reading_is_looked_at_in_document_order():
    odd = fact("the price was fair")
    readings = [
        {"primary": n == 1, "answer": str(n), "statement": rule(f"p.r{n}", **{"if": odd})}
        for n in (1, 2)
    ]
    source = {"system_source": SOURCE}
    ambiguous = {"key": "p", "question": "Which?", "alternatives": readings, "source": source}
    plain = rule("q", "obligation", scope=odd, requirements=both("and", fact("ok"), odd))
    assert [where for where, _ in found(ambiguous, plain)] == [
        "statements[0].alternatives[0].statement.if",
        "statements[0].alternatives[1].statement.if",
        "statements[1].scope",
        "statements[1].requirements.formulas[1]",
    ]


@pytest.mark.parametrize("name", fixture_names())
def test_lint_reads_every_fixture_and_changes_nothing(name):
    doc = load_reading(name)
    assert all(i.level == "warning" and i.where for i in lint(doc))
    assert doc == load_reading(name)


def test_cli_prints_the_questions_and_never_fails(capsys, tmp_path):
    assert main(["lint", str(FIXTURES / "gdpr-art17" / "reading.lrml")]) == 0
    assert "says 'unlawfully'" in capsys.readouterr().out
    bad = tmp_path / "bad.json"
    bad.write_text("{}", "utf-8")
    assert main(["lint", str(bad), "-f", "json"]) == 1
