# PanFormal specification

See [DECISIONS.md](DECISIONS.md) for the design history and [PROFILE.md](PROFILE.md) for the normative profile.

## 1. Architecture

```
source text ──reader──▶ model ──writer──▶ target text
                         │
                         └──▶ loss report (JSON), one entry per construct not carried
```

- One reader and/or writer per format, each a self-contained module.
- The model (internal; section 2) is the only thing readers produce and writers
  consume. A writer never looks at the source format.
- Every built-in writer declares a **coverage table**: for each model construct,
  `full`, `partial` (with a note) or `none`. The loss report and the docs are
  generated from these tables.

## 2. The reading: the profile, its JSON and the model

**The canonical form of a reading is a panformal profile document**: an ordinary
LegalRuleML Core 1.0 file, valid against the OASIS schemas in both serializations,
that follows the extra rules in [PROFILE.md](PROFILE.md) (DECISIONS D14). Readings are
stored and exchanged in it; every fixture is one (`fixtures/<name>/reading.lrml`), and
`panformal check FILE` tests a file against the profile's conformance rules.

**The same content is published as JSON, for programs** (format `json`, DECISIONS
D15), as pandoc publishes its document tree beside its text formats. Its schema is
[`src/panformal/model/schema.json`](../src/panformal/model/schema.json), versioned by
the profile version (`profile_version`, currently `0.1`). Section 16 of
PROFILE.md maps the keys. The optional `ruleml` extension has its own
version and preserves foreign structure outside the profile (section 17).

**Inside panformal, readers and writers share that content as plain dicts and lists**
(the model), so the writers for other formats never think in XML. Where the JSON
schema and this page differ, the schema wins.

### 2.1 What a reading holds

- A **primary source** (the act read, its title, version date and language), the
  **roles** the rules bind (with an optional parent role), and defined **terms**.
- **Statements**. A prescriptive statement has a **modality** (obligation,
  prohibition, permission or right), a **bearer** (or none), an optional
  **auxiliary party** it is owed to, an **action** and **object**, a **scope**, an
  **if**-part, a **requirements** formula, **time items** and **relations**. A
  constitutive statement has no modality.
- An **ambiguous statement** holds a **question** and two or more **alternatives**,
  one of them primary, each with an **answer** and a full statement.
- Every statement and every part with a source has a **source**: the act, the
  provision (`ref_id`) and the exact quoted words. Offsets are not stored: they are
  found from the quote, and from its `prefix` when the quote occurs more than once in
  its provision (`panformal.model.locate`).
