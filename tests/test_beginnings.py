"""A period that runs from the latest or earliest of several events (`beginnings`, D32)."""

import copy
import re
from unittest.mock import patch

import pytest
from helpers import load_reading

from panformal import FORMATS, _native, convert, read, validate, vocab
from panformal.formats.legalruleml._check import check as check_profile

FIXTURE = "uk-limitation-act-s11"
ACCRUAL = "the date on which the cause of action accrued"
KNOWLEDGE = "the date of knowledge of the person injured"


def document(**changes) -> dict:
    """The Limitation Act fixture, with its section 11(4) item changed."""
    doc = copy.deepcopy(load_reading(FIXTURE))
    item(doc).update(changes)
    return doc


def item(doc: dict) -> dict:
    return next(s for s in doc["statements"] if s["key"] == "s11-3")["times"][0]


def test_the_fixture_names_both_dates_and_which_one_counts():
    assert item(document())["beginnings"] == {"op": "latest", "events": [ACCRUAL, KNOWLEDGE]}


@pytest.mark.parametrize("op", ["latest", "earliest"])
@pytest.mark.parametrize("target", sorted(FORMATS))
def test_every_format_gives_the_events_back_in_order(target, op):
    beginnings = {"op": op, "events": [KNOWLEDGE, ACCRUAL, 'a "third" day, or 4 \\ 5']}
    doc = document(beginnings=beginnings)
    result = convert(doc, target)
    assert not [e for e in result.report.lost if e.construct == "time.beginnings"]
    if target == "catala":  # a comment there, and Catala's reader reads code
        assert f"the {op} of" in re.sub(r"\s+(# )?", " ", result.text)
        return
    assert item(read(result.text, target))["beginnings"] == beginnings


@pytest.mark.parametrize(
    "bad",
    [
        {"op": "latest", "events": [ACCRUAL]},
        {"op": "latest", "events": [ACCRUAL, ACCRUAL]},
        {"op": "latest", "events": [ACCRUAL, ""]},
        {"op": "last", "events": [ACCRUAL, KNOWLEDGE]},
        {"events": [ACCRUAL, KNOWLEDGE]},
        {"op": "latest", "events": [ACCRUAL, KNOWLEDGE], "note": "x"},
        None,
    ],
)
def test_a_malformed_choice_of_events_is_refused(bad):
    assert any(i.level == "error" for i in validate(document(beginnings=bad)))


def test_the_events_need_the_start_in_words_too():
    assert any(i.level == "error" for i in validate(document(has_beginning=None)))
    doc = document()
    del item(doc)["has_beginning"]
    assert any(i.level == "error" for i in validate(doc))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (vocab.BEGINNING_OPS["latest"], vocab.DURATION),
        (f"<ruleml:Ind>{KNOWLEDGE}</ruleml:Ind>", f"<ruleml:Ind>{ACCRUAL}</ruleml:Ind>"),
        (f"<ruleml:Ind>{KNOWLEDGE}</ruleml:Ind>", ""),
    ],
)
def test_the_profile_checker_refuses_a_broken_term(old, new):
    text = convert(document(), "legalruleml-compact").text
    assert check_profile(text) == []
    start = text.index(vocab.BEGINNINGS)
    assert old in text[start:]
    broken = text[:start] + text[start:].replace(old, new, 1)
    assert any(i.message.startswith("C17: pf:beginnings") for i in check_profile(broken))


@pytest.mark.parametrize("target", sorted(FORMATS))
def test_the_library_writes_the_same_bytes(target):
    doc = document(
        beginnings={"op": "earliest", "events": ['a "b" \\ %', "ends -/ (*", "é ’\n  x"]}
    )
    written = _native.write(doc, target)
    with patch.object(_native, "_library", return_value=None):
        reference = convert(doc, target)
    if _native.fingerprint():
        assert (written.text, written.fragments) == (reference.text, reference.fragments)


def test_the_library_does_not_call_a_malformed_choice_clean():
    assert not _native.is_clean(document(has_beginning=None))
    assert not _native.is_clean(document(beginnings={"op": "latest", "events": [ACCRUAL]}))
