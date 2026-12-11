"""The LegalRuleML reader on LegalRuleML that panformal did not write (DECISIONS D7, D19).

The OASIS examples are tested in test_legalruleml.py. This file covers the constructs
D19 decided, on small documents: documents with no source, rule strengths, keyref
mergers, Reparations over several statements, LegalReferences and statement references.
It also pins OASIS example 12 (17 U.S.C. 504), the one example that encodes a statute,
and checks that every import entry's model place is a place in the model (D22). No
LegalRuleML from other tools is vendored (D20).
"""

from pathlib import Path

import pytest
from conftest import ROOT
from helpers import check_expected

from panformal import read, read_with_imports
from panformal.constructs import occurrences

EXAMPLES = ROOT / "tests" / "schemas" / "legalruleml" / "examples"

LRML = "http://docs.oasis-open.org/legalruleml/ns/v1.0/"
RULEML = "http://ruleml.org/spec"


def _doc(statements: str, head: str = "", base: bool = True) -> str:
    """A compact LegalRuleML document around the given statements."""
    where = ' xml:base="http://example.org/act"' if base else ""
    return (
        f'<lrml:LegalRuleML xmlns:lrml="{LRML}" xmlns:ruleml="{RULEML}"{where}>{head}'
        f'<lrml:Statements key="ss">{statements}</lrml:Statements></lrml:LegalRuleML>'
    )


def _atom(rel: str, *args: str, key: str = "") -> str:
    keyed = f' key="{key}"' if key else ""
    inds = "".join(f"<ruleml:Ind>{a}</ruleml:Ind>" for a in args)
    return f"<ruleml:Atom{keyed}><ruleml:Rel>{rel}</ruleml:Rel>{inds}</ruleml:Atom>"


def _rule(key: str, then: str, condition: str = "", extra: str = "", rule_key: str = "") -> str:
    tag = "PrescriptiveStatement" if "lrml:Obligation" in then else "ConstitutiveStatement"
    keyed = f' key="{rule_key}"' if rule_key else ""
    body = f"<ruleml:if>{condition}</ruleml:if>" if condition else ""
    return (
        f'<lrml:{tag} key="{key}"><ruleml:Rule{keyed}>{extra}{body}'
        f"<ruleml:then>{then}</ruleml:then></ruleml:Rule></lrml:{tag}>"
    )


def _obligation(rel: str) -> str:
    return f"<lrml:Obligation>{_atom(rel)}</lrml:Obligation>"


def test_a_document_with_no_source_is_named_by_its_digest():
    text = _doc(_rule("ps1", _obligation("pay")), base=False)
    doc = read(text, "legalruleml")
    assert doc["primary_source"]["same_as"].startswith("ni:///sha-256;")
    assert read(text, "legalruleml") == doc
    assert (
        read(text.replace("pay", "paid"), "legalruleml")["primary_source"] != doc["primary_source"]
    )


@pytest.mark.parametrize(
    ("strength", "level"),
    [
        ("<lrml:hasStrength><lrml:DefeasibleStrength/></lrml:hasStrength>", "approximated"),
        ("<lrml:hasStrength><lrml:StrictStrength/></lrml:hasStrength>", "lost"),
    ],
)
def test_strength_reads_as_an_ordinary_statement_and_is_reported(strength, level):
    """The model has no strength (D19): strictness is lost, defeasibility approximated."""
    plain = read(_doc(_rule("ps1", _obligation("pay"))), "legalruleml")
    strong = read_with_imports(
        _doc(_rule("ps1", _obligation("pay"), extra=strength)), "legalruleml"
    )
    assert strong.doc == plain
    assert len(getattr(strong.imports, level)) == 1


def test_a_fact_is_reported_lost():
    fact = '<lrml:FactualStatement key="f1"><lrml:hasTemplate>' + _atom("rich", "x")
    text = _doc(
        _rule("ps1", _obligation("pay")) + fact + "</lrml:hasTemplate></lrml:FactualStatement>"
    )
    log = read_with_imports(text, "legalruleml").imports
    assert [e.construct for e in log.lost] == ["lrml:FactualStatement"]
    assert "lrml:FactualStatement[1]" in log.lost[0].where


