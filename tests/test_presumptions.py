"""Conclusions the law presumes (`presumption`, D33)."""

import copy
import re
from unittest.mock import patch

import pytest
from conftest import ROOT
from helpers import load_reading

from panformal import FORMATS, _native, convert, read, validate, vocab
from panformal.constructs import PRESUMPTION_WORDS
from panformal.formats.legalruleml._check import check as check_profile

FIXTURE = "product-liability-dir-art10"
KINDS = ("rebuttable", "conclusive", "unstated")


def statement(doc: dict, key: str = "art10-2") -> dict:
    return next(s for s in doc["statements"] if s["key"] == key)


def document(**changes) -> dict:
    doc = copy.deepcopy(load_reading(FIXTURE))
    statement(doc).update(changes)
    return doc


def errors(doc: dict) -> list[str]:
    return [i.message for i in validate(doc) if i.level == "error"]


def test_each_fixture_says_only_what_its_text_says():
    ai_act = load_reading("ai-act-art40")
    readings = [
        body
        for s in ai_act["statements"]
        for body in ([a["statement"] for a in s.get("alternatives", [])] or [s])
    ]
    assert [r["presumption"] for r in readings] == [{"kind": "unstated"}] * 4
    directive = load_reading(FIXTURE)
    for key in ("art10-2", "art10-3"):
        presumption = statement(directive, key)["presumption"]
        assert (presumption["kind"], presumption["burden"]) == ("rebuttable", "defendant")
        assert presumption["source"]["ref_id"] == "Article 10(5)"
    assert "presumption" not in statement(directive, "art10-4-defect")  # a court's duty
    animals = load_reading("uk-animal-welfare-act-s31")
    kinds = [s["presumption"]["kind"] for s in animals["statements"] if "presumption" in s]
    assert kinds == ["conclusive", "rebuttable"]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("target", sorted(FORMATS))
def test_every_format_gives_it_back_or_says_it_in_a_comment(target, kind):
    source = {"system_source": "http://example.org/other", "ref_id": "s. 9", "quote": "a \\ “b”"}
    presumption = {"kind": kind, "source": source}
    if kind == "rebuttable":
        presumption["burden"] = "defendant"
    text = convert(document(presumption=presumption), target).text
    if target in ("l4", "catala"):
        assert PRESUMPTION_WORDS[kind] in re.sub(r"\s+((--|#) )?", " ", text)
    if target != "catala":  # its reader reads code, and this is a comment there
        assert statement(read(text, target))["presumption"] == presumption


def test_it_does_not_change_when_the_statement_holds():
    """Without its own facts and comments, the program is the program of a plain rule."""
    plain = document()
    for s in plain["statements"]:
        s.pop("presumption", None)
    marked = convert(document(), "scasp").text.splitlines()
    rules = [line for line in marked if not re.match(r"(presumption|burden)\(|%|$", line)]
    expected = convert(plain, "scasp").text.splitlines()
    assert rules == [line for line in expected if not re.match(r"%|$", line)]


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ({"kind": "maybe"}, "not one of"),
        ({"burden": "defendant"}, "required"),
        ({"kind": "rebuttable", "burden": "nobody"}, "unknown role"),
        ({"kind": "conclusive", "burden": "defendant"}, "only a rebuttable"),
        ({"kind": "unstated", "burden": "defendant"}, "only a rebuttable"),
    ],
)
def test_a_malformed_presumption_is_refused(bad, message):
    doc = document(presumption=bad)
    assert any(message in m for m in errors(doc))
    assert not _native.is_clean(doc)


def test_only_a_constitutive_statement_can_be_one():
    doc = document()
    statement(doc, "art10-4-defect")["presumption"] = {"kind": "unstated"}
    assert errors(doc) == ["only a constitutive statement can be a presumption"]
    assert not _native.is_clean(doc)


def test_the_profile_checker_holds_it_to_its_place():
    text = convert(document(), "legalruleml-compact").text
    assert check_profile(text) == []

    def rules(broken: str) -> list[str]:
        assert broken != text
        return [i.message for i in check_profile(broken)]

    conclusive = text.replace(vocab.PRESUMPTIONS["rebuttable"], vocab.PRESUMPTIONS["conclusive"])
    assert "C26: pf:burden is only beside pf:rebuttable" in rules(conclusive)
    other = text.replace(vocab.PRESUMPTIONS["rebuttable"], vocab.CLOSED)
    assert "C26: pf:presumption names one pf: kind of presumption" in rules(other)
    slot = re.search(
        r"<ruleml:slot>\s*<ruleml:Ind iri=\"[^\"]*#presumption\"/>.*?</ruleml:slot>", text, re.S
    )
    unplaced = text.replace(slot[0], "", 1)
    assert "C26: pf:presumption names one pf: kind of presumption" in rules(unplaced)
    head = text.index('key=":ac-art10-4-defect"')
    end = text.index("</ruleml:Atom>", head)
    moved = unplaced[: end - len(slot[0])] + slot[0] + unplaced[end - len(slot[0]) :]
    message = "C26: a presumption is on a constitutive statement's head atom"
    assert message in rules(moved)


def test_the_vocabulary_file_defines_every_term():
    turtle = (ROOT / "docs" / "profile" / "profile.ttl").read_text("utf-8")
    terms = [vocab.PRESUMPTION, vocab.BURDEN, vocab.BEGINNINGS]
    for iri in terms + [*vocab.PRESUMPTIONS.values(), *vocab.BEGINNING_OPS.values()]:
        assert f"\npf:{iri.removeprefix(vocab.PROFILE_NS)}\n" in turtle


@pytest.mark.parametrize("target", sorted(FORMATS))
def test_the_library_writes_the_same_bytes(target):
    source = {"system_source": "http://example.org/x", "quote": 'say "hi" -/ (* % é'}
    doc = document(presumption={"kind": "rebuttable", "burden": "defendant", "source": source})
    written = _native.write(doc, target)
    with patch.object(_native, "_library", return_value=None):
        reference = convert(doc, target)
    if _native.fingerprint():
        assert (written.text, written.fragments) == (reference.text, reference.fragments)
