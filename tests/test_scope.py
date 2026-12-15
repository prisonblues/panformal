"""A statement's scope (DECISIONS D22, PROFILE.md 6.1), in every tool that evaluates.

A closed statement is false only where its scope holds and its conditions fail. Where
the scope fails or is unknown it says nothing: Lean gives `neither`, Catala `Unknown`,
s(CASP) proves neither `applies` nor `-applies`, and L4 refuses or gives no answer.
Each test runs the tool itself on the writer's output for the made-up scope document.
"""

import pytest
from helpers import scope_document
from test_catala import evaluate, needs_catala
from test_l4 import needs_checker, outcomes
from test_lean import _compile, built_kernel  # noqa: F401 (a fixture)
from test_scasp import needs_solver, proved

from panformal import check_profile, convert, model, read, validate, vocab
from panformal.constructs import occurrences

ANNEX = "the system is listed in the annex"
SMALL = "the risk is small"
NARROW = "the task is narrow"

# (annex, small, narrow) -> what the closed `derogation` says, in Belnap's terms.
# None leaves an input unsupplied.
CASES = [
    ((False, True, True), "neither"),  # outside the scope, conditions met
    ((False, False, False), "neither"),  # outside the scope, conditions failed
    ((None, False, False), "neither"),  # the scope unknown, conditions failed
    ((True, True, False), "false"),  # in scope, conditions failed: closed says no
    ((True, None, False), "false"),  # one failed conjunct is enough
    ((True, True, True), "true"),
    ((True, None, True), "neither"),  # in scope, the judgement not yet made
]


def test_the_scope_document_is_valid_and_names_its_scopes():
    doc = scope_document()
    assert validate(doc) == []
    scopes = [where for construct, where in occurrences(doc) if construct == "rule.scope"]
    assert scopes[:2] == ["statements[0].scope", "statements[1].scope"]
    assert "statements[4].alternatives[0].statement.scope" in scopes


def test_a_scope_needs_no_conditions_but_closed_still_does():
    doc = scope_document()
    doc["statements"][1]["closed"] = True  # high-risk has a scope and no conditions
    assert [i.where for i in validate(doc)] == ["statements[1].closed"]


@pytest.mark.parametrize("fmt", ["json", "legalruleml", "legalruleml-compact"])
def test_the_profile_and_json_carry_the_scope_exactly(fmt):
    doc = scope_document()
    assert read(convert(doc, fmt).text, fmt) == model.canonical(doc)


def test_the_profile_closes_within_the_scope_by_its_own_style():
    text = convert(scope_document(), "legalruleml").text
    assert 'style="https://w3id.org/panformal/ns/profile#closedInScope"' in text
    assert 'style="https://w3id.org/panformal/ns/profile#closed"' not in text
    assert '<ruleml:And key=":cn-a-derogation">' in text


def test_the_profile_checker_holds_the_scope_to_its_style():
    text = convert(scope_document(), "legalruleml").text
    assert check_profile(text) == []
    closed, in_scope = (f'style="{vocab.CLOSED}"', f'style="{vocab.CLOSED_IN_SCOPE}"')
    assert _rules(text.replace(in_scope, closed)) == {14}
    unscoped = text.replace(':cn-a-derogation"', ':cn-x-derogation"')
    assert 14 in _rules(unscoped)


def _rules(text: str) -> set[int]:
    return {int(i.message.split(":")[0].removeprefix("C")) for i in check_profile(text)}


# Lean


def _belnap(value: str) -> str:
    return {"true": ".true", "false": ".false", "neither": ".neither"}[value]


def _lean_inputs(values: tuple) -> str:
    inputs = "({} : Inputs)"
    for text, value in zip((ANNEX, SMALL, NARROW), values, strict=True):
        if value is not None:
            setter = "judge" if text == SMALL else "fact"
            inputs = f'({inputs}.{setter} "{text}" .{str(value).lower()})'
    return inputs


def test_lean_gives_neither_outside_the_scope(built_kernel, tmp_path):  # noqa: F811
    text = convert(scope_document(), "lean").text
    checks = [
        f"example : derogation.applies {_lean_inputs(v)} = {_belnap(want)} := by decide"
        for v, want in CASES
    ]
    scope_only = f"high_risk.applies {_lean_inputs((True, None, None))}"
    checks.append("example : high_risk.applies {} = .neither := by decide")
    checks.append(f"example : {scope_only} = .true := by decide")
    checks = [f"open Panformal.Reading.Act in\n{check}" for check in checks]
    _compile(built_kernel, text + "\n" + "\n".join(checks) + "\n", tmp_path / "Scope.lean")


# Catala


CATALA = {ANNEX: "the_system_is_listed_in_the_annex", SMALL: "the_risk_is_small"}
CATALA[NARROW] = "the_task_is_narrow"
CATALA_VALUES = {True: "Yes", False: "No", "true": "Yes", "false": "No", "neither": "Unknown"}


@needs_catala
@pytest.mark.parametrize(("values", "want"), CASES)
def test_catala_gives_unknown_outside_the_scope(values, want, tmp_path):
    text = convert(scope_document(), "catala").text
    answers = {
        CATALA[t]: CATALA_VALUES[v]
        for t, v in zip((ANNEX, SMALL, NARROW), values, strict=True)
        if v is not None
    }
    assert evaluate(text, answers, tmp_path)["derogation"] == CATALA_VALUES[want]


# s(CASP)


SCASP = {ANNEX: "fact(the_system_is_listed_in_the_annex)", SMALL: "judgement(the_risk_is_small)"}
SCASP[NARROW] = "fact(the_task_is_narrow)"


@needs_solver
@pytest.mark.parametrize(("values", "want"), CASES)
def test_scasp_proves_neither_way_outside_the_scope(values, want, tmp_path):
    program = convert(scope_document(), "scasp").text
    facts = [
        f"{'' if v else '-'}{SCASP[t]}."
        for t, v in zip((ANNEX, SMALL, NARROW), values, strict=True)
        if v is not None
    ]
    told = (
        proved(program, facts, "applies(derogation)", tmp_path),
        proved(program, facts, "-applies(derogation)", tmp_path),
    )
    assert told == {"true": (True, False), "false": (False, True), "neither": (False, False)}[want]


# L4


@needs_checker
@pytest.mark.parametrize(("values", "want"), CASES)
def test_l4_refuses_or_stops_outside_the_scope(values, want, tmp_path):
    text = convert(scope_document(), "l4").text
    given = dict(zip((ANNEX, SMALL, NARROW), values, strict=True))
    got = outcomes(text, given, ["`derogation`"], tmp_path)[0]
    if want == "neither":
        # REFUSE outside the scope; no answer where an input it needs is unsupplied.
        assert got == ("REFUSE" if given[ANNEX] is False else "STUCK")
    elif None in values:
        # L4 evaluates AND from the left and stops at an unsupplied input, even where a
        # later one decides the answer (the coverage table's note on rule.if).
        assert got == "STUCK"
    else:
        assert got == want.upper()