- A statement may name the **jurisdiction** it extends to (an IRI, such as the
  profile's `pf:extentEW` for "E+W").

### 2.2 Conditions and their meaning

A condition is an And, Or, Xor (exclusive disjunction: exactly one limb holds) or Neg of
atoms. An atom is a **fact** (a supplied fact
decides it), a **judgement** (an open-textured standard, such as "appropriate", that a
person decides; never a free boolean) or a **holds** atom (another statement or
provision decides it). A holds atom may name an **outcome**: how that statement ended
(performed, expired or breached), rather than whether it holds.

Evaluation semantics, where a writer emits executable code, are four-valued (Belnap:
`true`, `false`, `neither`, `both`). `neither` covers missing facts and judgements not
yet made. `both` arises where two norms say opposite things and no relation resolves
them. Writers for targets without these values document their mapping in their
coverage table. Neg is Belnap negation: it swaps true and false and leaves the other
two alone.

A condition evaluates to `false` only where the text says no in its own words ("means",
"only if", "unless", a closed list). Silence, "includes" and an open list give
`neither`. A statement marks this with `closed`: when its if-part is `false`, the
statement is `false`, not `neither`.

"Only if" is usually closed only within a scope: given the scope, the conclusion holds
if and only if the conditions hold, and outside it the statement says nothing. So a
statement may have a **scope**, a condition tree that is always open. The statement
holds when its scope and its if-part both hold. When it is closed, it is `false` only
where the scope is `true` and the if-part `false`; where the scope fails or is unknown it
is `neither`. Without a scope, nothing changes. (PROFILE.md 6.1, DECISIONS D22.)

A constitutive statement may be a **presumption**: what it establishes is treated as so,
not shown to be so. It is rebuttable, conclusive, or unstated where the text does not say,
and a rebuttable one may name the party who must prove the contrary.

### 2.3 Time items

A time item is a **deadline**, **standard**, **period**, **recurring** item,
**from_date** or **until**, with the words as written. It may give a duration (a
number and a unit: hour, day, working day, week, month or year), a comparator, the
event it runs from (and, where it runs from the **latest** or the **earliest** of
several events, each of them), the act that says how it is counted (Regulation 1182/71, or the
Interpretation Act 1978), a qualifier ("where feasible") and a date. A `standard` is a
time word without a number ("without undue delay"): it has no duration, and it is a
judgement. A bound the text does not state outright has no duration and a comment that
says why, rather than a guess.

### 2.4 Relations and alternatives

Overrides and reparations are pairwise, from the statement that holds them to a
target statement of the same document or a rule in another document. A relation the
text states quotes the words that state it; one the reading's author inferred says so.
panformal never infers one itself. A writer that cannot express alternatives writes
the primary one and reports the others as lost.

## 3. Formats

| Format | Read | Write | Notes |
|---|---|---|---|
| PanFormal JSON | yes | yes | Profile model and foreign structure extension |
| LegalRuleML Core 1.0 | yes | yes | Normalized and compact XML, with separate profile and structural checks |
| Lean 4 | kernel data | yes | Generated data on `Panformal.Kernel` |
| L4 | subset | yes | Regulative rules checked with L4 tooling |
| Catala | subset | yes | Literate scope with exceptions |
| s(CASP) | subset | yes | Executable rules and justifications |

Structural interchange preserves constraints without asserting that they can be
executed. The four executable targets refuse documents with a `ruleml` tree.

## 4. The loss report

Written alongside every conversion (`--report out.json`, or to stderr as text):

```json
{
  "from": "legalruleml", "to": "l4", "panformal": "0.2.0",
  "lost": [
    { "construct": "readings", "where": "statements[3]", "detail": "L4 output carries the primary reading only" }
  ],
  "approximated": [
    { "construct": "timing.convention", "where": "statements[0].timing[1]", "detail": "emitted as a comment" }
  ]
}
```

The report also carries `writer_version`, the writer's output version, for hosts
that cache converted output. The construct names are listed in
`src/panformal/constructs.py`. Entries are generated from the writer's coverage
table: `none` gives a lost entry and `partial` an approximated one, one per
occurrence, in document order.

A reader can lose things too: an input may hold a construct the model has no form for.
Each reader logs what it cannot carry as an **import entry**: the construct in the
input format's own terms, its place in the input (a line, and for XML an XPath) and
what was lost or approximated. Import entries go into the same report, first, marked
`"stage": "read"`. A reader that knows which model construct and place an entry falls
on adds them as `model_construct` and `model_where` (DECISIONS D22):

```json
{ "stage": "read", "construct": "lrml:FactualStatement",
  "where": "line 274, /lrml:LegalRuleML[1]/lrml:Statements[1]/lrml:FactualStatement[1]",
  "detail": "a statement of fact; the model holds rules, not facts" }
```

A document that claims the panformal profile is checked against its conformance rules
as it is read, and each broken rule is an import entry. In **strict mode** a reader
refuses its input instead of logging an entry (`--strict`; in the library,
`panformal.read` is strict and `panformal.read_with_imports` is not). See DECISIONS
D21.

The CLI exits 0 when nothing was lost. A lossy conversion exits 3 (lost) or 4
(approximated only) unless the caller passes `--accept`; see DECISIONS D4. The codes
cover the import entries too.

**The steel thread** (DECISIONS D25). Every conversion also keeps a **ledger**: each
construct occurrence in the model goes into exactly one bucket, `carried`, `approximated`
or `lost`, so occurrences = carried + approximated + lost. Then the output is read back
with the target's own reader (for L4, the code without panformal's comments), and every
occurrence marked carried must come back equal, under the strict rule of D22. A format
that also writes re-writes what its reader read: the same text proves the reading. The
report adds, after the keys above:

```json
{
  "stages": {
    "read": { "format": "legalruleml", "import_entries": 0,
              "check": { "done": true, "result": "exact" } },
    "model": { "occurrences": 35 },
    "write": { "format": "l4", "output_version": "8" },
    "verify": { "done": true, "result": "ok", "read_back_entries": 0 }
  },
  "ledger": {
    "occurrences": 35, "carried": 3, "approximated": 32, "lost": 0,
    "read": { "lost": 0, "approximated": 0 },
    "constructs": { "obligation": { "carried": 2, "approximated": 0, "lost": 0 } }
  },
  "critical": []
}
```

An occurrence in two buckets or in none, a writer entry that names no occurrence, and a
carried occurrence that does not come back are **critical**: an internal error, never a
loss. The CLI writes the output and report as usual and exits 5, whatever `--accept`
says; the library raises `SteelThreadBroken` unless the caller passes
`raise_critical=False`. `--no-verify` (`verify=False`) skips the reading back, for bulk
precomputation; the ledger is always kept.

## 5. CLI

```
panformal -f FORMAT -t FORMAT INPUT [-o OUTPUT] [--report FILE] [--accept approx|loss]
          [--strict] [--no-verify] [--cache DIR]
panformal batch INPUT... -t FORMAT [-t FORMAT...] [-f FORMAT] [-o PATTERN] [--report FILE]
          [--workers N] [--cache DIR] [--no-verify] [--accept approx|loss]
panformal --list-formats
panformal validate INPUT            # check the model read from INPUT
panformal coverage -t FORMAT        # print a writer's coverage table
```