def test_a_violation_in_the_antecedent_is_a_reparation():
    """OASIS example 3 states a remedy so: lrml:Violation as a conjunct of the if."""
    statements = _rule("ps0", _obligation("deliver")) + _rule(
        "ps1", _obligation("refund"), '<lrml:Violation keyref="#ps0"/>'
    )
    remedy = read(_doc(statements), "legalruleml")["statements"][1]
    assert "if" not in remedy
    assert remedy["relations"] == [{"type": "reparation", "target": "ps0", "inferred": True}]


def _suborder(*deontics: str) -> str:
    inner = "".join(deontics)
    then = f"<lrml:SuborderList>{inner}</lrml:SuborderList>"
    return (
        f'<lrml:PrescriptiveStatement key="ps1"><ruleml:Rule><ruleml:then>{then}'
        "</ruleml:then></ruleml:Rule></lrml:PrescriptiveStatement>"
    )


def test_a_suborder_list_chains_each_element_to_the_one_before():
    """4.2.3.2: an element holds when all before it are violated. Each repairs the one
    before; a breach presupposes that the breached element applies, so the chain
    reaches back to the first."""
    doc = read(_doc(_suborder(_obligation("a"), _obligation("b"), _obligation("c"))), "legalruleml")
    relations = {s["key"]: s.get("relations") for s in doc["statements"]}
    assert relations == {
        "ps1": None,
        "ps1.2": [{"type": "reparation", "target": "ps1", "inferred": True}],
        "ps1.3": [{"type": "reparation", "target": "ps1.2", "inferred": True}],
    }


def test_an_element_after_a_permission_is_refused():
    permission = f"<lrml:Permission>{_atom('b')}</lrml:Permission>"
    with pytest.raises(ValueError, match="never holds"):
        read_with_imports(_doc(_suborder(permission, _obligation("c"))), "legalruleml")


@pytest.mark.parametrize(
    "rule",
    [
        _rule("cs1", _atom("q"), extra="<lrml:hasStrength><lrml:Defeater/></lrml:hasStrength>"),
        _rule("cs1", _atom("q")).replace("<ruleml:Rule>", '<ruleml:Rule strength="defeater">'),
    ],
)
def test_a_defeater_is_refused(rule):
    with pytest.raises(ValueError, match="defeater"):
        read(_doc(rule), "legalruleml")


def test_a_rule_merger_keeps_the_edges_it_does_not_state():
    """OASIS example 3: "Constitutive Statement 2. with referenced body"."""
    template = _rule("cs1", _atom("r3", "X"), _atom("r1", "X"), rule_key=":t1")
    merger = (
        '<lrml:ConstitutiveStatement key="cs2"><ruleml:Rule key=":t2" keyref=":t1">'
        f"<ruleml:then>{_atom('r103', 'X')}</ruleml:then></ruleml:Rule>"
        "</lrml:ConstitutiveStatement>"
    )
    second = read(_doc(template + merger), "legalruleml")["statements"][1]
    assert second["if"] == {"op": "atom", "kind": "fact", "rel": "r1(X)"}
    assert (second["action"], second["object"]) == ({"text": "r103"}, {"text": "X"})


def test_an_atom_merger_that_states_its_rel_keeps_the_arguments():
    first = _rule("cs1", _atom("r3", "X", key=":a3"))
    merged = '<ruleml:Atom keyref=":a3"><ruleml:Rel>r103</ruleml:Rel></ruleml:Atom>'
    second = read(_doc(first + _rule("cs2", merged)), "legalruleml")["statements"][1]
    assert (second["action"], second["object"]) == ({"text": "r103"}, {"text": "X"})


def test_any_other_merger_is_refused():
    first = _rule("cs1", _atom("r3", "X", key=":a3"))
    merged = '<ruleml:Atom keyref=":a3"><ruleml:Ind>Y</ruleml:Ind></ruleml:Atom>'
    with pytest.raises(ValueError, match="merger"):
        read(_doc(first + _rule("cs2", merged)), "legalruleml")


