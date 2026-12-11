"""LegalRuleML: the profile writer and reader, both serializations, the OASIS examples.

The OASIS XSD schemas ship inside the package (src/panformal/formats/legalruleml/xsd/),
so `panformal check` can validate without a network. The OASIS examples are vendored
under tests/schemas/legalruleml/examples/. The conformance rules have their own tests
in test_profile_check.py.
"""

import subprocess
import sys

import pytest
from conftest import ROOT, fixture_names
from helpers import check_expected, load_reading

from panformal import (
    FORMATS,
    check_profile,
    convert,
    model,
    read,
    read_with_imports,
    validate,
    vocab,
)
from panformal.cli import main
from panformal.formats.legalruleml._check import schema

EXAMPLES = ROOT / "tests" / "schemas" / "legalruleml" / "examples"
FORMS = {"legalruleml": "normal", "legalruleml-compact": "compact"}
LRML = "http://docs.oasis-open.org/legalruleml/ns/v1.0/"
COVERAGE = FORMATS["legalruleml"].coverage
OASIS_EXAMPLES = [
    "ex3-deontic",
    "ex5-section29new",
    "ex9b-alternatives",
    "ex11-maternity_alternatives",
]
NOT_GIVEN = "(not given)"


def _check_valid(form: str, text: str) -> None:
    from lxml import etree

    xsd = schema(form)
    if not xsd.validate(etree.fromstring(text.encode("utf-8"))):
        pytest.fail(f"not valid LegalRuleML: {xsd.error_log.last_error}")


def _round_trip(doc: dict, fmt: str) -> str:
    """Write, check validity and conformance, and require the same model back."""
    text = convert(doc, fmt).text
    _check_valid(FORMS[fmt], text)
    assert check_profile(text) == []
    assert model.dump(read(text, fmt)) == model.dump(model.canonical(doc))
    return text


# --- every fixture -----------------------------------------------------------------


def test_every_construct_is_carried_in_full():
    """The profile has a native or sanctioned home for every model construct."""
    assert {name for name, support in COVERAGE.items() if support.level != "full"} == set()


@pytest.mark.parametrize("fmt", sorted(FORMS))
@pytest.mark.parametrize("name", fixture_names())
def test_fixture_validates_conforms_and_reads_back_exactly(name, fmt):
    _round_trip(load_reading(name), fmt)


@pytest.mark.parametrize("name", fixture_names())
def test_compact_output_is_the_normalized_output_compactified(name):
    from panformal.formats.legalruleml._xml import compactify, parse, serialize

    doc = load_reading(name)
    normal = parse(convert(doc, "legalruleml").text)
    compact = convert(doc, "legalruleml-compact").text
    assert serialize(compactify(normal), declaration=True) == compact


@pytest.mark.parametrize("fmt", sorted(FORMS))
@pytest.mark.parametrize("name", fixture_names())
def test_fragments_are_well_formed_and_keyed_by_statement(name, fmt):
    from lxml import etree

    doc = load_reading(name)
    for sid, fragment in convert(doc, fmt).fragments.items():
        wrapper = etree.fromstring(f"<fragment>{fragment}</fragment>".encode())
        keys = {e.get("key") for e in wrapper.iter() if e.get("key")}
        assert keys & {f"st-{sid}", f"al-{sid}"}, sid


def _without_words(text: str) -> str:
    """Remove every lrml:Comment and lrml:Paraphrase, with the edges that hold them."""
    from lxml import etree

    root = etree.fromstring(text.encode("utf-8"))
    for tag in ("Comment", "Paraphrase"):
        for node in list(root.iter(f"{{{LRML}}}{tag}")):
            parent = node.getparent()
            edge = parent if parent.tag == f"{{{LRML}}}has{tag}" else node
            edge.getparent().remove(edge)
    return etree.tostring(root, encoding="unicode")


