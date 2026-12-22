"""The profile's conformance rules, C1 to C26: each one catches what it is for.

Every test starts from one conformant document, breaks it in one way, and checks that
the rule for that fault reports it. The fixtures themselves are checked in
test_fixtures.py.
"""

import re

import pytest
from conftest import ROOT

from panformal import check_profile, convert, model, vocab
from panformal.cli import main

LRML = "http://docs.oasis-open.org/legalruleml/ns/v1.0/"
RULEML = "http://ruleml.org/spec"
NS = {"lrml": LRML, "ruleml": RULEML}
SRC = "http://example.org/act"
BASE = "https://example.org/readings/check/"
QUOTE = {"system_source": SRC, "ref_id": "s 1", "quote": "the words"}
PF = vocab.PROFILE_NS


def _doc() -> dict:
    """A reading that reaches every part of the profile the rules talk about."""
    s3 = {"key": "s3.a", "modality": "prohibition", "bearer": "a",
          "action": {"text": "withhold payment"}, "source": {"system_source": SRC}}  # fmt: skip
    return {
        "profile_version": model.VERSION,
        "base": BASE,
        "primary_source": {"same_as": SRC, "title": "An Act", "version_date": "2020-01-01"},
        "roles": [
            {"key": "a", "label": "party A", "sub_class_of": "b", "source": QUOTE},
            {"key": "b", "label": "party B"},
        ],
        "terms": [{"key": "debt", "label": "debt", "source": QUOTE}],
        "statements": [
            {
                "key": "s1", "modality": None, "bearer": "a", "auxiliary_party": "b",
                "action": {"text": "A is liable to B", "source": QUOTE},
                "if": {"op": "atom", "kind": "judgement", "rel": "it is fair"},
                "closed": True,
                "source": QUOTE,
                "jurisdiction": vocab.EXTENTS["E+W"],
            },
            {
                "key": "s2", "modality": "right", "bearer": "b",
                "action": {"text": "claim interest"},
                "if": {"op": "and", "formulas": [
                    {"op": "atom", "kind": "fact", "rel": "the debt is late"},
                    {"op": "atom", "kind": "holds", "rel": "s1 holds", "target": "s1"},
                ]},
                "times": [
                    {"kind": "deadline", "paraphrase": "within 1.5 days",
                     "duration": {"numeric_duration": 1.5, "unit_type": "day"}, "comparator": "<=",
                     "conforms_to": "eu-1182-71"},
                    {"kind": "standard", "paraphrase": "promptly", "duration": None,
                     "comment": "no number"},
                    {"kind": "until", "paraphrase": "until 2030", "duration": None,
                     "comment": "a date", "date": "2030-12-31"},
                ],
                "relations": [
                    {"type": "override", "target": "s3", "inferred": True},
                    {"type": "reparation", "target": "s1", "inferred": False, "source": QUOTE},
                    {"type": "override", "target": "http://example.org/x#r", "inferred": True},
                ],
                "source": {"system_source": SRC},
            },
            {
                "key": "s3", "question": "Which act?",
                "alternatives": [
                    {"primary": True, "answer": "withhold", "statement": s3},
                    {"primary": False, "answer": "delay",
                     "statement": dict(s3, key="s3.b", action={"text": "delay payment"})},
                ],
                "source": {"system_source": SRC},
            },
        ],
    }  # fmt: skip


@pytest.fixture(scope="module")
def text() -> str:
    doc = _doc()
    assert model.validate(doc) == []
    return convert(doc, "legalruleml").text


def _rules(text: str) -> set[int]:
    return {int(re.match(r"C(\d+):", i.message).group(1)) for i in check_profile(text)}


def _edit(text: str, change) -> str:
    """Apply `change(root)` to a parsed copy and serialize it again."""
    from lxml import etree

    root = etree.fromstring(text.encode("utf-8"))
    change(root)
    return etree.tostring(root, encoding="unicode")


def _one(root, path: str):
    found = root.xpath(path, namespaces=NS)
    assert found, path
    return found[0]


def _drop(root, path: str) -> None:
    node = _one(root, path)
    node.getparent().remove(node)


def test_the_starting_document_conforms_in_both_serializations(text):
    assert check_profile(text) == []
    assert check_profile(convert(_doc(), "legalruleml-compact").text) == []


