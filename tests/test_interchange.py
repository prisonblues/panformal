"""Foreign constraints survive interchange. They are never interpreted as new rules."""

import json
import re
from pathlib import Path

import pytest
from conftest import ROOT
from lxml import etree

import panformal as pf
from panformal.formats.legalruleml._check import schema
from panformal.formats.legalruleml._xml import ruleml
from panformal.verify import differences

TERM = Path(__file__).with_name("interchange").joinpath("term.lrml").read_text()
OASIS = ROOT / "tests/schemas/legalruleml/examples"


def walk(tree):
    yield tree
    for child in tree.get("children", []):
        yield from walk(child)


def roundtrip(doc, automatic=True):
    raw = pf.convert(doc, "json")
    assert raw.report.lossless
    model = pf.read(raw.text, "json")
    assert doc == model
    for target, form in [("legalruleml", "normal"), ("legalruleml-compact", "compact")]:
        result = pf.convert(model, target)
        schema(form).assertValid(etree.fromstring(result.text.encode()))
        assert result.report.ledger["ruleml"]["execution"] == "unsupported"
        assert result.report.stages["write"]["profile"] == "foreign"
        assert result.report.lossless
        back = pf.read_structure(result.text)
        assert back == doc
        if automatic:
            assert pf.read(result.text, target) == doc


def test_two_terms_are_distinct_and_not_new_duties():
    x, y = (pf.read(TERM.replace("PT6H", value), "legalruleml") for value in ["PT6H", "PT60H"])
    [where] = differences(x, y)
    assert where.startswith("ruleml.root.") and where.endswith(".text")
    for d, limit in [(x, "PT6H"), (y, "PT60H")]:
        [s] = d["statements"]
        assert s["modality"] == "obligation" and "times" not in s
        assert s["if"]["rel"] == "onLoan"
        [slot] = [n for n in walk(d["ruleml"]["root"]) if n["name"] == ruleml("slot")]
        name, expr = slot["children"]
        assert name["attributes"]["iri"] == "urn:example:inspection"
        assert [n["text"] for n in expr["children"][1:]] == ["curator", "arrival", limit]
        assert pf.check_profile(pf.convert(d, "legalruleml").text)
        roundtrip(d)


@pytest.mark.parametrize("vocab", ["urn:unseen:abc:", "https://astronomy.example/stars/"])
@pytest.mark.parametrize("depth", [0, 1, 3])
def test_generated_terms(vocab, depth):
    data = '<r:Data xsi:type="xs:string">PT6H</r:Data>'
    for i in range(depth):
        data = f'<r:Expr><r:Fun iri="{vocab}fn{i}"/>{data}</r:Expr>'
    xml = (
        TERM.replace("urn:example:", vocab)
        .replace("<r:Data>PT6H</r:Data>", data)
        .replace("<r:Ind>curator</r:Ind>", "<r:Ind>curator</r:Ind><r:Ind>curator</r:Ind>")
        .replace("<r:if>", "<r:if><r:Neg>")
        .replace("</r:if>", "</r:Neg></r:if>")
        .replace(
            "<lrml:LegalRuleML",
            '<lrml:LegalRuleML xmlns:xs="http://www.w3.org/2001/XMLSchema" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"',
        )
    )
    xml = re.sub(r">\s+<", "><", xml)
    doc = pf.read(xml, "legalruleml")
    renamed = (
        xml.replace("xmlns:r=", "xmlns:abc=").replace("<r:", "<abc:").replace("</r:", "</abc:")
    )
    assert pf.read(renamed, "legalruleml") == doc
    for before, after in [
        ("inspection", "otherSlot"),
        ("sampleAfter", "different"),
        (":a1", ":another"),
        ("arrival", "eclipse"),
        ("xs:string", "xs:token"),
        (
            "<r:Ind>curator</r:Ind><r:Ind>arrival</r:Ind>",
            "<r:Ind>arrival</r:Ind><r:Ind>curator</r:Ind>",
        ),
    ]:
        assert pf.read(xml.replace(before, after), "legalruleml") != doc
    roundtrip(doc)