def test_a_merger_naming_no_key_is_refused():
    merged = '<ruleml:Atom keyref=":nowhere"><ruleml:Rel>r</ruleml:Rel></ruleml:Atom>'
    with pytest.raises(ValueError, match="cannot resolve keyref"):
        read(_doc(_rule("cs1", merged)), "legalruleml")


def test_a_reparation_repairs_each_statement_it_names():
    statements = (
        _rule("ps1", _obligation("deliver"))
        + _rule("ps2", _obligation("deliver on time"))
        + f'<lrml:PenaltyStatement key="pen">{_obligation("pay damages")}</lrml:PenaltyStatement>'
        + "<lrml:ReparationStatement><lrml:Reparation>"
        + '<lrml:appliesPenalty keyref="#pen"/>'
        + '<lrml:toPrescriptiveStatement keyref="#ps1"/>'
        + '<lrml:toPrescriptiveStatement keyref="#ps2"/>'
        + "</lrml:Reparation></lrml:ReparationStatement>"
    )
    penalty = read(_doc(statements), "legalruleml")["statements"][2]
    assert [r["target"] for r in penalty["relations"]] == ["ps1", "ps2"]


def test_a_legal_reference_gives_the_provision():
    head = (
        '<lrml:LegalReferences><lrml:LegalReference refersTo="ref1" refID="art_1"/>'
        "</lrml:LegalReferences><lrml:Associations><lrml:Association>"
        '<lrml:appliesSource keyref="#ref1"/><lrml:toTarget keyref="#ps1"/>'
        "</lrml:Association></lrml:Associations>"
    )
    statement = read(_doc(_rule("ps1", _obligation("pay")), head), "legalruleml")["statements"][0]
    assert statement["source"] == {"system_source": "http://example.org/act", "ref_id": "art_1"}


def test_a_bare_statement_reference_defines_no_statement():
    """OASIS example 9 lists statements defined elsewhere in a second collection."""
    text = _doc(_rule("cs1", _atom("q"))).replace(
        "</lrml:Statements>",
        '</lrml:Statements><lrml:Statements key="again">'
        '<lrml:ConstitutiveStatement keyref="#cs1"/></lrml:Statements>',
    )
    assert [s["key"] for s in read(text, "legalruleml")["statements"]] == ["cs1"]


def test_a_statement_in_two_alternatives_is_refused():
    def alternatives(key: str) -> str:
        return (
            f'<lrml:Alternatives key="{key}"><lrml:hasAlternative keyref="#cs1"/>'
            '<lrml:hasAlternative keyref="#cs2"/></lrml:Alternatives>'
        )

    text = _doc(_rule("cs1", _atom("q")) + _rule("cs2", _atom("r")), alternatives("a1"))
    assert read_with_imports(text, "legalruleml").doc["statements"][0]["key"] == "a1"
    with pytest.raises(ValueError, match="two lrml:Alternatives"):
        read_with_imports(
            text.replace("<lrml:Statements", alternatives("a2") + "<lrml:Statements", 1),
            "legalruleml",
        )


# --- OASIS example 12, and model places --------------------------------------------


@pytest.mark.parametrize("form", ["normal", "compact"])
def test_oasis_example_12_is_refused_for_its_applied_defeater(form, update):
    """Its Contexts apply the strength lrmlv:Defeater, which has no model form (D19).
    Its Override also names `#rule2-tblock3`, a Rule keyed `:rule2-tblock23`."""
    text = (EXAMPLES / f"ex12-USC_17_504_context-{form}.lrml").read_text("utf-8")
    with pytest.raises(ValueError) as refused:
        read_with_imports(text, "legalruleml")
    check_expected(EXAMPLES / "ex12-USC_17_504_context.refused.txt", f"{refused.value}\n", update)