def test_c1_schema_indexes_iris_and_unique_keys(text):
    assert 1 in _rules(text.replace("<lrml:hasRoles>", "<lrml:hasRoles><lrml:Bogus/>", 1))
    assert 1 in _rules(text.replace('key=":ru-s1"', 'key=":ac-s1"'))
    assert 1 in _rules(text.replace('index="2"', 'index="3"', 1))
    assert 1 in _rules(text.replace(f'sameAs="{SRC}"', 'sameAs="not an iri"', 1))


def test_c2_the_document_claims_the_profile(text):
    assert 2 in _rules(text.replace(f'type="{vocab.DOCUMENT}"', "", 1))
    assert 2 in _rules(text.replace(vocab.PROFILE_VERSION_IRI, f"{vocab.PROFILE}/9.9"))
    assert 2 in _rules(text.replace(f'xml:base="{BASE}"', f'xml:base="{BASE}#x"'))


def test_c3_only_lrml_and_ruleml_and_words_only_in_comments(text):
    foreign = '<lrml:Comment>Which act?<x:y xmlns:x="urn:x"/></lrml:Comment>'
    assert 3 in _rules(text.replace("<lrml:Comment>Which act?</lrml:Comment>", foreign))


def test_c4_one_primary_source(text):
    assert 4 in _rules(text.replace(f' type="{vocab.PRIMARY_SOURCE}"', ""))


def test_c5_references_resolve(text):
    assert 5 in _rules(text.replace('keyref="#as-s1"', 'keyref="#nowhere"'))
    assert 5 in _rules(text.replace(f'iri="{BASE}#pa-b"', f'iri="{BASE}#pa-nobody"', 1))


def test_c6_profile_terms_only_in_their_places(text):
    assert 6 in _rules(text.replace(f"{PF}closed", f"{PF}open"))
    assert 6 in _rules(text.replace(f'iri="{PF}comparator"', f'iri="{PF}compares"'))
    moved = text.replace(f'type="{vocab.INFERRED}"', f'type="{vocab.PRIMARY_READING}"', 1)
    assert 6 in _rules(moved)


def test_c7_every_statement_has_one_source(text):
    def twice(root):
        association = _one(root, "//lrml:Association[lrml:toTarget/@keyref='#st-s1']")
        association.getparent().getparent().append(_copy(association.getparent()))

    assert 7 in _rules(_edit(text, twice))
    assert 7 in _rules(
        _edit(
            text,
            lambda r: _drop(
                r, "//lrml:hasAssociation[lrml:Association/lrml:toTarget/@keyref='#al-s3']"
            ),
        )
    )


def _copy(node):
    from copy import deepcopy

    return deepcopy(node)


def test_c8_one_provision_and_one_quote_from_the_same_act(text):
    def two_quotes(root):
        association = _one(root, "//lrml:Association[lrml:toTarget/@keyref='#st-s1']")
        association.insert(0, _copy(association[1]))

    assert 8 in _rules(_edit(text, two_quotes))
    assert 8 in _rules(
        text.replace(f'refIDSystemSource="{SRC}"', 'refIDSystemSource="http://o.org/a"')
    )


def test_c9_party_slots_name_a_role_by_its_label(text):
    assert 9 in _rules(text.replace(">party B</ruleml:Ind>", ">someone else</ruleml:Ind>", 1))
    assert 9 in _rules(text.replace(f'iri="{BASE}#pa-b">', f'iri="{BASE}#te-debt">', 1))


def test_c10_roles_have_one_label_and_no_cycle(text):
    assert 10 in _rules(
        _edit(text, lambda r: _drop(r, "//lrml:hasStatement[lrml:FactualStatement/@key='fs-pa-b']"))
    )

    def cycle(root):
        fact = _one(root, "//lrml:FactualStatement[@key='fs-pa-a']")
        flipped = _copy(fact)
        flipped.set("key", "fs-pa-b2")
        atom = _one(flipped, f".//ruleml:Atom[ruleml:op/ruleml:Rel/@iri='{vocab.SUB_CLASS_OF}']")
        first, second = atom.xpath("ruleml:arg/ruleml:Ind", namespaces=NS)
        first.set("iri", f"{BASE}#pa-b")
        second.set("iri", f"{BASE}#pa-a")
        holder = fact.getparent().getparent()
        holder.append(_copy(fact.getparent()))
        holder[-1][0].getparent().replace(holder[-1][0], flipped)

    assert 10 in _rules(_edit(text, cycle))


