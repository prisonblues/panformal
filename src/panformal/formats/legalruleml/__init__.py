"""LegalRuleML Core 1.0 (OASIS Standard, 30 August 2021): reader and writers.

Two format names share one reader and one coverage table: `legalruleml` writes the
normalized serialization (the default, DECISIONS D3) and `legalruleml-compact` the
compact one. Both write a panformal profile document (docs/PROFILE.md, DECISIONS
D14), the canonical form of a reading. The reader reads a profile document exactly,
and reads other LegalRuleML as DECISIONS D7 describes.
"""

from .. import Format, Support
from ._read import read
from ._write import write_compact, write_normalized

NAMESPACE = "http://docs.oasis-open.org/legalruleml/ns/v1.0/"
OUTPUT_VERSION = "7"

COVERAGE: dict[str, Support] = {
    "base": Support(
        "full", "the document's xml:base; a derived one is marked pf:derivedBase in the register"
    ),
    "legal_source": Support(
        "full", "lrml:LegalSource typed pf:PrimarySource; title, version date and language "
        "are dcterms and ELI facts in the register"
    ),
    "role": Support("full", "lrml:Role; its label is an rdfs:label fact in the register"),
    "role.sub_class_of": Support("full", "an rdfs:subClassOf fact in the register"),
    "role.source": Support("full", "an lrml:Association to the Role"),
    "term": Support(
        "full", "LegalRuleML has no defined-term element: an rdfs:label fact in the register"
    ),
    "term.defined_by": Support("full", "an rdfs:isDefinedBy fact and its Association"),
    "obligation": Support("full"),
    "prohibition": Support("full"),
    "permission": Support("full"),
    "right": Support("full"),
    "constitutive_statement": Support("full"),
    "description": Support("full", "the lrml:Comment on the statement's ruleml:Rule"),
    "paraphrase": Support("full", "lrml:Paraphrase on the deontic or the constitutive head"),
    "bearer": Support("full"),
    "presumption": Support("full", "a pf:presumption slot on the head atom"),
    "presumption.burden": Support("full", "a pf:burden slot beside it"),
    "no_bearer": Support("full"),
    "action": Support("full"),
    "object": Support("full"),
    "auxiliary_party": Support("full"),
    "rule.scope": Support(
        "full", "the first formula of an And keyed cn-a-<s> that is the rule's antecedent"
    ),
    "rule.if": Support("full"),
    "neg": Support("full", "ruleml:Neg, strong negation"),
    "fact": Support("full"),
    "judgement": Support("full", "a ruleml:Operation typed pf:Judgement around the atom"),
    "holds": Support("full", "a pf:holds atom over the IRI of the deciding statement"),
    "outcome": Support(
        "full", "a pf:performed, pf:expired or pf:breached atom in place of the pf:holds one"
    ),
    "rule.closed": Support(
        "full", "ruleml:Rule with @style pf:closed, or pf:closedInScope for a rule with a scope"
    ),
    "requirements": Support("full"),
    "time.deadline": Support("full", "a pf:deadline atom in the deontic content"),
    "time.standard": Support("full", "a pf:Judgement over a pf:standard atom"),
    "time.period": Support("full", "a pf:period atom in the deontic content"),
    "time.recurring": Support("full", "a pf:recurring atom in the deontic content"),
    "time.from_date": Support(
        "full", "a dated one is an lrml:TemporalCharacteristic (Applicable, Starts); "
        "otherwise a pf:fromDate atom"
    ),
    "time.until": Support(
        "full", "a dated one is an lrml:TemporalCharacteristic (Applicable, Ends); "
        "otherwise a pf:until atom"
    ),
    "time.duration": Support("full", "an OWL-Time Duration"),
    "time.has_beginning": Support("full", "an OWL-Time hasBeginning slot"),
    "time.beginnings": Support("full", "a pf:latest or pf:earliest term over the events"),
    "time.conforms_to": Support("full", "a dcterms:conformsTo slot naming the counting act"),
    "time.qualifier": Support("full", "a pf:qualifier slot"),
    "time.date": Support("full", "an xs:date"),
    "override": Support("full", "lrml:Override, one per reading of an ambiguous target"),
    "reparation": Support(
        "full", "an lrml:Violation of the repaired statement in the remedy's antecedent; a "
        "native Reparation and PenaltyStatement too where the penalty is the whole remedy"
    ),
    "inferred": Support("full", "@type pf:Inferred on the Override or Violation"),
    "external_rule": Support("full", "an lrml:Source aliasing the other document's rule"),
    "alternatives": Support(
        "full", "lrml:Alternatives, the primary member typed pf:PrimaryReading"
    ),
    "association": Support(
        "full", "an lrml:Association applying the provision's LegalReference and a "
        "LegalSource whose IRI is a W3C TextQuoteSelector (exact, prefix)"
    ),
    "jurisdiction": Support("full", "an lrml:Jurisdiction applied by an Association"),
}  # fmt: skip

FORMAT = Format(
    name="legalruleml",
    description="LegalRuleML Core 1.0, normalized serialization (XML)",
    extensions=(".lrml", ".lrml.xml"),
    reader=read,
    writer=write_normalized,
    structural=True,
    output_version=OUTPUT_VERSION,
    coverage=COVERAGE,
)

COMPACT_FORMAT = Format(
    name="legalruleml-compact",
    description="LegalRuleML Core 1.0, compact serialization (XML)",
    extensions=(".compact.lrml",),
    reader=read,
    writer=write_compact,
    structural=True,
    output_version=OUTPUT_VERSION,
    coverage=COVERAGE,
)