def _words_blanked(value: object) -> object:
    """The model as it reads back without words for people (the comment rule).

    A time standard's words are its data (the argument of pf:standard), so they stay.
    """
    if isinstance(value, list):
        return [_words_blanked(v) for v in value]
    if not isinstance(value, dict):
        return value
    out = {k: _words_blanked(v) for k, v in value.items()}
    if "kind" in value and "paraphrase" in value:  # a time item
        if value["kind"] != "standard":
            out["paraphrase"] = NOT_GIVEN
        if "comment" in value:
            out["comment"] = NOT_GIVEN
    elif "paraphrase" in value:  # the modal as drafted
        del out["paraphrase"]
    out.pop("description", None)
    if value.get("kind") == "holds":
        out["rel"] = value["target"]
    for field in ("question", "answer"):
        if field in value:
            out[field] = NOT_GIVEN
    return out


@pytest.mark.parametrize("fmt", sorted(FORMS))
@pytest.mark.parametrize("name", fixture_names())
def test_words_for_people_carry_no_structure(name, fmt):
    """Without any Comment or Paraphrase, only the fields that hold words change."""
    doc = load_reading(name)
    result = read_with_imports(_without_words(convert(doc, fmt).text), fmt)
    assert model.dump(result.doc) == model.dump(model.canonical(_words_blanked(doc)))
    # The profile requires some words (C12, C16, C17, C23): their absence is reported.
    broken = {e.construct for e in result.imports.lost}
    assert broken <= {f"panformal profile C{n}" for n in (12, 16, 17, 23)}
    assert result.imports.approximated == []


@pytest.mark.parametrize("fmt", sorted(FORMS))
def test_a_description_is_the_comment_on_the_rule(fmt):
    """A statement's description, even a reading's, beside the reading's answer."""
    doc = load_reading("ai-act-art6")
    doc["statements"][0]["description"] = "Annex I systems: two tests, <both> & more.\nTwo"
    reading = doc["statements"][2]["alternatives"][1]["statement"]
    reading["description"] = "The second reading."
    text = convert(doc, fmt).text
    assert read(text, fmt) == model.canonical(doc)
    assert check_profile(convert(doc, "legalruleml").text) == []
    without = read_with_imports(_without_words(text), fmt).doc
    assert "description" not in without["statements"][0]


# --- real LegalRuleML: the OASIS examples ------------------------------------------


def _imports(result) -> list[dict]:
    """A reading's import entries, by level, without their places."""
    log = result.imports
    return [
        {"level": level, "construct": e.construct, "detail": e.detail}
        for level, entries in (("lost", log.lost), ("approximated", log.approximated))
        for e in entries
    ]


@pytest.mark.parametrize("example", OASIS_EXAMPLES)
def test_oasis_example_reads_to_pinned_model(example, update):
    """The model, and what the reader could not carry: both pinned (DECISIONS D21)."""
    normal = read_with_imports(
        (EXAMPLES / f"{example}-normal.lrml").read_text("utf-8"), "legalruleml"
    )
    compact = read_with_imports(
        (EXAMPLES / f"{example}-compact.lrml").read_text("utf-8"), "legalruleml"
    )
    assert normal.doc == compact.doc, "the two serializations must give the same model"
    assert _imports(normal) == _imports(compact)
    assert validate(normal.doc) == []
    check_expected(EXAMPLES / f"{example}.model.json", model.dump(normal.doc), update)
    check_expected(EXAMPLES / f"{example}.imports.json", model.dump(_imports(normal)), update)


def test_oasis_example_3_reports_its_fact_and_refuses_in_strict_mode():
    """ex3's FactualStatement fact1 has no model form: it is reported, never dropped."""
    text = (EXAMPLES / "ex3-deontic-normal.lrml").read_text("utf-8")
    result = read_with_imports(text, "legalruleml")
    facts = [e for e in result.imports.lost if e.construct == "lrml:FactualStatement"]
    assert len(facts) == 1 and "/lrml:FactualStatement[1]" in facts[0].where
    assert facts[0].where.startswith("line ")
    with pytest.raises(ValueError, match="strict mode"):
        read(text, "legalruleml")
    report = convert(result.doc, "json", imports=result.imports).report
    assert report.exit_code() == 3
    assert report.to_dict()["lost"][0]["stage"] == "read"


