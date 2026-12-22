"""How a step ended (`outcome`): the model, the profile, every target and the L4 reader."""

import copy
import re
import subprocess
from pathlib import Path

import pytest
from conftest import ROOT
from helpers import outcome_document
from test_l4 import needs_checker
from test_l4_reader import evaluated_actions, results

from panformal import FORMATS, _native, convert, model, read, read_with_imports, validate, vocab
from panformal.formats.lean import KERNEL_NAMES
from panformal.formats.legalruleml._check import check as check_profile

OUTCOMES = ("performed", "expired", "breached")
LOSSLESS = ("json", "legalruleml", "legalruleml-compact", "lean")


def errors(doc: dict) -> list[str]:
    return [i.message for i in validate(doc) if i.level == "error"]


def warnings(doc: dict) -> list[str]:
    assert errors(doc) == []
    return [i.message for i in validate(doc)]


def condition(doc: dict, key: str) -> dict:
    return next(s for s in doc["statements"] if s["key"] == key)["if"]


# --- the model -------------------------------------------------------------------


def test_the_outcome_document_is_valid():
    assert validate(outcome_document()) == []


@pytest.mark.parametrize("outcome", ["done", None, "", "PERFORMED"])
def test_an_outcome_is_one_of_three_words(outcome):
    doc = outcome_document()
    condition(doc, "leave")["outcome"] = outcome
    assert errors(doc)


def test_a_fact_has_no_outcome():
    doc = outcome_document()
    leave = next(s for s in doc["statements"] if s["key"] == "leave")
    leave["if"] = {"op": "atom", "kind": "fact", "rel": "x", "outcome": "performed"}
    assert errors(doc)


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_a_constitutive_statement_does_not_end(outcome):
    doc = outcome_document()
    condition(doc, "leave").update(target="record", outcome=outcome)
    assert warnings(doc) == [f"'record' is constitutive: nothing in it is {outcome}"]


def test_a_permission_is_used_or_expires_and_is_never_breached():
    doc = outcome_document()
    atom = condition(doc, "leave")
    for outcome in ("performed", "expired"):
        atom.update(target="object", outcome=outcome)
        assert warnings(doc) == []
    atom["outcome"] = "breached"
    assert warnings(doc) == ["'object' is a permission, which nobody breaches"]


def test_canonical_form_keeps_the_outcome_beside_the_target():
    node = condition(model.canonical(outcome_document()), "leave")
    assert list(node) == ["op", "kind", "rel", "target", "outcome"]


# --- the targets -----------------------------------------------------------------


@pytest.mark.parametrize("target", sorted(FORMATS))
def test_every_target_writes_the_outcomes_and_the_check_passes(target):
    report = convert(outcome_document(), target, verify=True).report
    assert report.critical == []
    counts = report.ledger["constructs"]["outcome"]
    assert counts["lost"] == 0 and sum(counts.values()) == 7
    if target in LOSSLESS:
        assert report.exit_code() == 0


@pytest.mark.parametrize("target", sorted(FORMATS))
def test_changing_only_the_outcome_changes_the_output_and_reads_back(target):
    """The words and the target stay the same, so only the outcome can tell them apart."""
    texts = set()
    for outcome in OUTCOMES:
        doc = outcome_document()
        condition(doc, "leave")["outcome"] = outcome
        text = convert(doc, target).text
        texts.add(text)
        assert condition(read(text, target), "leave")["outcome"] == outcome
    assert len(texts) == len(OUTCOMES)


def test_the_l4_code_alone_gives_each_outcome_back():
    text = convert(outcome_document(), "l4").text
    code = FORMATS["l4"].coverage_text(text)
    assert "@desc reference: decided by `notify` (expired)" in code
    back = read(code, "l4")
    assert condition(back, "leave")["outcome"] == "performed"
    assert condition(back, "settled")["formulas"][2] == {
        "op": "atom",
        "kind": "holds",
        "rel": "the fee is paid",
        "target": "http://example.org/other#s-1",
        "outcome": "performed",
    }


def test_the_profile_names_each_outcome_by_its_own_relation():
    text = convert(outcome_document(), "legalruleml").text
    assert check_profile(text) == []
    for iri in vocab.OUTCOMES.values():
        assert f'iri="{iri}"' in text
    bad = text.replace(vocab.OUTCOMES["expired"], f"{vocab.PROFILE_NS}lapsed")
    assert any(i.message.startswith("C6") for i in check_profile(bad))