@pytest.mark.parametrize(
    "example",
    ["ex3-deontic", "ex5-section29new", "ex9b-alternatives", "ex11-maternity_alternatives"],
)
def test_every_model_place_an_import_entry_names_is_in_the_model(example):
    result = read_with_imports(
        (EXAMPLES / f"{example}-normal.lrml").read_text("utf-8"), "legalruleml"
    )
    places = set(occurrences(result.doc))
    named = [e.model for e in (*result.imports.lost, *result.imports.approximated) if e.model]
    assert named, "the reader names a model place where it knows one"
    assert [m for m in named if m not in places] == []


def test_a_naf_condition_names_its_place_in_the_model():
    naf = f"<ruleml:Naf>{_atom('q')}</ruleml:Naf>"
    condition = f"<ruleml:And>{_atom('p')}{naf}</ruleml:And>"
    log = read_with_imports(
        _doc(_rule("ps1", _obligation("pay"), condition)), "legalruleml"
    ).imports
    assert [e.model for e in log.approximated] == [("fact", "statements[0].if.formulas[1]")]


# --- Contexts, Associations and what they apply --------------------------------------

_TIMES = (
    '<lrml:Times><ruleml:Time key=":t1"><ruleml:Data>2020-01-01</ruleml:Data></ruleml:Time>'
    "</lrml:Times>"
)
_LRMLV = "http://docs.oasis-open.org/legalruleml/ns/v1.0/vocab#"
_STARTS = (
    '<lrml:TemporalCharacteristics key="tb"><lrml:TemporalCharacteristic key="tc1">'
    f'<lrml:forStatus iri="{_LRMLV}Applicable"/><lrml:hasStatusDevelopment iri="{_LRMLV}Starts"/>'
    '<lrml:atTime keyref="#t1"/></lrml:TemporalCharacteristic></lrml:TemporalCharacteristics>'
)
_SOURCES = (
    '<lrml:LegalSources><lrml:LegalSource key="ls1" sameAs="http://example.org/a"/>'
    '<lrml:LegalSource key="ls2" sameAs="http://example.org/b"/></lrml:LegalSources>'
)


def test_a_context_applies_its_source_and_times_to_its_scope():
    """A Context's own appliesSource and appliesTemporalCharacteristics (a group) reach
    each statement in its scope: here a Statements collection and a Rule's key."""
    context = (
        '<lrml:Context key="c1"><lrml:appliesSource keyref="#ls2"/>'
        '<lrml:appliesTemporalCharacteristics keyref="#tb"/>'
        '<lrml:inScope keyref="#ss"/></lrml:Context>'
    )
    text = _doc(
        _rule("ps1", _obligation("pay"), rule_key=":r1"), _SOURCES + _TIMES + _STARTS + context
    )
    result = read_with_imports(text, "legalruleml")
    statement = result.doc["statements"][0]
    assert statement["source"]["system_source"] == "http://example.org/b"
    assert [t["date"] for t in statement["times"]] == ["2020-01-01"]
    assert result.imports.empty


def test_an_association_with_no_target_takes_the_scope_of_its_context():
    head = (
        _SOURCES
        + '<lrml:Associations><lrml:Association key="a1"><lrml:appliesSource keyref="#ls2"/>'
        + "</lrml:Association></lrml:Associations>"
        + '<lrml:Context key="c1"><lrml:appliesAssociation keyref="#a1"/>'
        + '<lrml:inScope keyref="#r1"/></lrml:Context>'
    )
    text = _doc(_rule("ps1", _obligation("pay"), rule_key=":r1"), head)
    result = read_with_imports(text, "legalruleml")
    assert result.doc["statements"][0]["source"]["system_source"] == "http://example.org/b"
    assert result.imports.empty


def test_a_source_applied_to_an_atom_is_the_atoms_source():
    head = (
        _SOURCES
        + '<lrml:Associations><lrml:Association><lrml:appliesSource keyref="#ls2"/>'
        + '<lrml:toTarget keyref="#a1"/><lrml:toTarget keyref="#a2"/>'
        + "</lrml:Association></lrml:Associations>"
    )
    rule = _rule("ps1", f"<lrml:Obligation>{_atom('pay', key=':a2')}</lrml:Obligation>")
    rule = rule.replace(
        "<ruleml:then>", f"<ruleml:if>{_atom('p', key=':a1')}</ruleml:if><ruleml:then>"
    )
    statement = read(_doc(rule, head), "legalruleml")["statements"][0]
    assert statement["if"]["source"] == {"system_source": "http://example.org/b"}
    assert statement["action"]["source"] == {"system_source": "http://example.org/b"}


