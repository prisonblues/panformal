# The panformal profile of LegalRuleML

Version 0.1, the first public version. The canonical form of a panformal reading.
(Three unpublished drafts preceded it; DECISIONS D14, D21, D22 and D28 record how it
got here.)

A reading of the law is stored and exchanged as a **profile document**: an ordinary
LegalRuleML Core 1.0 file (OASIS Standard, 30 August 2021) that follows the extra rules
on this page. Every reading in `fixtures/` is a profile document,
`fixtures/<name>/reading.lrml`. The same content is also published as JSON, for
programs, in the way pandoc publishes its document tree (section 16).

Section numbers such as "5.13" refer to the LegalRuleML Core 1.0 specification. The
vocabulary is in [profile/profile.ttl](profile/profile.ttl). Every IRI panformal mints
is defined in `src/panformal/vocab.py`.

Contents:

1. What a profile document is
2. Identity
3. Layout and keys
4. Provenance
5. The register
6. Conditions
7. Deontic content and time
8. Relations
9. Alternative readings
10. Jurisdictions
11. The comment rule
12. Vocabulary
13. Conformance
14. Reading a profile document without knowing the profile
15. Where LegalRuleML is silent, and what the profile decides
16. The JSON form
17. Foreign structure in JSON

## 1. What a profile document is

A profile document is valid against the OASIS XSD schemas, `lrml-normal.xsd` for the
normalized serialization and `lrml-compact.xsd` for the compact one. The profile adds
no XML elements and no attributes. It uses only the `lrml:` and `ruleml:` namespaces,
plus `xml:base` and `xsi:type`.

panformal writes both serializations. `legalruleml` is the normalized form, the one
stored in `fixtures/`. `legalruleml-compact` is the same document with the tags of
skippable edges deleted (3.8, 5.7.2). The reader accepts either.

Every fact a reader depends on lives in one of five places, each one a mechanism the
specification provides:

1. **Native elements**, used for what LegalRuleML defines them for: prescriptive and
   constitutive statements, deontic operators, Bearer and AuxiliaryParty slots,
   Alternatives, Override, Violation, Reparation and PenaltyStatement, LegalSources and
   LegalReferences joined to rule parts by Associations, TemporalCharacteristics and
   Jurisdictions.
2. **`@type`** on LegalRuleML elements, which 5.13 provides "to refine the semantics of
   LegalRuleML elements by reference to external resources".