`--cache DIR` (also spelt `--verify-cache`, its name before it held readings) keeps
each successful reading of an input and each successful check after writing in DIR,
one file per key. When the same input is read by the same code again, the model, its
import entries and the check at reading come from there (DECISIONS D27); when the same
model is written by the same code again, so does the verdict (D26). The output is still
written and its SHA-256 compared with the cached one; a difference exits 5.

`batch` converts many inputs (files, or directories of files with a readable
extension) to every `-t` target, in `--workers` processes (default: one per CPU). Each
output goes to `-o PATTERN` (default `panformal-out/{name}/{target}{ext}`; `{name}` is
the input's name without its format's extension, `{parent}` its directory's name),
and two outputs may not share a path. The report (`--report FILE`, default stdout) is
JSON lines: one per input and target (`input`, `target`, `exit`, then `output` and
`report`, or `error`), then `{"summary": {"items", "conversions", "critical",
"errors", "exit"}}`. An input that fails is reported and the others go on. The exit
code is the worst of the batch: 5, then 1, then 3, then 4, then 0.

## 6. Testing

- **Fixtures:** small, hand-made, from public statute text, each with the provision
  text, a reading (a profile document, `reading.lrml`) and expected outputs per writer.
  Start with three that between them use every construct: GDPR Article 33(1) (a deadline from an event, a judgement
  standard, an exception); GDPR Article 34(3) (a "shall not" working as a permission,
  an override across paragraphs); and one rule with a party hierarchy and a cross-act
  term.
- **Round trips:** reading → format → reading must be identical for every construct the
  format marks `full`. For the profile and `json` that is every construct.
- **Schema validation:** every LegalRuleML output validates against the OASIS schema;
  every Lean output compiles; every L4 output passes L4's own checker.
- **Loss reports are pinned:** a conversion's expected losses are part of its fixture.

## 7. Milestones

- **M0:** the IR JSON Schema, a validator, the CLI skeleton, the loss-report format,
  and three fixtures.
- **M1:** LegalRuleML reader and writer, round-tripping the fixtures and validating
  against the OASIS schema.
- **M2:** the Lean 4 writer and `Panformal.Kernel`, with the fixtures compiling.
- **M3:** the L4 writer, checked by L4's tools.
- **M4:** an L4 reader. Done, with Catala and s(CASP) writers ahead of plan.
- Later milestones added Lean, Catala and s(CASP) readers, batch conversion,
  caching, structural interchange and optional Rust acceleration.

## 8. Technology

The Python API and CLI require Python 3.12 or later. XML handling uses
`lxml`, and the reference schema validator uses `jsonschema`. The optional
[Rust library](RUST.md) implements validation, all seven built-in writers
and generated Lean and JSON verification. Python supplies the general
readers, diagnostics, ledger, plugins and foreign interchange. Both builds
use the same model and run against the same fixtures.

## 9. Open questions

- Which LegalRuleML profile and serialisation to target first, and how to map
  `Override` priorities that are partial orders.
- How much of L4's current syntax is stable enough to target. Check with the L4 project.
- Whether readings should adopt LegalRuleML's metamodel names outright, to make the
  mapping trivial, or keep plainer names. Answered by D13 and D14: a reading is a
  LegalRuleML profile document.
- How to represent a rule that refers to another document's rule (cross-act
  references) without importing that document. M0 uses a URI as the reference.
- Raised by the first fixture batch and not yet in the profile. Each fixture that meets
  one puts the words in `text` and notes the gap in its `source.md`:
  - a time limit inside a condition ("at least two weeks before departure");
  - alternative time limits ("whichever 30-day period applies");
  - rules that compute a value. *Answered in part by D32:* a period that runs from the
    later or earlier of several events names each of them;
  - an override of part of a statement, not the whole of it;
  - a cross-act term whose meaning depends on the legal order (the UK's retained
    CRR against the EU's CRR), or on the version of the other act;
  - who a directive's norm is addressed to. "Member States shall ensure that
    entities do X" binds the Member State, and the entity's duty arises only in
    national law. Fixtures now split it into a Member State obligation and the
    entity's statement;
  - an exception ("unless") whose words make the statement false, not merely
    inapplicable, while the trigger stays open. *Answered by D22:* the trigger is
    the statement's scope, which is always open, and the exception is in its closed
    conditions;
  - a burden of proof. *Answered in part by D33:* a presumption says whether it can be
    rebutted and by whom. A burden that no presumption shifts is still only words;
  - conditions on a party hierarchy link, a reparation for a duty outside any legal text,
    and a list of minimum content ("at least the
    following").
