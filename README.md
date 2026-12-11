# panformal

A converter between the languages of legal structure, in the spirit of pandoc.

People write legal rules down in many formal languages: LegalRuleML, L4, Catala,
Lean, Prolog-family rule languages, and the JSON shapes of individual products.
Each has its own tools, and nothing moves a rule from one to another. panformal
reads a rule in one language, then writes it out in another, and reports exactly
what the target could not carry.

```
panformal rules.l4 -t legalruleml -o rules.lrml
panformal rules.lrml -t l4 -o rules.l4 --report loss.json
panformal rules.lrml -t lean -o Rules.lean
```

A reading of the law is stored and exchanged as a **panformal profile document**: an
ordinary LegalRuleML Core 1.0 file, valid against the OASIS schemas, that follows the
rules in [docs/PROFILE.md](https://github.com/prisonblues/panformal/blob/main/docs/PROFILE.md). `panformal check FILE` tests a file
against them. For programs, the same content is also published as JSON (`-t json`),
as pandoc publishes its document tree with `-t json`.

Status: early. LegalRuleML and L4 (read and write), and Lean 4, Catala and
s(CASP) (write), work, and are tested against 28 readings of EU and UK law. The
profile may still change before 1.0.

## Formats

| Format | Name | Read | Write | Checked by |
|---|---|---|---|---|
| LegalRuleML Core 1.0, normalized (the panformal profile) | `legalruleml` | yes | yes | the OASIS XML Schema, and `panformal check` |
| LegalRuleML Core 1.0, compact (the panformal profile) | `legalruleml-compact` | yes | yes | the OASIS XML Schema, and `panformal check` |
| panformal JSON (the profile's content, for programs) | `json` | yes | yes | its JSON Schema |
| L4 | `l4` | yes (a subset) | yes | L4's own checker |
| Lean 4 | `lean` | yes (files on the kernel) | yes | the Lean compiler, against a small kernel in [`lean/`](https://github.com/prisonblues/panformal/tree/main/lean/) |
| Catala | `catala` | yes (a subset) | yes | the Catala compiler (typecheck, and runs in the tests) |
| s(CASP) | `scasp` | yes (a subset) | yes | s(CASP) in SWI-Prolog (loads, and queries in the tests) |

Every checker runs in CI, and a missing tool fails the build rather than skipping.
Readers refuse what they cannot read, with a line number, rather than guess.

Every writer publishes a coverage table (`panformal coverage -t l4`) saying, for
each construct of the model, whether it carries it in full, in part or not at all.

## What a reading looks like

Article 33(1) GDPR says the controller shall notify a breach "without undue delay
and, where feasible, not later than 72 hours after having become aware of it". In the
profile the 72 hours is a typed deadline: a conjunct of the obligation's content, with
its parts in OWL-Time, Dublin Core and profile slots, and the words as written in a
Paraphrase. Another part of the file ties it to the words it came from.

<!-- fixture: fixtures/gdpr-art33-1/reading.lrml -->
```xml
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
```

"Without undue delay" is a different kind of thing. It has no number, so it stays a
standard that a person judges, inside a `pf:Judgement` operation that a LegalRuleML
tool cannot evaluate. It is never turned into a boolean or a guessed number of hours:

<!-- fixture: fixtures/gdpr-art33-1/reading.lrml -->
```xml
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
```

The same deadline in panformal's JSON, where each key is named after the profile term
it stands for:

<!-- fixture: fixtures/gdpr-art33-1/expected/json/output.panformal.json -->
```json
"kind": "deadline",
"paraphrase": "not later than 72 hours after having become aware of it",
"duration": {
  "numeric_duration": 72,
  "unit_type": "hour"
},
"comparator": "<=",
"has_beginning": "having become aware of the personal data breach",
"conforms_to": "eu-1182-71",
"qualifier": "where feasible",
```

## The same rule in other languages

In L4 the deadline becomes `WITHIN 72`, the standard a judgement that a person
supplies, and the exception a negated input. Nothing defaults to true or false:

<!-- fixture: fixtures/gdpr-art33-1/expected/l4/output.l4 -->
```
GIVETH A BOOLEAN
DECIDE `art33-1 applies` IF
        `there is a personal data breach`
    AND (NOT `the breach is unlikely to result in a risk to the rights and freedoms of natural persons`)

@ref Article 33(1)
@desc The controller tells the supervisory authority about a personal data breach, within 72 hours where it can, unless the breach is unlikely to put people at risk.
GIVETH A DEONTIC Party Action
`art33-1` MEANS
    IF `art33-1 applies`
    THEN PARTY `controller`
         MUST `notify the personal data breach to the competent supervisory authority`
         PROVIDED `art33-1 is done without undue delay`
         WITHIN 72  -- 72 hours
    ELSE REFUSE "art33-1: its conditions are an open list, so when they fail it says nothing"
```

L4's `WITHIN` is a bare number, so the unit, the event the period runs from and
"where feasible" survive only as comments. The loss report says so, one entry per
place:

<!-- fixture: fixtures/gdpr-art33-1/expected/l4/report.json -->
```json
{
  "construct": "time.has_beginning",
  "where": "statements[0].times[1].has_beginning",
  "detail": "a comment; WITHIN counts from when the rule starts; panformal's own comment gives it back exactly"
},
```

In Lean the reading becomes data on a small kernel with four-valued (Belnap)
logic, so a judgement nobody has made yet evaluates to `neither`, not `false`:

<!-- fixture: fixtures/gdpr-art33-1/expected/lean/output.lean -->
```lean
  conditions := some (
    .and [
      /- Article 33(1): "In the case of a personal data breach" -/
      .fact "there is a personal data breach",
      .not (
        /- Article 33(1): "unless the personal data breach is unlikely to result in a risk to the rights and freedoms of natural persons" -/
        .judgement "the breach is unlikely to result in a risk to the rights and freedoms of natural persons")])
  conditionsClosed := false
```

## Fixtures

The [fixtures](https://github.com/prisonblues/panformal/tree/main/fixtures/) are the examples and the test suite at once: 28
readings of EU and UK law, among them the GDPR, the AI Act, DORA, NIS2, the
Digital Services Act, the Consumer Rights Directive, the Consumer Rights Act 2015,
the Equality Act 2010, the Limitation Act 1980, the Companies Act 2006 and the
Theft Act 1968. Each reading is a profile document, `reading.lrml`. Each quotes its
provisions exactly from the official publisher, and holds the expected output and loss
report of every other writer. A test checks every quote against the published text.

## Use it

As a library, in-process:

```python
from panformal import check_profile, convert, read

lrml = open("fixtures/gdpr-art33-1/reading.lrml").read()
check_profile(lrml)  # [] when the file follows the profile
doc = read(lrml, "legalruleml")  # the reading as dicts, schema- and consistency-checked
result = convert(doc, to="l4")  # validate=False for an already-checked reading
result.text  # the whole document
result.fragments["art33-1"]  # one statement's output, for storing
result.report.to_dict()  # what the target could not carry
```

`convert(doc, to="json")` gives the same reading as JSON, for programs; its schema is
[`src/panformal/model/schema.json`](https://github.com/prisonblues/panformal/blob/main/src/panformal/model/schema.json).

From the command line:

```
panformal --list-formats
panformal validate rules.lrml
panformal check rules.lrml                    # the profile's conformance rules
panformal rules.lrml -t json -o rules.panformal.json
panformal coverage -t l4
panformal rules.lrml -t l4 -o out.l4 --report loss.json
panformal rules.lrml -t lean --accept approx   # read LegalRuleML, write Lean
panformal rules.l4 -t legalruleml --lrml-form compact
```

A conversion that loses something exits 3, and one that only approximates
something (carries it in a weaker form) exits 4. `--accept approx` or
`--accept loss` says what the caller tolerates. Output and report are written
either way.

Every conversion also accounts for each construct occurrence (carried, approximated
or lost) and reads its own output back to check that what it calls carried came
back. If that check fails, panformal has a bug: it exits 5 and names the place.
`--no-verify` skips the reading back, for bulk runs. See
[DECISIONS D25](https://github.com/prisonblues/panformal/blob/main/docs/DECISIONS.md).

For many readings at once, `convert_many(items, targets, workers=N)` (CLI:
`panformal batch INPUT... -t l4 -t lean --workers N`) converts them in a pool of
processes and returns the results in input order; an item that fails is reported in
its own result and the rest go on. A cache (`cache=DirectoryCache(dir)`, CLI
`--cache DIR`) keeps each successful reading and each successful check, keyed on the
input or the model, the formats' versions and panformal's code, so reading the same
input again gives back the same model without reading it, and converting the same
reading again skips the reading back but still checks that the output is byte for byte
the one that was verified. A host that converts batch after batch can keep one pool of
processes with `Converter`. See [DECISIONS D26 and D27](https://github.com/prisonblues/panformal/blob/main/docs/DECISIONS.md).

## Read more

[docs/SCOPE.md](https://github.com/prisonblues/panformal/blob/main/docs/SCOPE.md) says what panformal is and is not.
[docs/SPEC.md](https://github.com/prisonblues/panformal/blob/main/docs/SPEC.md) describes the model, the formats and the
milestones, and [docs/DECISIONS.md](https://github.com/prisonblues/panformal/blob/main/docs/DECISIONS.md) records the choices made
(D14 makes the profile canonical, D15 publishes its JSON).

## Licence

Apache-2.0. The quoted statute text in the fixtures keeps its own terms; see
[fixtures/README.md](https://github.com/prisonblues/panformal/blob/main/fixtures/README.md).

A personal open-source project. It is built only from public standards and public
examples.