@pytest.mark.parametrize("example", OASIS_EXAMPLES)
def test_compactify_matches_the_oasis_compact_example(example):
    """Our compactifier turns the OASIS normalized example into its compact twin."""
    from panformal.formats.legalruleml._xml import compactify, parse

    normal = compactify(parse((EXAMPLES / f"{example}-normal.lrml").read_text("utf-8")))
    compact = parse((EXAMPLES / f"{example}-compact.lrml").read_text("utf-8"))
    assert _outline(normal) == _outline(compact)


@pytest.mark.parametrize("example", OASIS_EXAMPLES)
def test_oasis_example_is_not_a_profile_document(example):
    text = (EXAMPLES / f"{example}-normal.lrml").read_text("utf-8")
    assert any(i.message.startswith("C2:") for i in check_profile(text))


def _outline(element) -> list:
    """Tags, attributes and text, without positional indexes or schema locations."""
    ignored = {"index", "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation"}
    attrs = sorted((k, v) for k, v in element.attrib.items() if k not in ignored)
    text = " ".join((element.text or "").split())
    return [element.tag, attrs, text, [_outline(c) for c in element]]


def test_reader_refuses_what_is_not_legalruleml():
    with pytest.raises(ValueError, match="lrml:LegalRuleML"):
        read("<other/>", "legalruleml")
    with pytest.raises(ValueError, match="well-formed"):
        read("<lrml:LegalRuleML", "legalruleml")


