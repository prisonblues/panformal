"""Validation: the schema's shape checks and the consistency checks it cannot express."""

import copy

import pytest
from conftest import FIXTURES
from helpers import load_reading
from test_report import fake_format

from panformal import (
    InvalidDocument,
    check_profile,
    convert,
    formats,
    model,
    read_with_imports,
    validate,
)


def minimal() -> dict:
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": "urn:example:act"},
        "roles": [{"key": "p", "label": "person"}],
        "statements": [statement("s1"), statement("s2")],
    }


def statement(sid: str, **extra) -> dict:
    return {
        "key": sid,
        "modality": "obligation",
        "bearer": "p",
        "action": {"text": "act"},
        "source": {"system_source": "urn:example:act"},
        **extra,
    }


def errors(doc) -> list[tuple[str, str]]:
    return [(i.where, i.message) for i in validate(doc) if i.level == "error"]


def test_minimal_document_is_valid():
    assert validate(minimal()) == []


def test_schema_version_matches_the_profile_version():
    assert model.SCHEMA["properties"]["profile_version"]["const"] == model.VERSION


def test_constitutive_statement_has_a_null_modality():
    doc = minimal()
    doc["statements"][0]["modality"] = None
    assert errors(doc) == []
    doc["statements"][0]["modality"] = "constitutive"
    assert errors(doc)


def test_missing_modality_is_reported_at_its_statement():
    doc = minimal()
    del doc["statements"][1]["modality"]
    assert [w for w, _ in errors(doc)] == ["statements[1]"]


def test_unknown_field_is_rejected():
    doc = minimal()
    doc["statements"][0]["colour"] = "red"
    assert errors(doc)


def test_judgement_cannot_carry_a_target_and_holds_needs_one():
    doc = minimal()
    doc["statements"][0]["if"] = {"op": "atom", "kind": "holds", "rel": "x"}
    assert errors(doc)
    judged = {"op": "atom", "kind": "judgement", "rel": "x", "target": "s2"}
    doc["statements"][0]["if"] = judged
    assert errors(doc)


def test_null_duration_needs_a_comment():
    doc = minimal()
    item = {"kind": "standard", "paraphrase": "promptly", "duration": None}
    doc["statements"][0]["times"] = [item]
    assert errors(doc)
    doc["statements"][0]["times"][0]["comment"] = "no number in the text"
    assert errors(doc) == []


def test_unknown_bearer_is_an_error():
    doc = minimal()
    doc["statements"][0]["bearer"] = "nobody"
    assert errors(doc) == [("statements[0].bearer", "unknown role 'nobody'")]


def test_unknown_auxiliary_party_is_an_error():
    doc = minimal()
    doc["statements"][0]["auxiliary_party"] = "nobody"
    assert errors(doc) == [("statements[0].auxiliary_party", "unknown role 'nobody'")]


def test_a_closed_rule_needs_an_if_part():
    doc = minimal()
    doc["statements"][0]["closed"] = True
    assert errors(doc) == [("statements[0].closed", "a closed rule needs an if-part")]
    doc["statements"][0]["if"] = {"op": "atom", "kind": "fact", "rel": "x"}
    assert errors(doc) == []


def test_duplicate_statement_keys_are_errors():
    doc = minimal()
    doc["statements"][1]["key"] = "s1"
    assert ("statements[1].key", "duplicate statement key 's1'") in errors(doc)


def test_role_hierarchy_cycle_is_an_error():
    doc = minimal()
    doc["roles"] = [
        {"key": "a", "label": "a", "sub_class_of": "b"},
        {"key": "b", "label": "b", "sub_class_of": "a"},
    ]
    doc["statements"] = [statement("s1", bearer="a")]
    assert any("cycle" in m for _, m in errors(doc))


def test_unresolved_local_target_is_an_error_but_a_uri_is_not():
    doc = minimal()
    rel = {"type": "override", "target": "missing", "inferred": True}
    doc["statements"][0]["relations"] = [rel]
    assert [w for w, _ in errors(doc)] == ["statements[0].relations[0].target"]
    rel["target"] = "urn:example:other-act#art_1"
    assert errors(doc) == []


def test_relation_stated_in_the_text_needs_a_quote():
    doc = minimal()
    doc["statements"][0]["relations"] = [{"type": "override", "target": "s2", "inferred": False}]
    assert errors(doc)


def test_override_cycle_is_a_warning_not_an_error():
    doc = minimal()
    doc["statements"][0]["relations"] = [{"type": "override", "target": "s2", "inferred": True}]
    doc["statements"][1]["relations"] = [{"type": "override", "target": "s1", "inferred": True}]
    issues = validate(doc)
    assert [i.level for i in issues] == ["warning"]
    assert "s1, s2" in issues[0].message


def test_alternatives_need_exactly_one_primary():
    doc = load_reading("gdpr-art34-3")
    alternatives = doc["statements"][1]["alternatives"]
    alternatives[1]["primary"] = True
    assert any("exactly one primary" in m for _, m in errors(doc))


def test_ambiguous_statement_keeps_its_content_in_the_alternatives():
    doc = load_reading("gdpr-art34-3")
    doc["statements"][1]["modality"] = "permission"
    assert errors(doc)