def test_c11_register_predicates_stay_in_the_register(text):
    assert 11 in _rules(text.replace(vocab.TITLE, "http://purl.org/dc/terms/creator"))
    rule = text.replace(
        "<ruleml:Rel>the debt is late</ruleml:Rel>", f'<ruleml:Rel iri="{vocab.LABEL}"/>'
    )
    assert 11 in _rules(rule)


def test_c12_condition_atoms_have_one_kind(text):
    assert 12 in _rules(
        _edit(text, lambda r: _drop(r, "//lrml:hasParaphrase[lrml:Paraphrase='s1 holds']"))
    )
    assert 12 in _rules(text.replace("<ruleml:Rel>the debt is late</ruleml:Rel>", "<ruleml:Rel/>"))


def test_c13_operations_are_judgements_and_no_naf(text):
    untyped = text.replace(f'<ruleml:Operation type="{vocab.JUDGEMENT}">', "<ruleml:Operation>", 1)
    assert 13 in _rules(untyped)
    naf = text.replace("<ruleml:if>", "<ruleml:if><ruleml:Naf><ruleml:Atom><ruleml:Rel>x"
                       "</ruleml:Rel></ruleml:Atom></ruleml:Naf>", 1)  # fmt: skip
    assert 13 in _rules(naf)


def test_c14_rule_style(text):
    assert _rules(text.replace(f'style="{PF}closed"', 'style="http://example.org/s"')) == {14}


def test_c15_time_items_live_in_the_content(text):
    def misplace(root):
        condition = _one(root, "//ruleml:Rule[@key=':ru-s2']/ruleml:if/ruleml:And")
        deadline = _one(root, "//ruleml:formula[ruleml:Atom/@key=':ti-0-s2']")
        condition.append(_copy(deadline))

    assert 15 in _rules(_edit(text, misplace))

    def action_last(root):
        content = _one(root, "//ruleml:And[@key=':ct-s2']")
        content.append(content[0])

    assert 15 in _rules(_edit(text, action_last))


def test_c16_time_items_have_their_form(text):
    assert 16 in _rules(
        _edit(text, lambda r: _drop(r, "//lrml:hasParaphrase[lrml:Paraphrase='within 1.5 days']"))
    )
    assert 16 in _rules(text.replace(f'iri="{vocab.COMPARATOR}"', f'iri="{vocab.TITLE}"'))
    assert 16 in _rules(text.replace('key=":ti-0-s2"', 'key=":time-s2"'))
    standard = text.replace('xsi:type="xs:string">promptly', 'xsi:type="xs:token">promptly')
    assert 16 in _rules(standard)


def test_c17_durations_and_the_reason_for_none(text):
    assert 17 in _rules(text.replace('xs:decimal">1.5<', 'xs:decimal">0<'))
    assert 17 in _rules(text.replace(f'iri="{vocab.UNITS["day"]}"', 'iri="http://example.org/u"'))
    assert 17 in _rules(
        _edit(text, lambda r: _drop(r, "//lrml:hasComment[lrml:Comment='no number']"))
    )


def test_c18_comparators_and_counting_acts(text):
    assert 18 in _rules(text.replace(">&lt;=<", ">=&lt;<"))
    assert 18 in _rules(text.replace(vocab.CONVENTIONS["eu-1182-71"], "http://example.org/c"))


def test_c19_temporal_characteristics(text):
    assert 19 in _rules(text.replace(vocab.ENDS, f"{vocab.LRML_VOCAB}Suspends"))
    assert 19 in _rules(text.replace('xsi:type="xs:date">2030-12-31', 'xsi:type="xs:string">2030'))


def test_c20_a_stated_relation_quotes_its_words(text):
    inferred = f'under="#st-s3.a" type="{vocab.INFERRED}"'
    assert 20 in _rules(text.replace(inferred, 'under="#st-s3.a"'))


@pytest.fixture(scope="module")
def native() -> str:
    """The document with s2 a remedy a PenaltyStatement can carry whole (PROFILE.md 8.2)."""
    doc = _doc()
    s2 = doc["statements"][1]
    del s2["if"]
    s2["times"] = [t for t in s2["times"] if not t.get("date")]
    s2["relations"] = [{"type": "reparation", "target": "s3", "inferred": True}]
    text = convert(doc, "legalruleml").text
    assert "rn-0.0-s2" in text and check_profile(text) == []
    return text