3. **The generic nodes** of 5.6: `ruleml:Operation` typed `pf:Judgement` for an
   open-textured condition, and `ruleml:Rule/@style` set to `pf:closed` for conditions
   that are necessary as well as sufficient (`pf:closedInScope` when that holds only
   within the statement's scope).
4. **RuleML atoms and slots whose predicate, slot key or function is an IRI**, mostly
   from existing vocabularies: RDFS, Dublin Core terms, ELI and OWL-Time, and one
   RuleML variable, bound by `ruleml:Exists`, for an occurrence of an action.
5. **W3C Selectors and States IRIs** in `LegalSource/@sameAs`, which identify the quoted
   words of a provision, on the provision's own IRI where the profile derives one.

`pf:` stands for `https://w3id.org/panformal/ns/profile#` throughout.

## 2. Identity

The root element is `lrml:LegalRuleML` with `@type="pf:Document"` and an **absolute
`xml:base`**. The base is required. It has no fragment.

Every keyed part of the document has an IRI: the base, `#`, and the key. 5.12 says a
key is "concatenated with the base IRI" without saying whether a `#` goes in between.
The profile says it does, which matches the `#key` form of `@keyref`. So in a document
whose base is `https://w3id.org/panformal/readings/gdpr-art33-1/`, the role keyed
`pa-controller` is `https://w3id.org/panformal/readings/gdpr-art33-1/#pa-controller`.

These IRIs let a deontic name its bearer with `ruleml:Ind/@iri`, let a condition point
at another statement, and let another document point at this one.

Where the base comes from:

- A fixture's base is `https://w3id.org/panformal/readings/<fixture name>/`.
- A caller may give a reading its own base. A base the document states is the
  reading's own, whatever its value, and reads back as it is.
- A reading with no base gets one derived from its content: `ni:///sha-256;` followed
  by the unpadded base64url SHA-256 of the reading (RFC 6920). The same reading always
  gets the same base. The register then says so with the fact `pf:derivedBase(<base>)`
  (section 5), and a reader gives the reading back with no base. A document whose
  register says this of a base that is not its content's digest is refused.

Two readings of the same act need different bases, or their statement IRIs collide.

## 3. Layout and keys

### 3.1 Tiers

The schema wants the root's children in three tiers, and the writer keeps to them:

1. **Metadata.** Legal references, legal sources, roles, jurisdictions, then per
   statement its quotes, its external rules, its times and its temporal
   characteristics.
2. **Associations.** The register's, then each statement's.
3. **Statements.** The register, then for each statement its Context, its Alternatives
   if it is ambiguous, and its Statements collection.

A statement's **fragment** is its own top-level elements from all three tiers, in that
order. A host can store and serve one statement's fragment on its own. It refers to
the shared header (legal references, sources, roles) by keyref.

### 3.2 Collections

| Key | Element | Holds |
|---|---|---|
| `legal-references` | `lrml:LegalReferences` | one LegalReference per cited provision |
| `legal-sources` | `lrml:LegalSources` | the primary source, and any other act a part cites without a provision or quote |
| `roles` | `lrml:Roles` | one Role per party |
| `jurisdictions` | `lrml:Jurisdictions` | one Jurisdiction per territory used |
| `register-quotes` | `lrml:LegalSources` | quotes cited by roles and terms |
| `register-associations` | `lrml:Associations` | the provenance of roles and terms |
| `register` | `lrml:Statements` | the register's FactualStatements |
| `lq-<s>` | `lrml:LegalSources` | statement s's quotes |
| `sx-<s>` | `lrml:Sources` | rules in other documents that s relates to |
| `ts-<s>` | `lrml:Times` | s's dates of application |
| `cs-<s>` | `lrml:TemporalCharacteristics` | s's temporal characteristics |
| `as-<s>` | `lrml:Associations` | s's associations |
| `cx-<s>` | `lrml:Context` | puts `as-<s>` in scope of s |
| `ss-<s>` | `lrml:Statements` | s, its relations and its penalty |

### 3.3 Part keys

`<s>` is a statement's own key. It matches `[A-Za-z][A-Za-z0-9_.-]*`. A part of a
statement is keyed `<kind>-<path>-<s>`. The kind is two letters and the path never holds
a hyphen, so no two keys can collide. RuleML keys take a leading colon, as in the OASIS
examples, and a keyref names them without it.

| Key | Names |
|---|---|
| `st-<s>` | a PrescriptiveStatement or ConstitutiveStatement |
| `al-<s>` | the Alternatives of an ambiguous statement |
| `pa-<r>` | the Role of party r |
| `te-<t>` | the FactualStatement about term t, and so the term's IRI |
| `tl-<t>`, `td-<t>` | the term's label atom and its definition atom |
| `fs-document`, `fs-source`, `fs-pa-<r>` | register FactualStatements |
| `lr-<n>` | a LegalReference (its `@refersTo`) |
| `ls-<n>` | a whole act in `legal-sources`; `ls-1` is the primary source |
| `lq-<n>-<s>`, `rq-<n>` | a quote of statement s, or of the register |
| `sr-<j>-<s>` | an `lrml:Source` for relation j's target in another document |
| `ru-<s>` | the statement's `ruleml:Rule` |
| `dn-<s>` | the deontic operator |
| `ct-<s>` | the `ruleml:And` of the deontic content |
| `ex-<s>` | the `ruleml:Exists` that binds the occurrence of the action (section 7.2) |
| `ac-<s>`, `ob-<s>` | the action atom and its object |
| `pr-<s>` | the kind of presumption, on a constitutive head (section 7.1) |
| `at-<path>-<s>` | an atom in the conditions (`c…`) or requirements (`q…`) |
| `cn-<path>-<s>` | an And, Or or Neg in the conditions or requirements |
| `cn-r-<s>`, `cn-b-<s>` | a remedy's antecedent: the And of its own conditions and the breach, and the Or of several Violations (section 8.2) |
| `cn-a-<s>` | the antecedent of a statement with a scope: the And of the scope and the rest (section 6.1) |
| `ti-<j>-<s>` | time item j, an atom in the content |
| `tc-<j>-<s>`, `tm-<j>-<s>` | time item j as a TemporalCharacteristic, and its `ruleml:Time` |
| `ju-<n>` | a Jurisdiction |
| `re-<j>-<s>`, `re-<j>.<k>-<s>` | relation j of s: an Override, or for a reparation the `lrml:Violation` in s's antecedent |
| `rn-<j>-<s>`, `rn-<j>.<k>-<s>` | the native Reparation that repeats Violation `re-<j>[.<k>]-<s>` (section 8.2) |
| `rs-<j>-<s>`, `rs-<j>.<k>-<s>` | the OverrideStatement or ReparationStatement around it |
| `pn-<s>` | the PenaltyStatement that carries remedy s whole (section 8.2) |

A condition path starts at `c` (`s` for the scope, `q` for requirements) and adds `.k`
for the k-th operand, from 0. So `at-c.1.0-art33-1` is the first operand of the second operand of
statement art33-1's conditions.

Positions in three key forms are **normative**:

- `j` in `ti-<j>-<s>` and `tc-<j>-<s>` gives the order of the statement's time items.
- `j` in `re-<j>-<s>` gives the order of the statement's relations.
- Elements keyed `re-<j>.<k>-<s>` that share `j` are one relation to an ambiguous
  statement. Their targets are its members, in order, and `k` counts from 0.

## 4. Provenance

Every statement and every part with a source has **one Association** that applies the
provision and the quote to it:

```xml
<lrml:Association>
  <lrml:appliesSource keyref="#lr-1"/>
  <lrml:appliesSource keyref="#lq-2-art33-1"/>
  <lrml:toTarget keyref="#at-c.0-art33-1"/>
</lrml:Association>
```

**The provision.** Each distinct pair of act and provision is one LegalReference:

```xml
<lrml:LegalReference refersTo="lr-1" refID="Article 33(1)"
  refIDSystemSource="http://data.europa.eu/eli/reg/2016/679/oj"/>
```

This is the specification's own device for a citation that is not an IRI (3.4). An act
that is quoted must have an IRI with no fragment; a source that is only cited may have
one (a provision IRI such as `...#art_5`).

**The quote.** Each distinct quote of a statement is one LegalSource whose `@sameAs`
is a W3C Selectors and States IRI (Working Group Note, 23 February 2017, section 5):

```
<scope IRI>#selector(type=TextQuoteSelector,exact=<quote>[,prefix=<words before it>])
```

The Note combines the selector as a fragment "with the IRI of the Source", so the
selector selects in the resource that IRI names. The scope is therefore the provision's
own IRI where the profile derives one from the act and the LegalReference's `@refID`,
and the act's IRI otherwise:

| Act | Citation (`@refID`) | Provision IRI |
|---|---|---|
| `http://data.europa.eu/eli/<type>/<year>/<n>/oj` | `Article N` | `…/<n>/art_N/oj` |
| the same | `Article N(M)` | `…/<n>/art_N/par_M/oj` |
| `http://www.legislation.gov.uk/id/<type>/<year>/<n>` | `section N`, `regulation N` or `article N`, then any `(x)(y)…` | `…/<n>/section/N/x/y` (and so on) |

Any other citation ("Article 6(1)(a)", "Article 2, point (1)", "Part 2, Chapter 2")
gives no provision IRI, and the quote selects in the act. The ELI forms are the
Publications Office's own pattern for subdivisions of an act as published in the
Official Journal (`/art_1/par_2/oj` is its example). Points (`pnt_`) are left out until
their form is confirmed for every act. The legislation.gov.uk forms are the identifier
URIs (`IdURI`) the publisher's XML gives each provision; every one the fixtures use was
checked against the downloaded XML. Both are versioned as the reading is: an EU act's
`/oj` IRI names the Official Journal text, which is the text the fixtures quote, while
a UK `id` IRI names the provision whatever its version, and the version read is the
register's `eli:version_date`. The LegalReference stays: it gives the act and the
citation as written, and a reader takes the act from it, not from the selector.

- The keys come in the order `type`, `exact`, `prefix`. The Note does not fix an
  order, so the profile does, to keep the output byte-stable.
- Every character of the quote and the prefix except the RFC 3986 unreserved ones
  (`A-Z a-z 0-9 - . _ ~`) is percent-encoded as UTF-8. The Note requires at least
  space, `=`, `,` and `#` to be encoded, so a quote can never break the IRI.
- An IRI may have only one fragment, which is why a quoted act's IRI must have none.
- The Note says a fragment identifier is defined per media type and should be
  registered with IANA for each one, and that selector fragments may clash with a media
  type's own. The profile uses the selector IRI as a name for the words, in
  `LegalSource/@sameAs`; a tool that dereferences it gets the provision, or the act,
  and must apply the selector itself.
- `prefix` is present only when the quote occurs more than once in its provision. It
  holds the fewest words before the quote that make the pair occur once.

Where the scope is the act, the profile reads the selector inside the provision that the
LegalReference applied with it names, which the IRI cannot say on its own (section 15).

**Offsets are not carried.** A quote's start and end in the provision text are found
from the quote, and from its prefix when it has one. `panformal.model.locate` does
this.

A part with a quote and no provision applies only the quote. A part with neither
applies the whole act, as a LegalSource in `legal-sources`.

## 5. The register

The register is one `lrml:Statements` keyed `register`. It holds FactualStatements
(3.4, "an expression of fact") about the document, its source, its parties and its
terms. Their predicates come from existing vocabularies:

| Fact | Says |
|---|---|
| `dcterms:conformsTo(<base>, <https://w3id.org/panformal/ns/profile/0.1>)` | the document conforms to this profile version |
| `dcterms:title(<act>, "…"^^xs:string)` | the act's title |
| `eli:version_date(<act>, "…"^^xs:date)` | the date of the version that was read |
| `dcterms:language(<act>, "…"^^xs:language)` | the language of the text |
| `rdfs:label(<base#pa-r>, "…")` | a party's label |
| `rdfs:subClassOf(<base#pa-r>, <base#pa-p>)` | a party is a kind of another |
| `rdfs:label(<base#te-t>, "…")` | a defined term's words (atom `:tl-<t>`) |
| `rdfs:isDefinedBy(<base#te-t>, <act>)` | the act that defines the term (atom `:td-<t>`) |
| `pf:derivedBase(<base>)` | the base was derived from the content; the reading states none (section 2) |
| `rdf:type(<base#at-q…-s>, pf:Judgement)` | a requirement atom in a constitutive conclusion is a judgement (section 7.2); in `fs-judged` |

`eli:version_date` is `http://data.europa.eu/eli/ontology#version_date`. The ELI
ontology (version 1.4) defines it as "The point-in-time at which the provided
description of the legislation is valid", with range `xsd:date` and domain
`eli:LegalResource` or `eli:LegalExpression`. A version is always a date.

The facts about one subject share a FactualStatement: `fs-document`, `fs-source`,
`fs-pa-<r>`, `te-<t>`. Several facts sit in a `ruleml:And`. No rule uses these
predicates, so the register cannot change what a rule concludes.

Where a role is defined, where a term is introduced (`tl-<t>`) and where it is defined
(`td-<t>`) are Associations in `register-associations`, made as in section 4.

LegalRuleML has no element for a defined term. A ConstitutiveStatement defines a
concept by a rule, and a reading records the term's words, not a rule. So a term is an
IRI with a label.

## 6. Conditions

A statement's conditions are the `ruleml:if` of its `ruleml:Rule`. They are built from
`ruleml:And`, `ruleml:Or`, `ruleml:Neg`, exclusive disjunction (`xor`, lowered as below)
and three kinds of atom:

| Kind | Form | Its words |
|---|---|---|
| fact | `Atom(Rel "words")` | the `Rel` text, which is the predicate |
| judgement | `Operation[@type=pf:Judgement](Atom(Rel "words"))` | the `Rel` text |
| holds | `Atom(Rel[@iri=pf:holds], Ind[@iri=target])` with a Paraphrase | the Paraphrase |

- **A fact** is decided by a supplied fact. In RuleML two atoms with the same `Rel` text
  are the same proposition, so a fact's words are data.
- **A judgement** is an open-textured condition ("appropriate", "unlikely to result in
  a risk") that a person decides. Its value is unknown until then. It is never a fact, a
  default or a free boolean.
- **A reference** (`pf:holds`) is decided by another provision. The target is the IRI
  of a statement in this document (`<base>#st-<s>`, or `<base>#al-<s>` for an ambiguous
  one) or the IRI of a provision elsewhere. Its identity is the target, so its words are
  only for people.

**How a step ended.** A reference may ask how the statement it names ended, instead of
whether it holds. The atom then has the same form with one of three relations in place
of `pf:holds`:

| Outcome | `Rel/@iri` | True when |
|---|---|---|
| performed | `pf:performed` | the statement's action was done, as it says |
| expired | `pf:expired` | its time ran out and the action was not done |
| breached | `pf:breached` | the duty was broken |

"Fulfilled" does not say which. A prohibition is respected when its time ends with the
act not done (expired), and a permission may be used (performed) or left unused
(expired), and different rules follow. The three are separate propositions, and separate
from `pf:holds`: a value for one says nothing about another. A constitutive statement has
no outcome, and a permission is never breached. A remedy for a breach is still a
reparation (section 8.2): `pf:breached` is for a condition that is not one.

Negation is `ruleml:Neg`, strong negation. `ruleml:Naf` (negation as failure) would make
a judgement nobody has made yet count as "not met".

Exclusive disjunction (`xor` — "exactly one holds", as opposed to inclusive `or`, "either
or both") has no native element in LegalRuleML 1.0. The profile lowers `xor(c_0, …, c_{n-1})`
to a `ruleml:And` carrying `@style="pf:exclusiveOr"` whose first formula is
`ruleml:Or(c_0, …, c_{n-1})` (carrying each limb's provenance associations) followed by
one `ruleml:Neg(ruleml:And(c_i, c_j))` for every pair `0 <= i < j < n` (with distinct keys
and no duplicate associations). A plain LegalRuleML 1.0 reasoner therefore evaluates
`(c_0 ∨ … ∨ c_{n-1}) ∧ ⋀_{i<j} ¬(c_i ∧ c_j)` directly with exact exclusive-OR semantics,
while a profile reader sees `@style="pf:exclusiveOr"` and recovers the `xor` node losslessly.

`ruleml:Rule/@style="pf:closed"` marks conditions that are necessary as well as
sufficient ("only if", a "means" definition): when they fail, the statement is false,
not unknown. Without it the conditions are an open list.

An example from the GDPR Article 33(1) reading, a fact and a negated judgement:

```xml
<ruleml:And key=":cn-c-art33-1">
  <ruleml:formula index="1">
    <ruleml:Atom key=":at-c.0-art33-1">
      <ruleml:op>
        <ruleml:Rel>there is a personal data breach</ruleml:Rel>
      </ruleml:op>
    </ruleml:Atom>
  </ruleml:formula>
  <ruleml:formula index="2">
    <ruleml:Neg key=":cn-c.1-art33-1">
      <ruleml:strong>
        <ruleml:Operation type="https://w3id.org/panformal/ns/profile#Judgement">
          <ruleml:formula index="1">
            <ruleml:Atom key=":at-c.1.0-art33-1">
              <ruleml:op>
                <ruleml:Rel>the breach is unlikely to result in a risk to the rights and freedoms of natural persons</ruleml:Rel>
              </ruleml:op>
            </ruleml:Atom>
          </ruleml:formula>
        </ruleml:Operation>
      </ruleml:strong>
    </ruleml:Neg>
  </ruleml:formula>
</ruleml:And>
```

### 6.1 Scope

"Only if" is usually closed only within a scope. AI Act Article 6(3) says an Annex III
system "shall not be considered to be high-risk where" a test is met: given that the
system is in Annex III, it is not high-risk if and only if the test is met. Outside
Annex III the paragraph says nothing. Closing the whole antecedent would make it say
that every system outside Annex III is "not not-high-risk".

So a statement may have a **scope**: a condition tree, like the conditions, that names
the general trigger the statement speaks to. The statement holds when its scope and
its conditions both hold. The scope is always open: where it fails or is unknown, the
statement says nothing, even when its conditions are closed. Where the scope holds,
closed conditions decide the statement both ways. In four values, with s the scope's
value and c the conditions' (true where there are none), a closed statement has
evidence for it when both s and c have evidence for them, and evidence against it when
s has evidence for it and c has evidence against it. An open statement never has
evidence against it. Without a scope, s is true and nothing changes.

An "unless" whose words make the statement false, while the trigger stays open (SPEC
section 9), is the same shape: the trigger is the scope, and the exception is in the
closed conditions.

The encoding:

- The rule's `ruleml:if` is a `ruleml:And` keyed `cn-a-<s>`. Its first formula is the
  scope, built like the conditions with the path `s` (`at-s.0-<s>`, `cn-s-<s>`). Its
  second formula, if there is one, is the rest of the antecedent: the conditions (path
  `c`), or for a remedy the breach, or the And `cn-r-<s>` of both (section 8.2).
- A closed statement with a scope has `@style="pf:closedInScope"`, never `pf:closed`.
  It closes the second formula within the first.

A LegalRuleML consumer that does not know the profile reads an ordinary rule whose
antecedent is the scope and the conditions: when both hold, the statement holds, which
is right, and an unknown `@style` it ignores. It never derives that the statement is
false, so it never draws the wrong conclusion outside the scope; deriving falsity within
the scope needs the profile, as `pf:closed` does. A consumer that does not know
`pf:closedInScope` must refuse the document (rule C14) rather than close the scope
too.

Why not two rules, or a nested one. A second rule that concludes the negated deontic
cannot be written: a prescriptive rule's `ruleml:then` holds only a deontic formula, not
its negation. A rule nested in the first's `then` ("if scope then (if conditions then
deontic)") cannot be written either: neither a prescriptive nor a constitutive `then`
may hold a `ruleml:Rule`. The And with a style on the rule is what the schema allows, and
the key `cn-a-` says which formula is the scope, as `cn-r-` and `cn-b-` already say which
is a remedy's breach.

## 7. Deontic content and time

### 7.1 The statement

A prescriptive statement is an `lrml:PrescriptiveStatement` whose rule's `ruleml:then`
holds one deontic operator: `lrml:Obligation`, `Prohibition`, `Permission` or `Right`,
keyed `dn-<s>`. The deontic holds, in order:

- an `lrml:Paraphrase` with the modal as drafted, where it differs from the modality
  ("shall not be required" working as a permission);
- a `ruleml:slot` with `lrml:Bearer` and the party, if there is a bearer;
- a `ruleml:slot` with `lrml:AuxiliaryParty` and the party the norm is owed to, if any;
- one formula: the content.

A party in a slot is `<ruleml:Ind iri="<base>#pa-<r>">label</ruleml:Ind>`, the label
being the role's `rdfs:label`.

A statement's description, words for people about the statement as a whole, is the
`lrml:Comment` on its `ruleml:Rule`, before the rule's `ruleml:if`. The statement's own
Comment is not used for it: on a member of an `lrml:Alternatives` that is the reading's
answer (section 9).

A constitutive statement is an `lrml:ConstitutiveStatement`. Its rule's `ruleml:then`
is the content itself, with no deontic. The head atom (the action atom) carries the
Paraphrase, and the parties as slots keyed `pf:bearer` and `pf:auxiliaryParty`.
`lrml:Bearer` cannot be used there, because the metamodel gives it the domain
DeonticSpecification.

**A presumption.** "Shall be presumed to be in conformity" does not say that a thing
conforms. It says the law treats it as if it did, sometimes until somebody proves the
contrary. The head atom of such a statement has a slot keyed `pf:presumption` whose
filler is an `Ind` keyed `pr-<s>` that names the kind:

| Kind | `Ind/@iri` | The text |
|---|---|---|
| rebuttable | `pf:rebuttable` | says the contrary may be proved |
| conclusive | `pf:conclusive` | says the contrary may not be proved ("conclusive evidence") |
| unstated | `pf:unstated` | presumes, and does not say |

Beside `pf:rebuttable`, a slot keyed `pf:burden` may name the party who must prove the
contrary, where the text names one. The words that say who may rebut are often in another
paragraph, so an Association may apply its own source to `pr-<s>`. A presumption changes
nothing in how the statement is evaluated: it says what kind of answer "it holds" is. A
condition in the text ("unless the contrary is proved") is still a condition.

### 7.2 The content

The content is either the action atom alone, or a `ruleml:And` keyed `ct-<s>` whose
formulas are, in order:

1. the action atom, `ac-<s>`: its `Rel` text is the action, and its `ruleml:Ind`
   argument, if any, is the object (keyed `ob-<s>`);
2. at most one requirements formula, built like the conditions (path `q`);
3. the time items, in the order of their keys.

Time items are conjuncts of the content because a deadline or a period limits what
must, may or must not be done. The deontic cannot carry them as its own slots, because
the schema allows only Bearer and AuxiliaryParty keys there.

**One occurrence.** A conjunct beside the action would not say that the deadline is
met by the same doing of the action: `[FOR](A ∧ period)` forbids A and the period
together, not A during the period. So content with time items is quantified over one
occurrence of the action, the way RuleML ties a time to an atom with a shared variable
(the specification's own section 6.2 example gives `earned` and `reported` a shared
`year` argument):

```
[OBL] ∃occurrence (notify(occurrence, …) ∧ deadline(occurrence, 72 hours, …))
```

The content is a `ruleml:Exists` keyed `ex-<s>` that declares one `ruleml:Var`
`occurrence` and holds the And. The action atom's first argument is that Var (the
object follows it), and so is the first argument of every time item. Content with no
time items has no Exists and no Var. A constitutive statement's `then` is built the
same way, with one difference the schema forces: in a rule's `then`, a conjunction may
hold only atoms. So there a time standard is a bare `pf:standard` atom (still a
judgement, by definition), and a requirement atom that is a judgement is a plain atom
that the register types `pf:Judgement` (`rdf:type(<base>#<key>, pf:Judgement)`, in a
FactualStatement keyed `fs-judged`). Profile 0.1 wrote a `pf:Judgement` Operation there,
which the XSD refuses; no fixture had one.

### 7.3 Time items

A time item is an atom keyed `ti-<j>-<s>` whose `Rel/@iri` names its kind:
`pf:deadline`, `pf:period`, `pf:recurring`, `pf:fromDate` or `pf:until`. Its one
positional argument is the Var `occurrence`. Its words are its Paraphrase. Its parts are
slots, at most one of each, in this order:

| Slot key | Filler | Meaning |
|---|---|---|
| `time:hasDuration` | `Expr(Fun time:Duration)` with slots `time:numericDuration` (an `xs:decimal` above 0) and `time:unitType` | the bound |
| `pf:comparator` | `xs:string`: `<=`, `<`, `>=` or `>` | how the time of the act compares with the bound |
| `time:hasBeginning` | `Ind` holding the event's words | what the period runs from |
| `pf:beginnings` | `Expr(Fun pf:latest)` or `Expr(Fun pf:earliest)` over two or more `Ind`s, each holding one event's words | the events the period runs from the latest, or the earliest, of |
| `dcterms:conformsTo` | `Ind/@iri`: the act that says how the period is counted | the counting convention |
| `pf:qualifier` | `xs:string` | words that limit the item ("where feasible") |
| `time:inXSDDate` | `xs:date` | a calendar date the text states |

**Several beginnings.** "Three years from the date the cause of action accrued or the date
of knowledge (if later)" runs from the later of two events. `pf:beginnings` names them one
by one, beside the `time:hasBeginning` that gives the whole start in words. A period from
the `pf:latest` of its events has no start until every one of them has happened; one from
the `pf:earliest` starts with the first. If the text does not say which event counts, the
item has only its words.

The units are `time:unitHour`, `unitDay`, `unitWeek`, `unitMonth`, `unitYear` and
`pf:unitWorkingDay`. `xs:duration` cannot say "week" or "working day", so the profile
uses OWL-Time. A whole number is written without a point; any other has one.

The counting conventions are Regulation (EEC, Euratom) No 1182/71,
`http://data.europa.eu/eli/reg/1971/1182/oj`, and the Interpretation Act 1978,
`http://www.legislation.gov.uk/id/ukpga/1978/30`.

A time item has an `lrml:Comment` exactly when it has no `time:hasDuration`. The
Comment says why there is no bound.

**A time standard** ("without undue delay") is a judgement: an Operation typed
`pf:Judgement` around an atom whose `Rel/@iri` is `pf:standard` and whose arguments are
the Var `occurrence` and the words, as `xs:string`. It may have the same slots and Comment as any time item.

The GDPR Article 33(1) reading's two time items, as the writer produces them inside
`Exists occurrence`:

```xml
<ruleml:formula index="2">
  <ruleml:Operation type="https://w3id.org/panformal/ns/profile#Judgement">
    <ruleml:formula index="1">
      <ruleml:Atom key=":ti-0-art33-1">
        <lrml:hasComment>
          <lrml:Comment>a standard with no number; a person judges what is undue</lrml:Comment>
        </lrml:hasComment>
        <ruleml:op>
          <ruleml:Rel iri="https://w3id.org/panformal/ns/profile#standard"/>
        </ruleml:op>
        <ruleml:arg index="1">
          <ruleml:Var>occurrence</ruleml:Var>
        </ruleml:arg>
        <ruleml:arg index="2">
          <ruleml:Data xsi:type="xs:string">without undue delay</ruleml:Data>
        </ruleml:arg>
      </ruleml:Atom>
    </ruleml:formula>
  </ruleml:Operation>
</ruleml:formula>
<ruleml:formula index="3">
  <ruleml:Atom key=":ti-1-art33-1">
    <lrml:hasParaphrase>
      <lrml:Paraphrase>not later than 72 hours after having become aware of it</lrml:Paraphrase>
    </lrml:hasParaphrase>
    <ruleml:op>
      <ruleml:Rel iri="https://w3id.org/panformal/ns/profile#deadline"/>
    </ruleml:op>
    <ruleml:arg index="1">
      <ruleml:Var>occurrence</ruleml:Var>
    </ruleml:arg>
    <ruleml:slot>
      <ruleml:Ind iri="http://www.w3.org/2006/time#hasDuration"/>
      <ruleml:Expr>
        <ruleml:op>
          <ruleml:Fun iri="http://www.w3.org/2006/time#Duration"/>
        </ruleml:op>
        <ruleml:slot>
          <ruleml:Ind iri="http://www.w3.org/2006/time#numericDuration"/>
          <ruleml:Data xsi:type="xs:decimal">72</ruleml:Data>
        </ruleml:slot>
        <ruleml:slot>
          <ruleml:Ind iri="http://www.w3.org/2006/time#unitType"/>
          <ruleml:Ind iri="http://www.w3.org/2006/time#unitHour"/>
        </ruleml:slot>
      </ruleml:Expr>
    </ruleml:slot>
    <ruleml:slot>
      <ruleml:Ind iri="https://w3id.org/panformal/ns/profile#comparator"/>
      <ruleml:Data xsi:type="xs:string">&lt;=</ruleml:Data>
    </ruleml:slot>
    <ruleml:slot>
      <ruleml:Ind iri="http://www.w3.org/2006/time#hasBeginning"/>
      <ruleml:Ind>having become aware of the personal data breach</ruleml:Ind>
    </ruleml:slot>
    <ruleml:slot>
      <ruleml:Ind iri="http://purl.org/dc/terms/conformsTo"/>
      <ruleml:Ind iri="http://data.europa.eu/eli/reg/1971/1182/oj"/>
    </ruleml:slot>
    <ruleml:slot>
      <ruleml:Ind iri="https://w3id.org/panformal/ns/profile#qualifier"/>
      <ruleml:Data xsi:type="xs:string">where feasible</ruleml:Data>
    </ruleml:slot>
  </ruleml:Atom>
</ruleml:formula>
```

### 7.4 Dates of application

A from-date or until that is a calendar date and nothing more (no bound, comparator,
beginning, convention or qualifier) says when the norm applies. That is what LegalRuleML
time models (4.3.5), so it is native:

- a `ruleml:Time` keyed `tm-<j>-<s>` in `ts-<s>`, holding the date as `xs:date`. Its
  Comment says why there is no bound;
- an `lrml:TemporalCharacteristic` keyed `tc-<j>-<s>` in `cs-<s>`, with `forStatus`
  `lrml-vocab:Applicable`, `hasStatusDevelopment` `Starts` (from) or `Ends` (until),
  and `atTime` naming the Time. Its Comment holds the item's words;
- an Association applying the TemporalCharacteristic to `st-<s>`, and one applying its
  source to `tc-<j>-<s>`.

Any other from or until is a `pf:fromDate` or `pf:until` atom in the content.

## 8. Relations

Relations stay pairwise.

### 8.1 Overrides

An Override is a statement in `ss-<s>`, after statement s: `lrml:OverrideStatement`
keyed `rs-<j>-<s>`, holding `lrml:Override key="re-<j>-<s>" over="#st-<s>"
under="<target>"` (4.2.1).

### 8.2 Reparations

In the model a remedy (a statement with a reparation) applies when its own conditions
hold and a statement it repairs is breached; a breach presupposes that the breached
statement applies. LegalRuleML's Reparation means something narrower: "a sanction may
apply where the PrescriptiveStatement entails a Deontic Specification and when there
is a Violation of the Deontic Specification" (glossary, and 4.2.3.2), the sanction
being the PenaltyStatement's deontic formulas. A PenaltyStatement holds deontic
formulas only, not a `ruleml:Rule`, so it cannot hold the remedy's own conditions. A
consumer that followed a Reparation to a penalty naming a conditional remedy would
grant the remedy on any breach, without its conditions: under the Consumer Rights Act
2015 the section 24(5) gateways would vanish. So the profile states every remedy as an
ordinary rule, and uses the native elements only where they say the same:

- **The breach is in the remedy's antecedent.** For each Legal Rule a reparation names
  (each member of an ambiguous target), an `lrml:Violation` keyed `re-<j>[.<k>]-<s>`
  whose `@keyref` names the repaired statement, as the OASIS example 3 writes
  `<lrml:Violation keyref="#ps0"/>` in a rule's `if`. Several Violations are joined by a
  `ruleml:Or` keyed `cn-b-<s>`. With conditions of its own, the remedy's `ruleml:if` is
  a `ruleml:And` keyed `cn-r-<s>` of its own conditions (keyed as in section 6) and the
  breach; without, it is the breach alone. `@type="pf:Inferred"` and the provenance
  Association go on the Violation. `pf:closed` covers the whole antecedent, breach
  included. A remedy with a scope puts that antecedent second in the And `cn-a-<s>`
  (section 6.1), and `pf:closedInScope` closes it, breach included, within the scope.
- **A native Reparation only where the penalty is the whole remedy.** When the remedy is
  a deontic with no conditions or scope of its own, no date of application (section 7.4), no
  Override naming it as `@under`, and every statement it repairs is an obligation or a
  prohibition of this document, a consumer that follows the native link sees all of
  it. Then, and only then, each Violation also has a ReparationStatement keyed
  `rs-<j>[.<k>]-<s>` holding `lrml:Reparation key="rn-<j>[.<k>]-<s>"`, with
  `appliesPenalty` naming `#pn-<s>`, `toPrescriptiveStatement` naming the same target
  and the same `@type`; and one PenaltyStatement `pn-<s>` whose template is a bare
  keyref (5.12) to the remedy's own deontic, `<lrml:Obligation keyref="#dn-<s>"/>`.
  These repeat what the Violations say, and a reader reads the Violations.

A reading of a SuborderList (4.2.3.2) needs nothing more: "an element holds in the list
only if all the elements that precede it in the list have been violated", and each
element repairing the one before gives exactly that, since the one before applies only
when its own predecessor was violated.

### 8.3 Targets

The target is `#st-<t>` for a statement of this document. For a statement in another
document it is `#sr-<j>-<s>`, an `lrml:Source` in `sx-<s>` whose `@sameAs` is that
rule's IRI. 4.3.1 says Sources document "the IRI to the external LegalRuleML rules",
and 5.5.2.1 says they exist "so that external resources can be aliased with a local
identifier".

An Alternatives is not a Legal Rule, so a relation to an ambiguous statement is written
once per member, keyed `re-<j>.<k>-<s>` with k counting the members from 0. The target
is named by `@under` for an Override and by `@keyref` for a Violation.

A relation the text states has a provenance Association that quotes the words. A
relation the reading's author inferred has `@type="pf:Inferred"` on the Override or
Violation, and may have no quote.

The profile writes no rule strength. Nothing in a reading says whether a rule is strict
or defeasible, and the profile does not guess.

## 9. Alternative readings

An ambiguous statement is an `lrml:Alternatives` keyed `al-<s>` (4.2.4):

- its Comment is the question the readings disagree about;
- one `hasAlternative` per reading names the member statement `#st-<m>`;
- each member is an ordinary statement with its own Statements collection. Its Comment
  is that reading's answer;
- exactly one member has `@type="pf:PrimaryReading"`: the one the reading's author
  prefers, and the one a tool that carries a single reading uses;
- provenance and jurisdiction are applied to `al-<s>`.

The readings are numbered r1, r2, … by their order in the Alternatives.

## 10. Jurisdictions

A statement's territorial extent is an `lrml:Jurisdiction` (4.3.3) in `jurisdictions`,
keyed `ju-<n>`, whose `@sameAs` is the territory's IRI. An Association applies it to the
statement or the Alternatives.

legislation.gov.uk gives UK extents only as strings (`RestrictExtent="E+W"` in its XML)
and has no IRIs for them. Its RDF names countries in `dct:spatial` with Ordnance Survey
IRIs, which is not the same thing: "E+W" is one legal jurisdiction, not two countries.
So the profile names the extents it needs:

| Extent | IRI |
|---|---|
| E+W | `pf:extentEW` |
| E+W+S | `pf:extentEWS` |
| E+W+S+N.I. | `pf:extentEWSNI` |

## 11. The comment rule

`lrml:Comment` and `lrml:Paraphrase` hold words for people, as plain text. This fits 5.14:
they are "semantically neutral - their absence, presence or content have no semantic
effect". A reader may copy them into a field for people. It never parses them, and
never lets them decide a kind, a target, a number or an order.

| Words | Carrier |
|---|---|
| a statement's description | Comment on its `ruleml:Rule` |
| the modal as drafted | Paraphrase on the deontic, or on a constitutive head atom |
| a time item's words | Paraphrase on its atom; for a standard, its `xs:string` argument |
| why a time item has no bound | Comment on its atom, or on the `ruleml:Time` of a date of application |
| a date of application's words | Comment on the TemporalCharacteristic |
| a reference's words | Paraphrase on the `pf:holds` or outcome atom |
| the question of an ambiguous statement | Comment on the Alternatives |
| a reading's answer | Comment on the member statement |

Taking every Comment and Paraphrase out of a document changes nothing a reasoner can
conclude. panformal's reader then reads each missing field as `(not given)`, a
reference's missing words as its target IRI, and a missing description as none (the
field is optional).

## 12. Vocabulary

Namespace `https://w3id.org/panformal/ns/profile#`, ontology
`https://w3id.org/panformal/ns/profile`, version IRI `https://w3id.org/panformal/ns/profile/0.1`.
The Turtle is [profile/profile.ttl](profile/profile.ttl). It is not yet published at its
namespace.

| Term | Kind | Used as | Meaning |
|---|---|---|---|
| `pf:Document` | class | root `@type` | A LegalRuleML document that claims conformance to the profile |
| `pf:PrimarySource` | class | LegalSource `@type` | The act the document is a reading of; exactly one |
| `pf:PrimaryReading` | class | statement `@type` | The preferred member of an Alternatives |
| `pf:Inferred` | class | Override, Violation or Reparation `@type` | A relation the author inferred, which the text does not state |
| `pf:Judgement` | class | Operation `@type` | A person decides whether the one inner formula holds |
| `pf:closed` | individual | Rule `@style` | The conditions are necessary as well as sufficient |
| `pf:closedInScope` | individual | Rule `@style` | Within the scope (the first formula of `cn-a-<s>`), the rest of the antecedent is necessary as well as sufficient; outside it, nothing is said |
| `pf:exclusiveOr` | individual | And `@style` | Lowered exclusive disjunction: one `Or` of the limbs followed by pairwise `Neg(And)` exclusions |
| `pf:holds` | property | `Rel/@iri`, unary | True when the named statement or provision holds |
| `pf:performed` | property | `Rel/@iri`, unary | True when the named statement's action was done |
| `pf:expired` | property | `Rel/@iri`, unary | True when the named statement's time ran out and its action was not done |
| `pf:breached` | property | `Rel/@iri`, unary | True when the named duty was broken |
| `pf:standard` | property | `Rel/@iri`: the occurrence, the words | A time word with no number; only inside a `pf:Judgement` |
| `pf:derivedBase` | property | `Rel/@iri`, unary, in the register | The base was derived from the content (RFC 6920); the reading states none |
| `pf:deadline` | property | `Rel/@iri`, over the occurrence | The occurrence of the action falls within this time limit |
| `pf:period` | property | `Rel/@iri`, over the occurrence | The occurrence falls in, or lasts for, this period |
| `pf:recurring` | property | `Rel/@iri`, over the occurrence | Occurrences repeat at the `time:hasDuration` interval |
| `pf:fromDate` | property | `Rel/@iri`, over the occurrence | The occurrence is on or after an event or a bound |
| `pf:until` | property | `Rel/@iri`, over the occurrence | The occurrence is before an event or a bound |
| `pf:comparator` | property | slot key | `<=`, `<`, `>=` or `>` |
| `pf:beginnings` | property | slot key | The events a period runs from the latest or earliest of |
| `pf:latest`, `pf:earliest` | function | `Fun/@iri` in `pf:beginnings` | The last, or the first, of its events to happen |
| `pf:qualifier` | property | slot key | Words that limit a time item, as a string |
| `pf:bearer` | property | slot key | The party a constitutive statement is addressed to |
| `pf:auxiliaryParty` | property | slot key | The party a constitutive statement relates to |
| `pf:presumption` | property | slot key | What the constitutive statement establishes is presumed |
| `pf:rebuttable`, `pf:conclusive`, `pf:unstated` | individual | `Ind/@iri` in `pf:presumption` | Whether the text lets the contrary be proved, or does not say |
| `pf:burden` | property | slot key | The party who must prove the contrary |
| `pf:unitWorkingDay` | individual (`time:TemporalUnit`) | `time:unitType` value | A working day under the item's counting convention |
| `pf:extentEW` | individual (Jurisdiction) | Jurisdiction `@sameAs` | England and Wales |
| `pf:extentEWS` | individual (Jurisdiction) | Jurisdiction `@sameAs` | England, Wales and Scotland |
| `pf:extentEWSNI` | individual (Jurisdiction) | Jurisdiction `@sameAs` | The whole United Kingdom |

Reused, not minted:

- Dublin Core terms (`http://purl.org/dc/terms/`): `title`, `language`, `conformsTo`.
- ELI (`http://data.europa.eu/eli/ontology#`): `version_date`.
- RDFS (`http://www.w3.org/2000/01/rdf-schema#`): `label`, `subClassOf`, `isDefinedBy`.
- OWL-Time (`http://www.w3.org/2006/time#`): `Duration`, `numericDuration`, `unitType`,
  `hasDuration`, `hasBeginning`, `inXSDDate`, and `unitHour`, `unitDay`, `unitWeek`,
  `unitMonth`, `unitYear`.
- The LegalRuleML vocabulary (`http://docs.oasis-open.org/legalruleml/ns/v1.0/vocab#`):
  `Applicable`, `Starts`, `Ends`.
- W3C Selectors and States: `TextQuoteSelector` and its `exact` and `prefix` keys.

## 13. Conformance

A document is **panformal-profile conformant** when rules C1 to C26 hold.
`panformal check FILE` runs them, and `panformal.check_profile(text)` does the same in
the library. Reading a document that claims the profile (its root is typed
`pf:Document`) runs them too: a broken rule refuses the document in strict mode, and
otherwise is reported as a loss in the conversion's report, never passed over
(DECISIONS D21). A compact document is checked after the tags of its skippable edges are
deleted, so both forms meet the same rules. The command exits 0 when the document
conforms and 1 when it does not, listing each broken rule with its number and line
(DECISIONS D4).

Document

- **C1** The document satisfies section 7 of the specification: #1, valid against
  `lrml-normal.xsd` or `lrml-compact.xsd` for its form; and #2: every `@index` agrees
  with its position, every IRI is absolute, and every key is unique once a RuleML key's
  leading colon is dropped.
- **C2** The root has `@type="pf:Document"` and an absolute `xml:base` with no
  fragment, and the register holds exactly one
  `dcterms:conformsTo(<xml:base>, <https://w3id.org/panformal/ns/profile/0.1>)`. A
  `pf:derivedBase` fact is at most one, about the base, and the base starts
  `ni:///sha-256;`.
- **C3** Every element is in the `lrml:` or `ruleml:` namespace. `lrml:Comment` and
  `lrml:Paraphrase` hold text only, with no child elements.
- **C4** Exactly one LegalSource has `@type="pf:PrimarySource"`.
- **C5** Every `@keyref`, `@over`, `@under`, `appliesPenalty` and
  `toPrescriptiveStatement` names a key in the document. Every `Ind/@iri` that starts
  with the base and `#` names a key in the document. Time items and relations are keyed
  `ti-<j>-<s>`, `tc-<j>-<s>` and `re-<j>[.<k>]-<s>`, so that their positions can be read.
- **C6** Every `pf:` IRI used is a term of section 12, in the position the table gives.

Provenance

- **C7** Every statement, and every Alternatives, is the target of exactly one
  Association that applies a source.
- **C8** A provenance Association applies at most one LegalReference and at most one
  quote LegalSource, or else one whole act. A quote's `@sameAs` matches
  `<scope>#selector(type=TextQuoteSelector,exact=<encoded>[,prefix=<encoded>])`, and
  with a LegalReference applied beside it the scope is the provision IRI section 4
  derives from that LegalReference, or its `@refIDSystemSource` where none is derived.

Parties and register

- **C9** Every Bearer, AuxiliaryParty, `pf:bearer`, `pf:auxiliaryParty` or `pf:burden` slot is filled
  by an `Ind` whose `@iri` is `<base>#pa-<r>` for a Role `pa-<r>`, and whose text is
  that Role's `rdfs:label`.
- **C10** Every Role has exactly one `rdfs:label` fact and at most one `rdfs:subClassOf`
  fact, whose object is another Role. The subclass graph has no cycle.
- **C11** The register's FactualStatements use only the predicates of section 5, and no
  other statement uses them.

Conditions

- **C12** Every atom in the conditions or the requirements has exactly one kind: a fact
  (`Rel` with text and no `@iri`), a judgement (the only formula of a `pf:Judgement`
  Operation, or in a constitutive `then` an atom the register types `pf:Judgement`, and
  no other atom is so typed) or a reference (`Rel/@iri` one of `pf:holds`, `pf:performed`,
  `pf:expired` and `pf:breached`, exactly one `Ind/@iri` argument, and a Paraphrase).
- **C13** Every `ruleml:Operation` has `@type="pf:Judgement"` and exactly one formula,
  which is an Atom. `ruleml:Negation`, `ruleml:Naf` and `ruleml:Equivalent` do not occur.
- **C14** `ruleml:Rule/@style` is absent, `pf:closed` on a rule with no scope, or
  `pf:closedInScope` on a rule whose antecedent is an And keyed `cn-a-<s>` of two
  formulas. An And keyed `cn-a-<s>` is a rule's whole `ruleml:if`, with one or two
  formulas. `ruleml:And/@style` is absent or `pf:exclusiveOr` on an And whose first
  formula is a non-empty `Or` of `n` formulas followed by `n*(n-1)/2` `Neg(And)` pairs.

Content and time

- **C15** A deontic's formula, or a constitutive `ruleml:then`, is the action atom, or
  an `And` whose first formula is the action atom, then at most one requirements
  formula, then only time items. Time items occur nowhere else. Content with time
  items, and only that, is a `ruleml:Exists` declaring the one Var `occurrence`, and
  the action atom and every time item take it as their first argument.
- **C16** A time item is an Atom whose `Rel/@iri` is `pf:deadline`, `pf:period`,
  `pf:recurring`, `pf:fromDate` or `pf:until`, with a Paraphrase and one argument (the
  occurrence); or a `pf:Judgement` Operation over a `pf:standard` atom whose arguments
  are the occurrence and one `xs:string` (in a constitutive `then`, that atom alone). Either kind's slot
  keys come from `time:hasDuration`, `pf:comparator`, `time:hasBeginning`,
  `pf:beginnings`, `dcterms:conformsTo`, `pf:qualifier` and `time:inXSDDate`, each at most once.
- **C17** `time:hasDuration` holds a `time:Duration` Expr with exactly one
  `time:numericDuration` (an `xs:decimal` above 0) and one `time:unitType` from the six
  units of section 7.3. A time item has a Comment exactly when it has no
  `time:hasDuration`.
  `pf:beginnings` holds one `pf:latest` or `pf:earliest` Expr over two or more different
  events, and only beside a `time:hasBeginning`.
- **C18** `pf:comparator` is one of `<=`, `<`, `>=`, `>`. `dcterms:conformsTo` in a time
  item names `http://data.europa.eu/eli/reg/1971/1182/oj` or
  `http://www.legislation.gov.uk/id/ukpga/1978/30`.
- **C19** A TemporalCharacteristic has `forStatus` Applicable, `hasStatusDevelopment`
  Starts or Ends, and `atTime` naming a `ruleml:Time` that holds one `xs:date`.

Relations and readings

- **C20** An Override or Violation without `pf:Inferred` is the target of a provenance
  Association that applies a quote.
- **C21** A remedy has native Reparations exactly when section 8.2 allows them, one
  `rn-<p>-<s>` for each Violation `re-<p>-<s>`, naming the same target with the same
  `@type`; `appliesPenalty` names `pn-<s>`, whose template is a bare keyref to `dn-<s>`.
- **C22** `@over`, `@under` and a Violation's `@keyref` name a statement or an
  `lrml:Source` with `@sameAs`. Elements keyed `re-<j>.<k>-<s>` that share `j` name, in
  order of k, exactly the members of one Alternatives.
- **C23** Every Alternatives has at least two members, each a statement. Exactly one is
  `pf:PrimaryReading`, and `pf:PrimaryReading` appears nowhere else. The Alternatives
  and each member have a Comment.
- **C24** A Jurisdiction is applied only by Associations whose targets are statements
  or Alternatives.
- **C25** An `lrml:Violation` occurs only as the breach in a rule's antecedent: the
  whole `ruleml:if` (or the second formula of the And `cn-a-<s>` that is), a formula of
  the Or `cn-b-<s>` that is, or the second formula of the And `cn-r-<s>` that is.
- **C26** `pf:presumption` and `pf:burden` slots occur only on the head atom of a
  constitutive statement. `pf:presumption` names one of its three kinds, and `pf:burden`
  is only beside `pf:rebuttable`.

## 14. Reading a profile document without knowing the profile

A LegalRuleML tool that knows nothing of the profile still reads a valid document, but
it does not get the whole reading. Three kinds of consumer get three different amounts:

- a **LegalRuleML consumer** reads the native elements as the specification defines
  them, and treats `pf:` IRIs and the profile's `@type` values as names it does not
  know;
- an **RDF-aware consumer** gets triples only through a mapping from RuleML atoms to
  RDF, which neither LegalRuleML nor the profile defines. Under the obvious one (a
  binary atom whose predicate and arguments are IRIs is a triple), the register's facts
  are triples and nothing else is;
- a **profile-aware consumer** (panformal's reader) reads everything in this page.

What the first two can and cannot infer, construct by construct:

| Construct | A LegalRuleML consumer | Needs the profile for |
|---|---|---|
| Statements, deontics, bearers, objects | native elements, read as meant | nothing |
| Conditions (And, Or, Xor, Neg, fact atoms) | a rule whose atoms are propositions named by their words (`xor` lowered to `(Or …) ∧ ⋀ ¬(c_i ∧ c_j)`) | nothing |
| A judgement | an Operation with an unknown `@type`; a consumer that ignores the type may read the inner atom as an ordinary fact | knowing that a person decides it and that it has no default |
| A reference (`pf:holds`) | an atom with an unknown predicate over a statement IRI; a negation-as-failure reasoner never fires the rule | knowing that the named statement decides it |
| An outcome (`pf:performed`, `pf:expired`, `pf:breached`) | as for `pf:holds` | knowing how the named statement ended |
| A presumption | the head atom, derived as any other, with an unknown slot | knowing that it was presumed, not shown, and who may rebut it |
| Closed conditions | an ordinary rule: failed conditions give "not derived" | deriving that the statement is false |
| A scope | the first conjunct of the antecedent: the rule fires only when it holds, which is right | that closure holds only within it (`pf:closedInScope`); a consumer that never derives falsity draws no wrong conclusion |
| A time item | the deontic is about one occurrence of the action, `∃occurrence (action(occurrence) ∧ P(occurrence, …))`, with P an unknown predicate | what P says: the bound, the comparator, the event it runs from, the counting convention; so it cannot confirm compliance |
| A qualifier ("where feasible") | a string in a slot | that it limits the item; the profile itself does not interpret it |
| A date of application | a native TemporalCharacteristic, read as meant | nothing |
| A duration | an OWL-Time `Duration` function term | nothing, if it knows OWL-Time |
| An Override | native, read as meant | nothing |
| A reparation | the remedy is a rule whose antecedent holds the `lrml:Violation` of the repaired statement beside the remedy's own conditions: it applies only on that breach, under those conditions. A native Reparation and PenaltyStatement appear only where the penalty is the whole remedy (section 8.2), so following them never grants more than the reading | nothing |
| An inferred relation | an Override or Violation with an unknown `@type`, read as stated; only stated ones quote the text | telling inferred from stated |
| A rule in another document | an Override or Violation naming an `lrml:Source` | nothing; it cannot resolve the rule, which is true |
| Alternatives | native Alternatives with no preferred member | the primary reading |
| A quote | a LegalSource whose IRI is the provision (where one is derived, section 4) or the act, with a W3C selector fragment | where the scope is the act, which provision to look in; it may otherwise match an earlier occurrence of the words |
| A jurisdiction | a native Jurisdiction | the meaning of the profile's three UK extent IRIs |
| Title, version date, language, labels, terms | FactualStatements over IRI predicates from Dublin Core, ELI and RDFS | nothing, if it knows those vocabularies |
| A party hierarchy | an `rdfs:subClassOf` fact between two Role IRIs | see below |
| The derived base | a `pf:derivedBase` fact | knowing the reading states no base |

**The party hierarchy, precisely.** An RDF-aware consumer with the mapping above gets
`<…#pa-child> rdfs:subClassOf <…#pa-parent>` and can infer, by RDFS, that every member
of the child class is a member of the parent class. It cannot infer that a duty whose
Bearer slot names the parent's IRI binds a member of the child class: the slot names
the Role (the class) itself, not a filler, and neither LegalRuleML nor the profile says
that a deontic borne by a class is borne by its subclasses. That inference needs a
profile-aware consumer.

## 15. Where LegalRuleML is silent, and what the profile decides

- **IRI from base and key (5.12).** "Concatenated with the base IRI" does not say
  whether a `#` goes in between. The profile says it does.
- **RuleML keys and LegalRuleML keyrefs.** A keyref `#at-x` names `ruleml:Atom
  key=":at-x"` once the leading colon is dropped, as section 7 #2.4 does for
  uniqueness. Nothing says so for references, but the OASIS examples rely on it.
- **`@type` on `ruleml:Operation`.** 5.6 lists `@type` and `@style` as Operation's
  specialisers. 5.13 says `@type` "has quite different semantics on RuleML elements".
  The profile reads `@type` on an Operation as "which operator", and leaves `@style`
  free for a semantic profile.
- **Rule strength.** 5.6 implies an IRI, but `Rule/@strength` is an enumeration in the
  schema. The profile writes no strength.
- **Paraphrase on a deontic.** 5.5.1.1 lists the nodes that may carry a Paraphrase, and
  deontics are not among them. The schema accepts one on `lrml:Obligation`, and 3.4
  allows a paraphrase of "a fragment of" a rule, so the profile puts the modal as
  drafted there.
- **Penalties.** 4.2.3.2 describes a penalty as a list of deontic formulas, with no
  conditions of its own. So a remedy is a rule with the breach in its antecedent, and a
  PenaltyStatement is written only for a remedy it can carry whole (section 8.2).
- **Violation in an antecedent.** The schema allows `lrml:Violation` wherever a formula
  may stand, and the OASIS example 3 puts one, naming a statement by `@keyref`, in a
  rule's `if`. The specification does not say what it means there; the profile reads
  it as "the named statement is violated", which is the glossary's definition of a
  Violation.
- **Time and the action.** 4.3.5 models the life of a norm, not the time inside it, and
  RuleML ties times to atoms only through shared arguments (6.2's example). So the
  profile binds one occurrence of the action with `ruleml:Exists` and passes it to each
  time item (section 7.2).
- **Metamodel namespace.** 3.3 gives `http://docs.oasis-open.org/legalruleml/ns/mm/v1.0/`,
  while 5.5.1 and the RDFS files use `http://docs.oasis-open.org/legalruleml/ns/v1.0/metamodel#`.
  The vocabulary cites the second.
- **Slots on deontics.** 5.10.5 adopts slots "for expressing properties of deontic
  formulas", but the schema allows only Bearer and AuxiliaryParty keys there. So time
  items are conjuncts of the content.
- **Selectors.** A W3C selector applies to the resource its IRI names. Where the
  profile derives a provision IRI that resource is the provision. Elsewhere it is the
  whole act, and the profile narrows it to the provision named by the LegalReference
  applied with it; a tool that ignores the LegalReference may then match an earlier
  occurrence of the same words in the act.
- **`xml:base`.** The specification makes it optional. The profile requires it.

## 16. The JSON form

The format `json` (extension `.panformal.json`) is a profile document's content as
JSON, for programs, as pandoc's `-t json` is for its document tree. The LegalRuleML
profile document stays the canonical form for storage and exchange. The JSON is
versioned by the profile version, `profile_version`, and its schema is
`src/panformal/model/schema.json` (`$id`
`https://w3id.org/panformal/ns/profile/0.1/panformal.schema.json`). panformal writes it in one
canonical spelling: optional fields that are null, empty or false are left out, and keys
come in schema order. Profile to JSON to profile, and JSON to profile to JSON, are both
exact, byte for byte; the tests check this for every fixture.

Every key stands for one profile element or term. A key used in more than one place
means the same thing in each.

| JSON key | Where | Profile element or term |
|---|---|---|
| `profile_version` | document | the version in `dcterms:conformsTo(<base>, <https://w3id.org/panformal/ns/profile/0.1>)` |
| `base` | document | `xml:base` on `lrml:LegalRuleML`, unless the register says it was derived (`pf:derivedBase`) |
| `primary_source` | document | the `lrml:LegalSource` typed `pf:PrimarySource` |
| `same_as` | legal source | `LegalSource/@sameAs` |
| `title` | legal source | a `dcterms:title` fact in the register |
| `version_date` | legal source | an `eli:version_date` fact in the register |
| `language` | legal source | a `dcterms:language` fact in the register |
| `roles` | document | `lrml:Roles`, one `lrml:Role` each |
| `terms` | document | the register's term FactualStatements, keyed `te-<key>` |
| `statements` | document | the statements, each a `lrml:Statements` collection or an `lrml:Alternatives` |
| `key` | role, term, statement | `@key` without its prefix: `pa-`, `te-`, `st-` or `al-` |
| `label` | role, term | an `rdfs:label` fact in the register |
| `sub_class_of` | role | an `rdfs:subClassOf` fact in the register |
| `is_defined_by` | term | the Association to the term's `rdfs:isDefinedBy` fact (`td-<key>`); its act is the fact's object |
| `source` | role, term, statement, part | the `lrml:Association` that applies the provision and the quote to it (for a term, to its label fact `tl-<key>`) |
| `system_source` | source | `LegalReference/@refIDSystemSource`, or, with no LegalReference, the IRI the quote's selector is on |
| `ref_id` | source | `LegalReference/@refID` |
| `quote` | source | the selector's `exact` |
| `prefix` | source | the selector's `prefix` |
| `description` | statement | the `lrml:Comment` on the statement's `ruleml:Rule` |
| `modality` | statement | the deontic element in `ruleml:then`: `lrml:Obligation`, `Prohibition`, `Permission` or `Right`; null for a `lrml:ConstitutiveStatement` |
| `paraphrase` | statement | `lrml:Paraphrase` on the deontic, or on a constitutive head atom |
| `presumption` | statement | the `pf:presumption` slot on a constitutive head |
| `burden` | presumption | the `pf:burden` slot |
| `bearer` | statement | the `lrml:Bearer` slot, or `pf:bearer` on a constitutive head |
| `auxiliary_party` | statement | the `lrml:AuxiliaryParty` slot, or `pf:auxiliaryParty` on a constitutive head |
| `action` | statement | the action atom `ac-<key>`, the first formula of the content (inside `Exists occurrence` when it has time items) |
| `object` | statement | the action atom's `ruleml:Ind` argument, `ob-<key>` |
| `text` | action, object | the action's `ruleml:Rel` text, or the object's `ruleml:Ind` text |
| `scope` | statement | the first formula of the And `cn-a-<key>` that is the `ruleml:if` |
| `if` | statement | `ruleml:if`; with a scope, the second formula of `cn-a-<key>`; for a remedy, its own conditions without the breach (`cn-r-<key>`'s first formula) |
| `closed` | statement | `ruleml:Rule/@style="pf:closed"`, or `pf:closedInScope` with a scope |
| `requirements` | statement | the formula after the action in the content |
| `times` | statement | the time items: content atoms `ti-<j>`, and TemporalCharacteristics `tc-<j>`, in order of `j` |
| `relations` | statement | the `lrml:Override`s and the `lrml:Violation`s in the antecedent keyed `re-<j>`, in order of `j` |
| `question` | statement | the `lrml:Comment` on the `lrml:Alternatives` |
| `alternatives` | statement | `lrml:Alternatives`, one `hasAlternative` each, numbered r1, r2, ... by position |
| `jurisdiction` | statement | the `lrml:Jurisdiction` an Association applies to the statement, by its `@sameAs` |
| `op` | formula, beginnings | the RuleML node: `ruleml:And`, `ruleml:Or`, `ruleml:Neg` or `ruleml:Atom`; in beginnings, `pf:latest` or `pf:earliest` |
| `formulas` | formula | the `ruleml:formula` (or, under `Neg`, `ruleml:strong`) edges |
| `kind` | atom | `fact` (a bare atom), `judgement` (`ruleml:Operation` typed `pf:Judgement`) or `holds` (`pf:holds`) |
| `kind` | time item | `pf:deadline`, `pf:standard`, `pf:period`, `pf:recurring`, `pf:fromDate` or `pf:until` |
| `rel` | atom | `ruleml:Rel` text; for `holds`, the atom's `lrml:Paraphrase` |
| `outcome` | atom | the relation in place of `pf:holds`: `pf:performed`, `pf:expired` or `pf:breached` |
| `target` | atom, relation | the argument of `pf:holds` or of an outcome; `Override/@under` or `Violation/@keyref` |
| `duration` | time item | the `time:hasDuration` slot, a `time:Duration` |
| `numeric_duration` | duration | `time:numericDuration` |
| `unit_type` | duration | `time:unitType` |
| `comment` | time item | the `lrml:Comment` that says why there is no bound |
| `comparator` | time item | `pf:comparator` |
| `has_beginning` | time item | `time:hasBeginning` |
| `beginnings` | time item | `pf:beginnings` |
| `events` | beginnings | the arguments of `pf:latest` or `pf:earliest` |
| `conforms_to` | time item | `dcterms:conformsTo`, the act that says how the period is counted |
| `qualifier` | time item | `pf:qualifier` |
| `date` | time item | `time:inXSDDate`, or the `ruleml:Time` of a TemporalCharacteristic |
| `type` | relation | `lrml:Override` (override) or `lrml:Violation` (reparation) |
| `inferred` | relation | `@type="pf:Inferred"` |
| `primary` | alternative | `@type="pf:PrimaryReading"` on the member statement |
| `answer` | alternative | the `lrml:Comment` on the member statement |
| `statement` | alternative | the member statement `hasAlternative` names |

Three keys use short names for model values that are not IRIs: `modality` holds
`obligation`, `prohibition`, `permission` or `right`; `unit_type` holds `hour`, `day`,
`working_day`, `week`, `month` or `year` (OWL-Time's units, and `pf:unitWorkingDay`);
`conforms_to` holds `eu-1182-71` or `uk-interpretation-act-1978` (the acts
`http://data.europa.eu/eli/reg/1971/1182/oj` and
`http://www.legislation.gov.uk/id/ukpga/1978/30`).

Foreign interchange adds the following keys (§17). They describe the original
foreign tree, which is outside the profile.

| JSON key | On | Meaning |
|---|---|---|
| `ruleml` | document | foreign structure and projection metadata |
| `version` | ruleml | interchange extension version |
| `root` | ruleml | LegalRuleML document element |
| `unresolved` | ruleml | local references already unresolved at import |
| `unprojected` | ruleml | reason no projection was made |
| `name` | node | expanded element name |
| `attributes` | node | attributes by expanded name |
| `children` | node | child elements in document order |
| `text` | node | literal element text |
| `tail` | node | mixed content following the element |
| `binding` | node | reference to an editable text field |
| `statement` | binding | key of the statement that owns the leaf |
| `field` | binding | action or object |

## 17. Foreign structure in JSON

An optional top-level `ruleml` object carries foreign LegalRuleML. Its own
`version` is 1. The surrounding `profile_version` still describes the shape of
the convenience fields. It makes no claim that the foreign XML follows this
profile. A document with the profile type still goes through §13, including
when read with `panformal.read_structure`.

Use `panformal.read_structure(xml)` for structural interchange of foreign
OASIS documents. The ordinary LegalRuleML reader also selects this path for
schema-valid foreign documents with a slot attached to an Atom or Expr.
It retains the existing defeater refusal. For other foreign inputs the ordinary
reader continues to use the existing projection and import log.

The authoritative formula is the compact tree at `ruleml.root`. Each node has
an expanded XML `name`, optional `attributes`, ordered `children` and, where
present, `text` and mixed-content `tail`. Attribute names and qualified
`xsi:type` values use expanded names. Prefix spelling, indentation, XML comments
and schema location hints are outside the model. Ordered arguments, slots,
variables, keys, references, annotations and nested expressions stay where
they occur. No event or duration inside a term becomes a new duty or deadline.
Out-of-order indices that cannot be represented positionally are refused.

A simple outer Rel or Ind can have a `binding` instead of text. The binding
names the owning statement key and its action or object field. Edit the
corresponding field's text to change that leaf. Validation rebuilds the XML,
checks the schema and compares its projection with the model. It refuses stale
projections, missing owners and newly dangling local references. Pre-existing
unresolved local references are recorded in `unresolved`. If a projection is
unavailable, `unprojected` gives the reason and the statement list is empty.

| Target | Structural coverage | Execution of foreign constraints |
|---|---|---|
| JSON | Versioned tree | Unsupported |
| Normalized and compact LegalRuleML | Rebuilt and schema checked, outside this profile | Unsupported |
| L4, Lean, Catala, s(CASP) | Refused with paths to the affected slots or root | Unsupported |

The report's `ledger.ruleml` records structural preservation and unsupported
execution separately from carried, approximated and lost profile occurrences.
A lossless interchange report establishes no executable interpretation.
Read-back compares the whole tree, including any attached constraints.
A form that cannot be reconstructed validly fails conversion.

Existing profile documents require no migration. Readers that only understand
the earlier closed JSON schema must reject this extension. Never strip the
field to downgrade a model. Re-import the original XML to recover structure
omitted by a previous projection.

The interchange tests cover ten vendored OASIS files (five pairs) through
JSON and both XML forms. All ten preserve structure. None is certified for
foreign execution. In a separate local check, four independent producer
files (two profile readings, each in both forms) survived JSON and both XML
forms, with identical bytes in the original form. This only checks what the
producer supplied. It cannot detect information lost before export.