def test_sibling_edit_and_missing_owner():
    doc = pf.read(TERM, "legalruleml")
    doc["statements"][0]["action"]["text"] = "attach"
    doc["statements"][0]["object"]["text"] = "appendix"
    roundtrip(doc)
    doc["statements"].clear()
    with pytest.raises(pf.InvalidDocument, match="dangling RuleML binding"):
        pf.convert(doc, "json")


def test_reference_keeps_its_identity():
    xml = TERM.replace("<r:Ind>curator", '<r:Ind key=":who">curator').replace(
        "<r:Ind>arrival</r:Ind>", '<r:Ind keyref=":who"/>'
    )
    xml = re.sub(r">\s+<", "><", xml)
    doc = pf.read(xml, "legalruleml")
    roundtrip(doc)
    for n in walk(doc["ruleml"]["root"]):
        if n.get("attributes", {}).get("key") == ":who":
            n["attributes"]["key"] = ":gone"
    with pytest.raises(pf.InvalidDocument, match="dangling RuleML references"):
        pf.convert(doc, "legalruleml")


@pytest.mark.parametrize("target", ["lean", "l4", "catala", "scasp"])
def test_refuse_unsafe_execution(target):
    doc = pf.read(TERM, "legalruleml")
    with pytest.raises(pf.ImportRefused) as exc:
        pf.convert(doc, target, verify=False)
    assert "ruleml.root.children[" in exc.value.issues[0]
    assert "omitting a constraint" in exc.value.issues[0]
    with pytest.raises(pf.ImportRefused, match="omitting a constraint"):
        pf.FORMATS[target].writer(doc)
    batch = pf.convert_many([doc], [target], workers=1, strict=True)
    assert batch.errors == 1


@pytest.mark.parametrize("path", sorted(OASIS.glob("*.lrml")), ids=lambda p: p.name)
def test_oasis_structural_interchange(path):
    doc = pf.read_structure(path.read_text())
    roundtrip(doc, automatic=False)
    if path.name.startswith("ex12"):
        assert not doc["statements"]
        assert "defeater" in doc["ruleml"]["unprojected"]


def test_alternatives_keep_constraints_with_their_owners():
    statement = re.search(
        r"<lrml:PrescriptiveStatement.*</lrml:PrescriptiveStatement>", TERM, re.S
    )[0]
    other = statement.replace("s1", "s2").replace(":a1", ":a2").replace("PT6H", "PT60H")
    xml = TERM.replace(statement, statement + other).replace(
        "<lrml:Statements>",
        '<lrml:Alternatives key="choice"><lrml:hasAlternative keyref="#s1"/>'
        '<lrml:hasAlternative keyref="#s2"/></lrml:Alternatives><lrml:Statements>',
    )
    doc = pf.read(xml, "legalruleml")
    [question] = doc["statements"]
    assert [a["statement"]["key"] for a in question["alternatives"]] == ["s1", "s2"]
    swapped = xml.replace("PT6H", "TEMP").replace("PT60H", "PT6H").replace("TEMP", "PT60H")
    assert pf.read(swapped, "legalruleml") != doc
    question["alternatives"][1]["statement"]["action"]["text"] = "attach"
    roundtrip(doc)


def test_unrelated_vocabulary_and_scoped_negation():
    xml = TERM
    for old, new in [
        ("urn:example:", "https://observatory.example/"),
        ("sampleAfter", "classify"),
        ("inspection", "filter"),
        ("curator", "star"),
        ("arrival", "eclipse"),
        ("PT6H", "infrared"),
        ("onLoan", "visible"),
        ("archive", "record"),
        ("logbook", "spectrum"),
    ]:
        xml = xml.replace(old, new)
    positive = pf.read(xml, "legalruleml")
    negative = pf.read(
        xml.replace("<r:if>", "<r:if><r:Neg>").replace("</r:if>", "</r:Neg></r:if>"), "legalruleml"
    )
    assert positive["ruleml"] != negative["ruleml"]
    assert (
        pf.convert(positive, "json").text
        == pf.convert(json.loads(json.dumps(positive, sort_keys=True)), "json").text
    )
    roundtrip(negative)