def test_the_profile_holds_an_outcome_to_one_target_and_its_words():
    text = convert(outcome_document(), "legalruleml-compact").text
    words = re.compile(
        r"<lrml:Paraphrase>the notice is dealt with</lrml:Paraphrase>"
        r"(?=\s*<ruleml:Rel iri=\"[^\"]*performed)"
    )
    assert words.search(text)
    issues = check_profile(words.sub("", text, count=1))
    assert [i.message for i in issues] == ["C12: pf:performed takes one Ind @iri and a Paraphrase"]


def test_the_vocabulary_file_defines_each_outcome():
    turtle = (ROOT / "docs" / "profile" / "profile.ttl").read_text("utf-8")
    for iri in vocab.OUTCOMES.values():
        assert f"\npf:{iri.removeprefix(vocab.PROFILE_NS)}\n" in turtle


def test_a_party_named_outcome_does_not_hide_the_kernels():
    assert "Outcome" in KERNEL_NAMES
    doc = outcome_document()
    doc["roles"].append({"key": "Outcome", "label": "Outcome"})
    assert "def Outcome_ : Party" in convert(doc, "lean").text


# --- the Rust library ------------------------------------------------------------


def test_a_document_with_an_outcome_is_never_sent_to_the_library():
    """The library does not write outcomes, so it must not be asked for one: neither
    alone nor inside a batch."""
    assert _native._encode(outcome_document()) is None  # noqa: SLF001
    plain = copy.deepcopy(outcome_document())
    plain["statements"] = plain["statements"][:2]
    assert _native._encode(plain) is not None  # noqa: SLF001
    assert _native._encode([plain, outcome_document()]) is None  # noqa: SLF001


def test_the_standalone_renderer_declines_an_outcome():
    renderer = Path(ROOT, "target", "release", "panformal-render")
    if not renderer.exists():
        pytest.skip("release panformal-render not built")
    done = subprocess.run(
        [renderer, "lean"],
        input=model.dump(outcome_document()).join("[]"),
        capture_output=True,
        text=True,
    )
    assert ".outcome" not in done.stdout and "def document" not in done.stdout


# --- the L4 reader ---------------------------------------------------------------

L4 = """\
DECLARE Party IS ONE OF `authority`, `applicant`
DECLARE Action IS ONE OF `object`, `proceed`, `stop`

GIVETH A DEONTIC Party Action
`on` MEANS PARTY `applicant` MUST `proceed` WITHIN 100

GIVETH A DEONTIC Party Action
`off` MEANS PARTY `applicant` MUST `stop` WITHIN 100

GIVETH A DEONTIC Party Action
`step` MEANS
    PARTY `authority`
    {modal} `object`
    WITHIN 30
    HENCE `on`
    LEST `off`
"""


def read_step(modal: str):
    result = read_with_imports(L4.format(modal=modal), "l4")
    by_key = {s["key"]: s for s in result.doc["statements"]}
    return by_key["on"], by_key["off"], [e.construct for e in result.imports.approximated]


def ended(words: str, outcome: str | None) -> dict:
    atom = {"op": "atom", "kind": "holds", "rel": f"step {words}", "target": "step"}
    return atom | ({"outcome": outcome} if outcome else {})


@pytest.mark.parametrize(("modal", "outcome"), [("MUST", "performed"), ("SHANT", "expired")])
def test_hence_on_a_duty_says_how_the_duty_ended(modal, outcome):
    on, off, approximated = read_step(modal)
    assert on["if"] == ended("is fulfilled", outcome)
    assert off["relations"] == [{"type": "reparation", "target": "step", "inferred": True}]
    assert "if" not in off and approximated == []


def test_on_a_permission_what_depends_on_the_l4_release_is_reported():
    on, off, approximated = read_step("MAY")
    assert on["if"] == ended("is fulfilled", None)
    assert off["if"] == ended("has expired", "expired")
    assert "relations" not in off
    assert sorted(approximated) == ["L4 HENCE", "L4 LEST"]


@needs_checker
@pytest.mark.parametrize(
    ("modal", "done", "timed_out"),
    [("MUST", "proceed", "stop"), ("SHANT", "stop", "proceed"), ("MAY", "proceed", "proceed")],
)
def test_the_pinned_l4_takes_the_branch_the_reader_says(modal, done, timed_out, tmp_path):
    """What L4 1.6.114 does. On a MAY it takes HENCE both ways, which is why the reader
    leaves that outcome out. If a later pin changes the last row, revisit D31."""
    trace = "\n#TRACE `step` AT 0 WITH\n    PARTY `authority` DOES `{}` AT {}\n"
    text = L4.format(modal=modal) + trace.format("object", 5) + trace.format("stop", 40)
    assert [evaluated_actions(v) for v in results(text, tmp_path)] == [{done}, {timed_out}]