@pytest.mark.parametrize(
    ("edge", "construct"),
    [
        ('<lrml:appliesSource keyref="#nowhere"/><lrml:toTarget keyref="#ps1"/>', "appliesSource"),
        ('<lrml:appliesSource keyref="#ls2"/><lrml:toTarget keyref="#nowhere"/>', "toTarget"),
        ('<lrml:appliesSource keyref="#ls2"/>', "Association"),
        (
            '<lrml:appliesTemporalCharacteristic keyref="#nowhere"/><lrml:toTarget keyref="#ps1"/>',
            "appliesTemporalCharacteristic",
        ),
    ],
)
def test_what_an_association_cannot_apply_is_reported(edge, construct):
    """A keyref that names nothing, or an Association with no target, used to vanish."""
    head = (
        _SOURCES
        + f"<lrml:Associations><lrml:Association>{edge}</lrml:Association></lrml:Associations>"
    )
    log = read_with_imports(_doc(_rule("ps1", _obligation("pay")), head), "legalruleml").imports
    assert f"lrml:{construct}" in [e.construct for e in log.lost]


def test_a_source_nothing_applies_is_reported():
    """The first LegalSource is the primary source; ls2 is applied to nothing."""
    log = read_with_imports(_doc(_rule("ps1", _obligation("pay")), _SOURCES), "legalruleml").imports
    assert [(e.construct, e.where.rsplit("/", 1)[-1]) for e in log.lost] == [
        ("lrml:LegalSource", "lrml:LegalSource[2]")
    ]


def test_a_penalty_reports_the_slots_and_variables_of_its_atom():
    """OASIS example 12 gives a penalty's amounts as atom slots: no model field holds them."""
    atom = (
        "<ruleml:Atom><ruleml:Rel>pay</ruleml:Rel><ruleml:slot><ruleml:Ind>min</ruleml:Ind>"
        "<ruleml:Ind>$250</ruleml:Ind></ruleml:slot><ruleml:Var>X</ruleml:Var></ruleml:Atom>"
    )
    penalty = (
        f'<lrml:PenaltyStatement key="pen1"><lrml:Obligation>{atom}</lrml:Obligation>'
        "</lrml:PenaltyStatement>"
    )
    log = read_with_imports(_doc(penalty), "legalruleml").imports
    assert [e.construct for e in log.lost] == ["ruleml:slot"]
    assert log.lost[0].model == ("obligation", "statements[0].modality")
    assert "ruleml:Var" in [e.construct for e in log.approximated]


def test_a_defeater_applied_by_a_context_is_refused():
    context = (
        f'<lrml:Context key="c1"><lrml:appliesStrength iri="{_LRMLV}Defeater"/>'
        '<lrml:inScope keyref="#ps1"/></lrml:Context>'
    )
    with pytest.raises(ValueError, match="defeater"):
        read_with_imports(_doc(_rule("ps1", _obligation("pay")), context), "legalruleml")


def test_oasis_example_12_compacts_to_its_compact_twin():
    from lxml import etree

    from panformal.formats.legalruleml._xml import compactify, parse

    def outline(text: str, compact: bool) -> bytes:
        tree = parse(text)
        tree = tree if compact else compactify(tree)
        for node in list(tree.iter()):
            if isinstance(node.tag, str):
                node.attrib.pop("index", None)
                node.attrib.pop("{http://www.w3.org/2001/XMLSchema-instance}schemaLocation", None)
                node.text = " ".join((node.text or "").split()) or None
                node.tail = None
            else:
                node.getparent().remove(node)
        return etree.tostring(tree)

    stem = EXAMPLES / "ex12-USC_17_504_context"
    normal = outline(Path(f"{stem}-normal.lrml").read_text("utf-8"), False)
    assert normal == outline(Path(f"{stem}-compact.lrml").read_text("utf-8"), True)