def test_reader_does_not_fetch_external_entities(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET")
    text = (
        f'<!DOCTYPE x [<!ENTITY e SYSTEM "file://{secret}">]>'
        f'<lrml:LegalRuleML xmlns:lrml="{LRML}" xml:base="http://example.org/a">'
        "<lrml:Comment>&e;</lrml:Comment></lrml:LegalRuleML>"
    )
    with pytest.raises(ValueError, match="Entity 'e' not defined"):
        read(text, "legalruleml")


def test_reader_refuses_another_profile_version():
    text = convert(load_reading("gdpr-art33-1"), "legalruleml").text
    other = text.replace(vocab.PROFILE_VERSION_IRI, f"{vocab.PROFILE}/9.9")
    with pytest.raises(ValueError) as refused:
        read(other, "legalruleml")
    assert any("C2" in issue for issue in refused.value.issues)
    with pytest.raises(ValueError, match="claims profile"):
        read_with_imports(other, "legalruleml")


def test_a_profile_document_that_breaks_a_rule_is_refused_or_reported():
    """An unknown Rule/@style would read as open: never silently (DECISIONS D21)."""
    text = (ROOT / "fixtures" / "gdpr-art17" / "reading.lrml").read_text("utf-8")
    assert f'style="{vocab.CLOSED}"' in text
    broken = text.replace(f'style="{vocab.CLOSED}"', 'style="http://example.org/style#mine"')
    with pytest.raises(ValueError) as refused:
        read(broken, "legalruleml")
    assert any(issue.startswith("lost: panformal profile C14") for issue in refused.value.issues)
    result = read_with_imports(broken, "legalruleml")
    closed_rules = text.count(f'style="{vocab.CLOSED}"')
    assert [e.construct for e in result.imports.lost] == ["panformal profile C14"] * closed_rules
    assert not any(s.get("closed") for s in result.doc["statements"])
    assert convert(result.doc, "json", imports=result.imports).exit_code() == 3


# --- the library and the command line ----------------------------------------------


def test_importing_panformal_does_not_load_lxml():
    code = "import sys, panformal; print('lxml' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True)
    assert out.stdout.strip() == "False"


def test_both_formats_share_one_coverage_table():
    assert FORMATS["legalruleml"].coverage is FORMATS["legalruleml-compact"].coverage
    assert FORMATS["legalruleml"].output_version == FORMATS["legalruleml-compact"].output_version


def test_cli_lrml_form_picks_the_serialization(tmp_path, capsys):
    source = ROOT / "fixtures" / "gdpr-art33-1" / "reading.lrml"
    out = tmp_path / "out.lrml"
    assert main([str(source), "-t", "legalruleml", "--lrml-form", "compact", "-o", str(out)]) == 0
    expected = convert(load_reading("gdpr-art33-1"), "legalruleml-compact").text
    assert out.read_text("utf-8") == expected
    assert main([str(source), "-t", "l4", "--lrml-form", "compact"]) == 1
    assert "only to -t legalruleml" in capsys.readouterr().err


# --- synthetic readings: the paths the fixtures do not reach -------------------------

SRC = "http://example.org/act"
OTHER = "http://example.org/other-act"
BASE = "https://example.org/readings/synthetic/"
QUOTE = {"system_source": SRC, "ref_id": "s 1", "quote": "the words"}


def _synthetic() -> dict:
    return {
        "profile_version": model.VERSION,
        "base": BASE,
        "primary_source": {"same_as": SRC},
        "roles": [{"key": "a", "label": "party A"}, {"key": "b", "label": "party B"}],
        "statements": [
            {
                "key": "s1",
                "modality": None,
                "bearer": "a",
                "auxiliary_party": "b",
                "action": {"text": "A is liable to B", "source": QUOTE},
                "object": {"text": "the debt", "source": {"system_source": OTHER}},
                "source": QUOTE,
                "jurisdiction": vocab.EXTENTS["E+W"],
            },
            {
                "key": "s2",
                "modality": "right",
                "bearer": "b",
                "action": {"text": "claim interest"},
                "if": {"op": "atom", "kind": "fact", "rel": "the debt is late"},
                "times": [
                    {"kind": "period", "paraphrase": "for 1.5 days",
                     "duration": {"numeric_duration": 1.5, "unit_type": "day"}},
                    {"kind": "until", "paraphrase": "until 31 December 2030", "duration": None,
                     "comment": "a date", "date": "2030-12-31"},
                    {"kind": "deadline", "paraphrase": "within 2 working days",
                     "duration": {"numeric_duration": 2, "unit_type": "working_day"},
                     "comparator": "<=", "conforms_to": "uk-interpretation-act-1978"},
                ],
                "relations": [
                    {"type": "override", "target": "http://example.org/x#rule", "inferred": False,
                     "source": QUOTE},
                    {"type": "reparation", "target": "s3", "inferred": False, "source": QUOTE},
                ],
                "source": {"system_source": SRC},
            },
            {
                "key": "s3",
                "modality": "prohibition",
                "bearer": "a",
                "action": {"text": "withhold payment"},
                "source": {"system_source": SRC},
            },
        ],
    }  # fmt: skip


@pytest.mark.parametrize("fmt", sorted(FORMS))
def test_synthetic_reading_validates_and_round_trips(fmt):
    doc = _synthetic()
    assert validate(doc) == []
    text = _round_trip(doc, fmt)
    assert 'sameAs="http://example.org/other-act"' in text
    assert f'sameAs="{vocab.EXTENTS["E+W"]}"' in text


def test_a_reading_without_a_base_gets_one_from_its_content():
    doc = _synthetic()
    del doc["base"]
    text = convert(doc, "legalruleml").text
    assert 'xml:base="ni:///sha-256;' in text
    assert vocab.DERIVED_BASE in text  # the register says the base was derived
    assert convert(doc, "legalruleml").text == text  # the same content, the same base
    # The derived base says nothing the content does not, so it is not read (D21).
    assert model.dump(read(text, "legalruleml")) == model.dump(doc)
    doc["base"] = "ni:///sha-256;another"
    assert read(convert(doc, "legalruleml").text, "legalruleml")["base"] == doc["base"]


def test_an_explicit_base_equal_to_the_derived_one_is_kept():
    """The review's case: a stated base is part of the reading, whatever its value."""
    from panformal.formats.legalruleml._write import base_of

    doc = _synthetic()
    del doc["base"]
    doc["base"] = base_of(doc)
    for fmt in sorted(FORMS):
        text = convert(doc, fmt).text
        assert vocab.DERIVED_BASE not in text
        assert read(text, fmt)["base"] == doc["base"]


def test_a_false_derived_base_is_refused():
    doc = _synthetic()
    del doc["base"]
    text = convert(doc, "legalruleml").text
    with pytest.raises(ValueError, match="derived from the content"):
        read(text.replace("the debt is late", "the debt is overdue"), "legalruleml")


def _with_relations(*relations: dict, ambiguous: bool = False) -> dict:
    """The synthetic reading, with s3 given alternatives if asked, and s2's relations set."""
    doc = _synthetic()
    s2, s3 = doc["statements"][1], doc["statements"][2]
    s2["relations"] = list(relations)
    if ambiguous:
        other = dict(s3, key="s3.b", action={"text": "delay payment"})
        doc["statements"][2] = {
            "key": "s3",
            "question": "Which act?",
            "alternatives": [
                {"primary": True, "answer": "withhold", "statement": dict(s3, key="s3.a")},
                {"primary": False, "answer": "delay", "statement": other},
            ],
            "source": {"system_source": SRC},
        }
    assert validate(doc) == []
    return doc


@pytest.mark.parametrize("fmt", sorted(FORMS))
def test_relation_to_an_ambiguous_statement_targets_each_alternative(fmt):
    doc = _with_relations(
        {"type": "override", "target": "s3", "inferred": True},
        {"type": "reparation", "target": "s3", "inferred": False, "source": QUOTE},
        ambiguous=True,
    )
    text = _round_trip(doc, fmt)
    assert 'under="#st-s3.a"' in text and 'under="#st-s3.b"' in text


def test_relation_to_one_alternative_stays_on_that_alternative():
    doc = _with_relations({"type": "override", "target": "s3.b", "inferred": True},
                          ambiguous=True)  # fmt: skip
    back = read(_round_trip(doc, "legalruleml"), "legalruleml")
    assert back["statements"][1]["relations"][0]["target"] == "s3.b"


@pytest.mark.parametrize("fmt", sorted(FORMS))
def test_two_relations_with_the_same_type_and_target_both_read_back(fmt):
    doc = _with_relations(
        {"type": "override", "target": "s3", "inferred": True},
        {"type": "override", "target": "s3", "inferred": False, "source": QUOTE},
    )
    _round_trip(doc, fmt)


def test_external_target_is_an_lrml_source():
    external = "http://example.org/x#rule"
    doc = _with_relations({"type": "override", "target": external, "inferred": True})
    text = _round_trip(doc, "legalruleml")
    assert f'<lrml:Source key="sr-0-s2" sameAs="{external}"/>' in text
    assert 'under="#sr-0-s2"' in text


def test_external_and_internal_relations_keep_their_order():
    doc = _with_relations(
        {"type": "reparation", "target": "s3", "inferred": True},
        {"type": "override", "target": "http://example.org/x#rule", "inferred": True},
        {"type": "override", "target": "s3", "inferred": True},
    )
    _round_trip(doc, "legalruleml")


def test_a_remedy_applies_on_the_breach_in_its_own_antecedent():
    """PROFILE.md 8.2: the Violation sits beside the remedy's own conditions."""
    doc = _with_relations({"type": "reparation", "target": "s3", "inferred": False,
                           "source": QUOTE})  # fmt: skip
    text = _round_trip(doc, "legalruleml")
    assert '<ruleml:And key=":cn-r-s2">' in text
    assert '<lrml:Violation key="re-0-s2" keyref="#st-s3"/>' in text
    assert "PenaltyStatement" not in text  # s2 has conditions: no native penalty


def test_a_constitutive_remedy_has_no_penalty_statement():
    doc = _with_relations()
    doc["statements"][0]["relations"] = [{"type": "reparation", "target": "s3", "inferred": True}]
    text = _round_trip(doc, "legalruleml")
    assert "PenaltyStatement" not in text
    assert f'<lrml:Violation key="re-0-s1" keyref="#st-s3" type="{vocab.INFERRED}"/>' in text


@pytest.mark.parametrize("fmt", sorted(FORMS))
def test_an_unconditional_deontic_remedy_also_has_a_native_penalty(fmt):
    doc = _with_relations()
    s2, s3 = doc["statements"][1], doc["statements"][2]
    del s2["if"]
    s2["times"] = s2["times"][:1]  # no date of application
    s3["modality"] = "obligation"
    s2["relations"] = [{"type": "reparation", "target": "s3", "inferred": True}]
    text = _round_trip(doc, fmt)
    assert '<lrml:Right keyref="#dn-s2"/>' in text
    assert "rn-0-s2" in text and "appliesPenalty" in text
    s2["relations"] = [{"type": "reparation", "target": "s1", "inferred": True}]
    assert "PenaltyStatement" not in _round_trip(doc, fmt)  # s1 is no duty


def test_time_items_speak_of_one_occurrence_of_the_action():
    """PROFILE.md 7.2: Exists occurrence, shared by the action and each time item."""
    text = _round_trip(_synthetic(), "legalruleml")
    exists = text.index('<ruleml:Exists key=":ex-s2">')
    assert "<ruleml:Var>occurrence</ruleml:Var>" in text[exists : exists + 200]
    assert ":ex-s1" not in text  # no time items, no quantifier


def test_a_quote_selects_in_the_provision_iri_where_one_is_derived():
    from panformal.formats.legalruleml._profile import provision_iri

    eli = "http://data.europa.eu/eli/reg/2016/679/oj"
    uk = "http://www.legislation.gov.uk/id/ukpga/2015/15"
    assert provision_iri(eli, "Article 33(1)") == eli.replace("/oj", "/art_33/par_1/oj")
    assert provision_iri(eli, "Article 4") == eli.replace("/oj", "/art_4/oj")
    assert provision_iri(eli, "Article 34(3)(a)") is None
    assert provision_iri(uk, "section 24(1)(a)") == f"{uk}/section/24/1/a"
    assert provision_iri(uk, "Part 2, Chapter 2") is None
    text = (ROOT / "fixtures" / "gdpr-art33-1" / "reading.lrml").read_text("utf-8")
    assert 'sameAs="http://data.europa.eu/eli/reg/2016/679/art_33/par_1/oj#selector(' in text


@pytest.mark.parametrize("fmt", sorted(FORMS))
def test_whitespace_only_texts_read_back_exactly(fmt):
    doc = _synthetic()
    s2 = doc["statements"][1]
    s2["action"] = {"text": " "}
    s2["object"] = {"text": "\t"}
    s2["if"] = {"op": "atom", "kind": "fact", "rel": "  "}
    assert validate(doc) == []
    back = read(convert(doc, fmt).text, fmt)["statements"][1]
    assert (back["action"], back["object"]) == ({"text": " "}, {"text": "\t"})
    assert back["if"]["rel"] == "  "


def test_a_repeated_quote_carries_its_prefix_in_the_selector():
    doc = _synthetic()
    doc["statements"][2]["source"] = QUOTE | {"prefix": "all of "}
    text = _round_trip(doc, "legalruleml")
    assert "#selector(type=TextQuoteSelector,exact=the%20words,prefix=all%20of%20)" in text


# --- LegalRuleML that panformal did not write -----------------------------------------

RULEML = "http://ruleml.org/spec"


def _foreign(condition: str, extra: str = "") -> str:
    """A minimal compact LegalRuleML document: one obligation with the given condition."""
    return (
        f'<lrml:LegalRuleML xmlns:lrml="{LRML}" xmlns:ruleml="{RULEML}" '
        'xml:base="http://example.org/act">'
        '<lrml:Statements key="ss">'
        '<lrml:PrescriptiveStatement key="ps1"><ruleml:Rule key=":r1">'
        f"<ruleml:if>{condition}</ruleml:if>"
        "<ruleml:then><lrml:Obligation><ruleml:Atom><ruleml:Rel>pay</ruleml:Rel>"
        "</ruleml:Atom></lrml:Obligation></ruleml:then>"
        f"</ruleml:Rule></lrml:PrescriptiveStatement>{extra}"
        "</lrml:Statements></lrml:LegalRuleML>"
    )


ATOM = "<ruleml:Atom><ruleml:Rel>proved</ruleml:Rel></ruleml:Atom>"


def _lenient(text: str):
    return read_with_imports(text, "legalruleml")


def test_naf_is_read_as_a_fact_not_as_belnap_negation():
    """Naf of an unknown is true; model `neg` of neither stays neither. So no `neg`."""
    result = _lenient(_foreign(f"<ruleml:Naf>{ATOM}</ruleml:Naf>"))
    statement = result.doc["statements"][0]
    assert statement["if"] == {"op": "atom", "kind": "fact", "rel": "Naf(proved)"}
    assert [e.construct for e in result.imports.approximated] == ["ruleml:Naf"]


def test_neg_is_read_as_neg():
    statement = read(_foreign(f"<ruleml:Neg>{ATOM}</ruleml:Neg>"), "legalruleml")["statements"][0]
    assert statement["if"]["op"] == "neg"


def test_a_data_value_as_a_condition_is_reported():
    """A published encoding writes `<Data>true</Data>` as a condition (D21)."""
    text = _foreign("<ruleml:Data>true</ruleml:Data>")
    assert [e.construct for e in _lenient(text).imports.approximated] == ["ruleml:Data"]
    with pytest.raises(ValueError, match="strict mode"):
        read(text, "legalruleml")


def test_a_negated_obligation_content_is_reported():
    """A published encoding negates a deontic's content: read as words, reported lost."""
    pay = "<ruleml:Atom><ruleml:Rel>pay</ruleml:Rel></ruleml:Atom>"
    text = _foreign(ATOM).replace(pay, f"<ruleml:Neg>{pay}</ruleml:Neg>")
    result = _lenient(text)
    assert result.doc["statements"][0]["action"] == {"text": "Neg(pay)"}
    assert [e.construct for e in result.imports.lost] == ["ruleml:Neg"]


def test_a_document_with_no_statement_says_so():
    text = (
        f'<lrml:LegalRuleML xmlns:lrml="{LRML}" xml:base="http://example.org/act">'
        '<lrml:LegalSources><lrml:LegalSource key="s" sameAs="http://example.org/act"/>'
        "</lrml:LegalSources></lrml:LegalRuleML>"
    )
    log = _lenient(text).imports
    assert [e.construct for e in log.lost] == ["lrml:LegalRuleML"]


def test_reader_refuses_a_relation_whose_target_names_nothing():
    override = '<lrml:hasQualification><lrml:Override over="#ps1" under="#nowhere"/>'
    text = _foreign(ATOM, override + "</lrml:hasQualification>")
    with pytest.raises(ValueError, match="names no statement and no source"):
        _lenient(text)


def test_an_override_may_name_the_rule_inside_a_statement():
    """OASIS example 12 points Override@under at a ruleml:Rule key, not the statement."""
    second = (
        '<lrml:PrescriptiveStatement key="ps2"><ruleml:Rule key=":r2"><ruleml:then>'
        "<lrml:Obligation><ruleml:Atom><ruleml:Rel>refund</ruleml:Rel></ruleml:Atom>"
        "</lrml:Obligation></ruleml:then></ruleml:Rule></lrml:PrescriptiveStatement>"
        '<lrml:OverrideStatement key="os"><lrml:Override over="#ps1" under="#r2"/>'
        "</lrml:OverrideStatement>"
    )
    statement = _lenient(_foreign(ATOM, second)).doc["statements"][0]
    assert statement["relations"] == [{"type": "override", "target": "ps2", "inferred": True}]


@pytest.mark.parametrize("fmt", sorted(FORMS))
def test_a_judgement_in_a_constitutive_conclusion_is_valid(fmt):
    """LegalRuleML 1.0 allows only atoms in a conjunction in a `then`: a time standard
    there is a bare pf:standard atom, and a judged requirement is typed in the register.
    Before D21 the writer put a pf:Judgement Operation there, which the XSD refuses."""
    doc = _synthetic()
    s1 = doc["statements"][0]
    s1["requirements"] = {
        "op": "and",
        "formulas": [
            {"op": "atom", "kind": "judgement", "rel": "the debt is fair"},
            {"op": "atom", "kind": "fact", "rel": "the debt is due"},
        ],
    }
    s1["times"] = [{"kind": "standard", "paraphrase": "promptly", "duration": None,
                    "comment": "no number"}]  # fmt: skip
    text = _round_trip(doc, fmt)
    assert f'<ruleml:Ind iri="{vocab.JUDGEMENT}"/>' in text
    assert "fs-judged" in text