def test_c21_native_reparations_repeat_the_violations(native, text):
    assert 21 in _rules(
        native.replace('<lrml:Right keyref="#dn-s2"/>', '<lrml:Right keyref="#dn-s2" key="x"/>')
    )
    assert 21 in _rules(
        native.replace(
            'toPrescriptiveStatement keyref="#st-s3.b"', 'toPrescriptiveStatement keyref="#st-s3.a"'
        )
    )
    # Where a PenaltyStatement can carry the remedy whole, the native form is required.
    assert 21 in _rules(
        _edit(native, lambda root: _drop(root, "//lrml:hasStatement[lrml:ReparationStatement]"))
    )


def test_c25_a_violation_is_only_the_breach_of_a_remedy(text):
    violation = '<lrml:Violation key="re-1-s2" keyref="#st-s1"/>'
    assert violation in text
    moved = text.replace(violation, "").replace("<ruleml:then>", f"<ruleml:then>{violation}", 1)
    assert 25 in _rules(moved)


def test_c15_time_items_share_the_occurrence(text):
    assert 15 in _rules(
        text.replace("<ruleml:Var>occurrence</ruleml:Var>", "<ruleml:Var>x</ruleml:Var>", 1)
    )


def test_c8_a_quote_selects_in_its_provision():
    eli = "http://data.europa.eu/eli/reg/2016/679/oj"
    doc = _doc()
    link = {"system_source": eli, "ref_id": "Article 33(1)", "quote": "the words"}
    doc["statements"][0]["source"] = link
    text = convert(doc, "legalruleml").text
    provision = eli.replace("/oj", "/art_33/par_1/oj")
    assert check_profile(text) == [] and f"{provision}#selector(" in text
    assert 8 in _rules(text.replace(f"{provision}#selector(", f"{eli}#selector("))


def test_c2_a_derived_base_is_said_of_a_digest(text):
    doc = _doc()
    del doc["base"]
    derived = convert(doc, "legalruleml").text
    assert check_profile(derived) == []
    fact = f'<ruleml:Rel iri="{vocab.DERIVED_BASE}"/>'
    assert fact in derived
    assert 2 in _rules(derived.replace("ni:///sha-256;", "https://example.org/x/"))


def test_c22_relations_name_rules_and_split_by_member(text):
    assert 22 in _rules(text.replace('under="#st-s3.a"', 'under="#pa-a"'))
    assert 22 in _rules(text.replace('key="re-0.1-s2"', 'key="re-0.2-s2"'))
    assert 22 in _rules(text.replace('key="re-1-s2"', 'key="relation-s2"'))


def test_c23_alternatives(text):
    assert 23 in _rules(text.replace(f' type="{vocab.PRIMARY_READING}"', ""))
    assert 23 in _rules(text.replace("<lrml:Comment>Which act?</lrml:Comment>", ""))
    assert 23 in _rules(text.replace('<lrml:hasAlternative keyref="#st-s3.b"/>', ""))


def test_c24_jurisdictions_apply_to_statements(text):
    assert 24 in _rules(_edit(text, _jurisdiction_to_role))


def _jurisdiction_to_role(root) -> None:
    association = _one(root, "//lrml:Association[lrml:appliesJurisdiction]")
    _one(association, "lrml:toTarget").set("keyref", "#pa-a")


def test_every_rule_has_a_test():
    tested = {
        int(m)
        for m in re.findall(
            r"def test_c(\d+)_",
            (ROOT / "tests" / __name__.split(".")[-1]).with_suffix(".py").read_text(),
        )
    }
    assert tested == set(range(1, 26))


def test_cli_check_exits_0_when_conformant_and_1_when_not(tmp_path, text, capsys):
    good, bad = tmp_path / "good.lrml", tmp_path / "bad.lrml"
    good.write_text(text, "utf-8")
    bad.write_text(text.replace(f' type="{vocab.PRIMARY_SOURCE}"', ""), "utf-8")
    assert main(["check", str(good)]) == 0
    assert main(["check", str(bad)]) == 1
    assert "C4:" in capsys.readouterr().err