def test_offsets_are_not_stored_but_a_prefix_may_place_a_quote():
    doc = minimal()
    doc["statements"][0]["source"].update(start=10, end=20)
    assert errors(doc)
    doc = minimal()
    doc["statements"][0]["source"]["prefix"] = "the words before"
    assert errors(doc), "a prefix needs a quote"
    doc["statements"][0]["source"]["quote"] = "the quote"
    assert errors(doc) == []


def test_base_and_source_iris_are_absolute_without_a_fragment():
    doc = minimal()
    doc["base"] = "https://example.org/reading#here"
    doc["statements"][0]["source"]["system_source"] = "not-an-iri"
    assert sorted(where for where, _ in errors(doc)) == [
        "base",
        "statements[0].source.system_source",
    ]


def test_locate_finds_a_quote_from_its_words_and_prefix():
    text = "a duty to act, and a duty to act again"
    assert model.locate({"quote": "act again"}, text) == (29, 38)
    with pytest.raises(ValueError, match="more than once"):
        model.locate({"quote": "a duty to act"}, text)
    assert model.locate({"quote": "act", "prefix": "and a duty to "}, text) == (29, 32)


def test_convert_refuses_an_invalid_document():
    doc = minimal()
    doc["statements"][0]["bearer"] = "nobody"
    with pytest.raises(InvalidDocument) as exc:
        convert(doc, "l4")
    assert exc.value.issues[0].where == "statements[0].bearer"


def test_convert_without_validation_trusts_the_caller(monkeypatch):
    monkeypatch.setitem(formats.FORMATS, "fake", fake_format())
    doc = copy.deepcopy(minimal())
    doc["statements"][0]["bearer"] = "nobody"
    assert convert(doc, "fake", validate=False).report.lossless


def test_control_characters_are_rejected_where_they_occur():
    doc = minimal()
    doc["statements"][0]["action"]["text"] = "notify\x0cthe authority"
    assert errors(doc) == [
        ("statements[0].action.text", "a string holds the control character U+000C")
    ]
    doc["statements"][0]["action"]["text"] = "notify\tthe\nauthority\u00a0now"
    assert errors(doc) == []


def test_a_date_must_be_a_real_calendar_day():
    doc = minimal()
    item = {"kind": "from_date", "paraphrase": "from 30 February", "duration": None}
    item |= {"comment": "a date, not a period", "date": "2025-02-30"}
    doc["statements"][0]["times"] = [item]
    assert errors(doc) == [("statements[0].times[0].date", "'2025-02-30' is not a real date")]
    item["date"] = "2024-02-29"
    assert errors(doc) == []


def test_a_conforming_profile_document_can_still_read_to_an_invalid_model():
    """Why reading validates the model even after the profile check (D27): the profile's
    rules do not imply the schema. Here an action's words are emptied; the document still
    conforms to C1 to C25, but the model it reads to breaks the schema's minLength."""
    words = "<ruleml:Rel>be considered to be an essential entity</ruleml:Rel>"
    text = (FIXTURES / "nis2-art3" / "reading.lrml").read_text("utf-8")
    assert text.count(words) == 1
    text = text.replace(words, "<ruleml:Rel></ruleml:Rel>")
    assert check_profile(text) == []
    doc = read_with_imports(text, "legalruleml", validate=False, verify=False).doc
    assert doc["statements"][0]["action"]["text"] == ""
    with pytest.raises(InvalidDocument, match="should be non-empty"):
        read_with_imports(text, "legalruleml")


def test_primary_source_iri_version_date_keys_and_finite_durations():
    doc = minimal()
    doc["primary_source"]["same_as"] = "local"
    doc["primary_source"]["version_date"] = "2020-01-01\n"
    doc["statements"][0]["key"] = "s1\n"
    doc["roles"][0]["key"] = "p\n"
    doc["statements"][0]["bearer"] = "p\n"
    doc["statements"][1]["bearer"] = "p\n"
    where = {w for w, _ in errors(doc)}
    assert {
        "primary_source.same_as",
        "primary_source.version_date",
        "statements[0].key",
        "roles[0].key",
    } <= where

    doc = minimal()
    doc["primary_source"]["version_date"] = "2025-02-30"
    assert errors(doc) == [("primary_source.version_date", "'2025-02-30' is not a real date")]

    doc = minimal()
    doc["statements"][0]["times"] = [
        {
            "kind": "deadline",
            "paraphrase": "forever",
            "duration": {"numeric_duration": float("inf"), "unit_type": "day"},
        }
    ]
    assert errors(doc) == [
        ("statements[0].times[0].duration.numeric_duration", "duration must be a finite number")
    ]


def test_large_integral_float_durations_canonicalise_and_round_trip():
    for value in (1e23, 1.2345678901234567e20):
        doc = minimal()
        doc["statements"][0]["times"] = [
            {
                "kind": "deadline",
                "paraphrase": "a long time",
                "duration": {"numeric_duration": value, "unit_type": "day"},
            }
        ]
        assert validate(doc) == []
        result = convert(doc, "lean")
        assert result.report.critical == []
        assert result.report.stages["verify"]["result"] == "ok"
