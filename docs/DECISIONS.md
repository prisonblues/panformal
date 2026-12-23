# panformal: decisions

Answers to the "decide" items in [SPEC.md](SPEC.md). A later change gets a new
section that replaces the old one. The old section is not edited.

Status: **decided** (11 December 2026, after review with the maintainer).

## D1. Technology (superseded in part by D13)

Python, supporting **3.12 and later**, managed with `uv`. `ruff` for lint and format, `pytest` for tests,
`jsonschema` for the IR, `lxml` for XML and schema validation (it does both RELAX NG
and XSD). The CLI uses the standard library's `argparse`.

**Library first, CLI second.** panformal is an importable Python package with a
small public API. Other Python programs depend on it like any other package and
call it in-process:

```python
from panformal import convert, validate

result = convert(ir_document, to="legalruleml")  # result.text, result.report
```

The CLI is a thin wrapper over the same functions. The public API is the functions
exported from `panformal/__init__.py`, and the IR JSON Schema is the data contract.
Anything else is internal. A program in another language uses the CLI, or reads and
writes the IR as JSON.

**Built to be precomputed.** panformal is meant to run when a document is stored,
not when a page is served. A host program converts once, stores the output, and
serves the stored copy. A throwaway benchmark (11 December 2026) used a synthetic IR
of 5,000 statements, about 13 MB of JSON, and took 1.5 s to validate and 0.4 s to
write. That is fine for a background job, but too slow for a page request. Its
contract is therefore:

- **Deterministic output.** The same IR and the same panformal version produce
  byte-identical output and an identical loss report. No timestamps, no dict-order
  or set-order dependence. A test converts each fixture twice and compares the
  bytes.
- **A version to key caches on.** Each writer has an output version that changes
  whenever its output for some input would change. A host includes it in its cache
  key and reconverts when it moves.
- **One pass per document.** Converting a document reads it once. Work per
  statement never re-scans the whole document, so cost grows linearly with the
  document's size.
- **Per-statement output.** Besides the whole-document text, a conversion returns
  each statement's rendered fragment keyed by statement id, so a host can store and
  serve one provision without re-slicing the whole output.
- **Cheap to import, safe under threads.** No work at import beyond loading the
  schema, and no mutable module state.
- **`validate=False`** skips schema validation for IR the host validated when it
  stored it. Validation is the slowest step.

Layout: a `src/panformal/` package with one module per format under
`src/panformal/formats/`. Each module declares a coverage table and a reader and/or
writer. A small registry lists them for `--list-formats`. The schema lives at
`schema/panformal-ir.schema.json`, and the package loads it at run time.

Why 3.12: the first host program to import panformal runs 3.12, and supporting it
costs only a few 3.13 typing conveniences. CI tests 3.12 and 3.13.

Why Python: the work is mostly tree-to-text transformation, so speed is not the hard part.
`lxml` gives OASIS schema validation in one dependency. Python also keeps the
project easy to read for legal-informatics people, who rarely write Rust. A Rust
port stays possible later because the IR is the contract between readers and
writers, not the code.

## D2. Licence

Apache-2.0 for the code and the schema.

Fixtures quote statute text that keeps its own licence: EU legislation under the
EUR-Lex reuse terms (Commission Decision 2011/833/EU), and UK legislation under the
Open Government Licence v3.0. Each fixture records its source URL and licence, and a
`fixtures/README.md` states that the code licence does not cover the quoted text.

Why: Apache-2.0 includes a patent grant, which matters in a field where rule
representation has been patented. It is also compatible with the licences of the
projects panformal writes for.

## D3. LegalRuleML profile (superseded in part by D13, D14)

Target **LegalRuleML Core 1.0** (OASIS Standard, 30 August 2021), namespace
`http://docs.oasis-open.org/legalruleml/ns/v1.0/`.

- **Write either serialisation, normalized by default.** The normalized form is
  fully striped: node elements alternate with edge elements. `--lrml-form compact`
  (`form="compact"` in the API) emits the compact form instead. Each output is
  validated against the matching OASIS schema (`lrml-normal` or `lrml-compact`), and
  the fixtures pin both.
- **Read both forms.** A compact input is normalised before it is read. OASIS
  publishes a normaliser XSLT, which we try first. If it does not run under `lxml`'s
  XSLT 1.0 engine, we write our own small normalising step.
- **Overrides map pairwise.** `lrml:Override over="…" under="…"` relates one rule to
  one other rule. The IR's `relations` entry of type `overrides` is also pairwise, so
  a partial order is just a set of pairs. panformal does not compute the transitive
  closure or check the pairs for consistency. If the pairs form a cycle, it reports a
  conflict and does not choose a winner (SCOPE principle 5).
- **IR names stay plain.** The IR does not adopt LegalRuleML metamodel names. A
  mapping table in the LegalRuleML module's docs links the two.

Why: the normalized form is explicit, so it is easier to generate correctly and to
check in tests, which makes it the right default. The compact form is easier for a
person to read, so it is offered on request. Plain IR names keep the IR neutral between formats, because L4 and
Lean writers should not have to think in LegalRuleML terms.

To confirm in M1: whether the specification names either form as canonical for
interchange. I have read the specification's structure and schema list (Sections
3.3, 3.7, 4.2.1, 5.5, 5.7, 5.18) but not every section.

## D4. Exit codes (amended by D25)

Loss is never quiet: a lossy conversion exits non-zero unless the caller says it
accepts that loss.

| Code | Meaning |
|---|---|
| 0 | Converted. Nothing was lost or approximated, or everything that was is accepted with `--accept` |
| 1 | Error: bad input, a schema validation failure, or an I/O failure |
| 2 | Usage error (the `argparse` default) |
| 3 | Something was **lost**: a construct the target could not carry at all |
| 4 | Something was **approximated** (carried in a weaker form, such as a comment), and nothing was lost |

When both happen, the exit code is 3.

`--accept approx` lets approximations exit 0. `--accept loss` lets everything exit 0,
and it implies `approx`. The flag can be repeated. In the library, `convert()` never
raises an error for loss. The caller reads `result.report`, and
`result.exit_code(accept=...)` gives the same answer as the CLI.

Output and the report are always written, whatever the exit code, so a caller can
inspect what was produced.

Why: loss is the thing panformal exists to make visible (SCOPE principle 2), so it
should not depend on the caller remembering a flag. Separate codes let a script
tell "dropped something" apart from "carried everything, some of it weakly". A
script can then accept time conventions rendered as comments in L4 or Lean and
still fail on a dropped alternative reading.

## D5. Examples: one set for the README and the tests (superseded in part by D13)

Every example lives once, under `fixtures/<name>/`:

```
fixtures/gdpr-art33-1/
  source.md          provision text quoted exactly, with URL, date and licence
  reading.ir.json    the IR reading
  expected/          one output per writer, plus its pinned loss report
```

- The tests run every fixture through every writer and compare the result with
  `expected/`. Expected outputs are refreshed with `pytest --update-fixtures` and
  reviewed in the diff.
- The README's examples are taken from fixtures, never typed by hand. A test checks
  that each README code block matches the fixture file it names, so the README
  cannot drift from what the tool does.
- **A broad first set: 12 or more fixtures from EU and UK law.** It includes the three
  from SPEC section 6. Each IR construct appears in at least two fixtures, from more
  than one act and, where possible, both jurisdictions. A table in
  `fixtures/README.md` shows which fixtures cover which construct.
- **Sources:** EU legislation from EUR-Lex (Commission Decision 2011/833/EU), and UK
  legislation from legislation.gov.uk (Open Government Licence v3.0). Other
  jurisdictions need a new decision on their reuse terms.
- **Statute text is quoted exactly.** It is fetched from the official publisher, with
  the URL, the version or date and the licence recorded in `source.md`, and never
  written from memory. A test re-checks each quote against a stored copy of the
  publisher's text.
- **Readings are written for panformal from the public text only.** A reading may be
  drafted by any contributor, including an agent, provided it is written fresh from
  the public text. No reading may come from any product's, employer's or client's
  data, schemas or prompts. Each `source.md` records who authored the reading and
  that it was written for panformal.

Why: examples that are tested stay correct. A broad set from the start shows readers
of the README that the IR handles more than one act's shape, and it catches
constructs that only look covered.

## D6. Schema location (amends D1) (superseded in part by D13)

The schema lives inside the package, at
`src/panformal/schema/panformal-ir.schema.json`, not in a top-level `schema/`
folder. It is published at the same path in the repository.

Why: an installed package must carry its schema, and one copy cannot drift from
another. (Decided during M0, 11 December 2026.)

## D7. LegalRuleML reader and writers (M1) (superseded in part by D13, D14)

Built from the OASIS LegalRuleML Core 1.0 package (OASIS Standard, 30 August 2021): the
specification, its XSD schemas, its XSLTs and its examples. The module is
`src/panformal/formats/legalruleml/`.

**Is either serialization canonical? No.** Section 5.3 requires "two equivalent
XML-based concrete serializations", section 5.7 calls both "normative", and section 7
lets a file conform as a Basic, Compact or Normalized file. Neither is named the one for
interchange. The specification says only that the normalized form maximises
correspondence with the RDF abstract syntax (5.4, objective 1), which supports D3's
choice of it as the default.

**Two format names, not a writer option.** `legalruleml` writes the normalized form and
`legalruleml-compact` the compact one; both read either form. `convert()` has no way to
pass options to a writer, so a second name is the simplest change that needs no new API.
The CLI's `--lrml-form compact` maps `-t legalruleml` to `legalruleml-compact`. The two
share one coverage table and one output version.

**Compact from normalized, not the reverse.** D3 planned to normalise compact input with
the OASIS normaliser XSLT. That XSLT is version 2.0 and imports modules from ruleml.org,
so it runs under neither lxml (XSLT 1.0) nor without a network. Section 3.8 defines the
compact form as the normalized form with the tags of skippable edges deleted, so the
writer builds the normalized tree and deletes those tags for the compact form, and the
reader deletes them from any input and reads one form. The rule for which edges are
skippable is copied from the OASIS compactifier XSLT. A test checks that this turns each
OASIS normalized example into its compact twin.

**Validation.** Both outputs of every fixture validate against the OASIS XSDs, vendored
under `tests/schemas/legalruleml/` with their notices. The RELAX NG schemas are
normative too, but they are published only in the compact syntax (`.rnc`), which lxml
cannot load without Java's trang. Section 5.19 lists where the two schema languages
differ (`xsi:` attributes, `xml:id`, attributes on Leaf/Branch edges, the root element);
panformal writes none of those.

**Layout.** The header holds the LegalSources (the document's source first), Times and
TemporalCharacteristics, and the Roles. Each IR statement then has its own Associations, Context and Statements
collection, and each ambiguous statement an Alternatives. A statement's fragment is
those elements. Keys come from IR ids with a two-letter prefix per kind (`st-`, `pa-`,
`ls-`, ...), and parts of a statement are keyed `<kind>-<path>-<statement id>`, where
the path never holds a hyphen, so no two keys can collide. RuleML keys take the leading
colon the OASIS examples use.

**The panformal extension.** What LegalRuleML cannot say is written as `pf:` elements
(namespace `https://w3id.org/panformal/ns/legalruleml/0.1`) inside `lrml:Comment`, on the
element it belongs to. Section 5.14 lets a Comment hold any XML and gives it no
meaning, so the output still validates, other tools ignore it, and panformal reads it
back. Everything carried only this way is `partial`. A test strips every such comment
and checks that each `full` construct still reads back exactly, so `full` means
"carried by LegalRuleML itself". A second test checks that, with the comments, the IR
reads back whole.

| IR construct | LegalRuleML | Level |
|---|---|---|
| source | `lrml:LegalSource` (id); title, version, language in comment | partial |
| parties | `lrml:Role` keyed `pa-<id>`; label in comment | partial |
| parties.hierarchy, parties.definition | comment (`hasType` needs an absolute IRI, which a local party has not got) | partial |
| terms, terms.external_definition | comment (LegalRuleML has no defined-term element) | partial |
| kind.obligation, prohibition, permission, right | `PrescriptiveStatement` with `lrml:Obligation`, `Prohibition`, `Permission`, `Right` in the rule's `then` | full |
| kind.constitutive | `ConstitutiveStatement`, plain atom in `then` | full |
| statement.as_drafted | comment | partial |
| statement.bearer, counterparty | `ruleml:slot` with `lrml:Bearer` or `lrml:AuxiliaryParty` keyref to the Role; for a constitutive statement (no deontic to hang a Bearer on, and the schema refuses one in an atom slot) a RuleML slot keyed `bearer` or `counterparty` | full |
| statement.no_bearer | no Bearer slot | full |
| action, statement.object | `ruleml:Atom`: `Rel` is the action, one `Ind` argument the object | full |
| conditions (and, or) | `ruleml:if` with `And`, `Or` | full |
| conditions.not | `ruleml:Neg` (see below) | full |
| conditions.fact | `ruleml:Atom`, the words in `Rel` | full |
| conditions.judgement, conditions.reference | an ordinary atom; the mark and the ref in comment | partial |
| conditions.closed | comment (a `ruleml:Rule` is an implication, not an equivalence) | partial |
| requirements | `ruleml:And` of the action atom and the requirement tree, inside the deontic | full |
| timing.deadline, standard, period, recurring, bound, runs_from, convention, qualifier | comment | partial |
| timing.from_date, until | comment; a dated one is also a `TemporalCharacteristic` (`Applicable`, `Starts` or `Ends`) on a `ruleml:Time` | partial |
| timing.date | as above for from_date and until; a deadline's date in comment | partial |
| relations.overrides | `lrml:Override over="#st-<this>" under="#st-<target>"`, pairwise (D3), one per reading of an ambiguous target; an external target in comment only | partial |
| relations.reparation | `lrml:Reparation` with `appliesPenalty` on this statement and `toPrescriptiveStatement` on the target, one per reading of an ambiguous target; an external target in comment only | partial |
| relations.inferred | placement: `hasQualification` for inferred, an Override or Reparation statement for stated | partial |
| readings | `lrml:Alternatives` over one statement per reading; primary, question and answer in comment | partial |
| provenance (source) | an `lrml:Association` from the LegalSource to each keyed part | (not a construct) |
| provenance.quote, offsets | comment | partial |
| labels | comment | partial |

Choices behind the table:

- **Negation is `ruleml:Neg`, not `ruleml:Naf`.** The IR's `not` is Belnap negation: it
  swaps true and false and leaves `neither` and `both` alone. `Neg` is strong
  (classical) negation, which does the same with an unknown: not-unknown stays unknown.
  `Naf`, negation as failure, makes anything not proved true, so a judgement nobody has
  made yet would count as "not met". That is the guessed judgement SCOPE forbids. The
  schema also refuses `Naf` inside deontic formulas. For the same reason the reader
  does not read another tool's `Naf` as `not` (see below).
- **Time.** Section 4.3.5 models only the life of a norm (in force, efficacious,
  applicable) and says outright that it does not model the time inside a provision,
  such as when a person must act. So deadlines, standards and periods have no
  LegalRuleML form. A from_date or until with a date is mapped to `Applicable` with
  `Starts` or `Ends`, which is the nearest honest reading; its words stay in the
  comment.
- **Reparation is partial.** In LegalRuleML a Reparation links a PenaltyStatement to a
  PrescriptiveStatement. The IR's reparation statement keeps its own conditions and
  parties, which a PenaltyStatement cannot hold, so panformal points `appliesPenalty` at
  the prescriptive statement. That validates but stretches the element's meaning.
- **Inferred against stated.** The OASIS section 29 example puts implicit Overrides and
  Reparations in `hasQualification` and explicit ones in their own statements, with a
  comment saying so. panformal follows that, but the specification does not require it,
  so the basis is `partial`.
- **A relation to an ambiguous statement.** `@over` and `@under` are "the Legal Rule
  with higher (lower) priority", and an `lrml:Alternatives` is not a Legal Rule. So a
  relation whose target is ambiguous is written once per reading, each element naming
  that reading's statement, and keyed `re-<j>.<k>-<owner>` (k the reading's position).
  The reader turns a group of elements with one `j` back into one relation when their
  targets are exactly the members of one Alternatives, in order; anything else stays
  as written, so a relation to one reading's statement stays on that reading. Every
  keyref and every `@over` and `@under` in the output names a key in the same document,
  and a test checks that for every fixture in both forms.
- **A relation to a statement in another document is carried in comment only.** The
  XSD types `@under`, `@over` and `@keyref` as same-document references (`#NCName`),
  and pointing `@under` at an `lrml:Source` would say the source document is the rule
  of lower priority, which it is not. So such a relation has no Override or Reparation
  element: it is a `pf:relation` (with its position, type, target, basis and
  provenance) in the statement's comment, and a LegalRuleML tool does not see it. That
  makes `relations.overrides` `partial`: every override inside the document is carried
  exactly by `lrml:Override`, but the coverage table is per construct, not per
  occurrence. A separate construct for an external target would let the table say so.
- **Two relations with the same type and target** (one inferred, one stated, say) are
  two elements with their own keys, and both read back.
- **Override cycles** are written as they are, pair by pair (D3).
- **Strength** is not written: the IR does not say whether a rule is strict or
  defeasible, and panformal does not guess.

**Reading LegalRuleML that panformal did not write.** The reader handles the OASIS
examples 1 to 7, 9b and 11 in both serializations, and three are pinned as tests
(section 29, the alternatives example 9b, and the maternity alternatives example 11).
An Override may name the `ruleml:Rule` inside a statement rather than the statement,
as example 12 does. Example 12 is still refused, because one of its Overrides names
`#rule2-tblock3`, a key that appears nowhere in the file, and the reader does not
invent a target. Examples 8 to 10 are refused for the reasons below.
It fills the IR's required fields as follows:

- The source is the first LegalSource with a `sameAs`, else `xml:base`; with neither the
  reader refuses the document.
- A statement's id is its key (without panformal's `st-`); its provenance source is the
  LegalSource associated with it, else the document's.
- An atom's words are `rel(arg, ...)` from its `Rel` and arguments. Every atom is a fact,
  because LegalRuleML cannot mark a judgement.
- A `SuborderList` of deontics becomes one statement each (`id`, `id.2`, ...), each a
  reparation of the one before, as section 4.2.3.2 defines it; a PenaltyStatement is a
  statement with no conditions, and a Reparation adds a reparation relation to it.
  Relations read without a quote are `inferred`, because the IR needs a quote for
  `text`.
- An `lrml:Alternatives` becomes an ambiguous statement. The first alternative is the
  primary reading, and the question and answers name the alternatives, since LegalRuleML
  has neither.
- A bare `@keyref` on a RuleML node or deontic stands for a copy of what it names
  (5.12). A keyref with content (a merger of two constructs) is not resolved, so
  examples 9 and 10, whose rules are mergers with no `then` part, are refused.
  Examples 8, 8b and 8c are refused because they name no source.
- Parties are taken from Bearer and AuxiliaryParty slots: the keyref, or the end of the
  IRI, or the slot filler's words.
- `ruleml:Naf` becomes a fact atom whose words are the rendered formula, such as
  `Naf(proved)`, not an IR `not`. Negation as failure of an unknown is true, while IR
  `not` of `neither` stays `neither`, so reading it as `not` would change what the rule
  means without saying so, and a reader cannot return a loss report. As a fact, whether
  the inner formula has been established is supplied, as any fact is; its inner
  structure is lost. `ruleml:Neg` is read as `not`.
- An Override or Reparation whose target names neither a statement nor a Source is
  refused. One that names a Source becomes an external target (the Source's `sameAs`).
- The OASIS section 29 example states one Override in two forms side by side (implicit
  in `hasQualification`, explicit in an OverrideStatement). So a relation from an
  element panformal did not key (`re-...`) is dropped if it repeats the owner, type and
  target of one already read. panformal's own elements are never dropped.
- A leaf (`Rel`, `Ind`, `Data`, ...) keeps its text exactly, even if it is only
  whitespace; the end of its `@iri` is used only when it has no text.
- Comments in the XML, Paraphrases, Strengths, Authorities and Jurisdictions are ignored.

(Decided during M1, 11 December 2026.)

## D8. Lean 4 writer and Panformal.Kernel (M2) (superseded in part by D13, D20)

**Lean version.** Lean **4.29.1**, pinned in `lean/lean-toolchain`. The kernel uses
only Lean's core library, with no Mathlib, so it builds in about five seconds and a
generated file checks in about a second. `lean/README.md` says how to get Lean with
elan or Nix. The tests compile every fixture's output when `lake` is on PATH and skip
with a reason when it is not.

**Kernel design.** `lean/Panformal/Kernel.lean` holds the types a reading needs and
one evaluation function. A generated file is data: one definition per party, term and
statement, and a `document` that lists them. Timing items and relations are kept
exactly as data (a bound is an exact decimal, a convention is a named constant), but
the kernel does not compute deadlines and does not resolve overrides. Doing either
would mean choosing a meaning the reading does not state. Quotes and provenance go in
comments, so the Lean coverage table marks them `partial`.

**Belnap mapping.** `Belnap` has four values. Each is a pair (told true, told false):
`true` is (yes, no), `false` is (no, yes), `neither` is (no, no) and `both` is (yes,
yes). `not` swaps the pair. `and` and `or` are the meet and join of the truth order,
and `join` is the join of the knowledge order, with `neither` as its identity. The
kernel proves De Morgan, double negation and a few identities by `decide` over all
four values.

**Judgements.** A judgement is an input a person supplies, keyed by the condition's
words. `Inputs` holds three separate assignments, for facts, judgements and
references, and each returns `neither` for anything not supplied. Nothing defaults a
judgement to `true` or `false`, and a fact can never fill a judgement's slot. A
reference atom keeps its target, and its value is supplied as an input. The kernel
does not evaluate the provision it names.

**Closed and open conditions.** `Statement.applies` gives `true` when a statement has
no conditions. With `conditions_closed`, the conditions decide it both ways, so failed
conditions give `false`. Open conditions are sufficient only. `applies` keeps their
evidence for the statement and drops the evidence against, so failed open conditions
give `neither` and `both` gives `true`. The kernel proves that a statement with open
conditions never evaluates to `false`.

**Readings.** Every reading of an ambiguous statement becomes its own `Statement`
definition, named from the reading statement's id. An `Ambiguous` definition then
lists the readings with their question, answer and primary flag. No reading is lost,
so the coverage table marks `readings` as `full`. `Norm.applies` evaluates the
primary reading. A caller who wants another reading evaluates that definition.

**Names.** Each IR id becomes a Lean name: every character other than a letter, digit
or underscore becomes `_`. A name that is a Lean keyword, or a name the kernel uses,
gets a trailing `_`. A clash gets `_2`, `_3` and so on, in document order. Parties,
terms and statements have separate id spaces in the IR, so names are looked up by
(list, id). The namespace comes from the source id: the path of a URL without its
host, so the GDPR's ELI gives `Eli_reg_2016_679_oj`. String literals escape quotes,
backslashes and control characters. They also escape every space other than a plain
space, such as the no-break spaces in the Official Journal, as `\uXXXX`, so that no
invisible character hides in the output.

Why: a model on a small kernel keeps generated files short and readable, and the
kernel is where the semantics live, so it can be reviewed once. Keeping timing and
relations as data, rather than computing with them, stops the Lean output from
claiming more than the reading says. (Decided during M2, 11 December 2026.)

## D9. L4 writer (M3) (superseded in part by D13, D20)

**Which L4.** The current L4 is the language in
[legalese/l4-ide](https://github.com/legalese/l4-ide) (Apache-2.0; it began at SMU's
Centre for Computational Law as smucclaw/l4-ide, sometimes called "jl4"), documented at
<https://legalese.com/l4>. The writer targets the release `l4-ide-build-114` (9 December
2026, CLI version `1.6.114`). It does not target the older spreadsheet-based "natural4" in
smucclaw/dsl.

**How it is checked.** `l4 check --json FILE` typechecks a file. The release ships `l4`
inside its VS Code extension (`l4-vscode-linux-x64-*.vsix`, under `extension/bin/`). The
tests run it on every fixture's output and on a made-up document that uses every
construct, and they fail on any error or warning, not only on errors. More tests use
`l4 run` with `#ASSERT` and `#EVAL` to show that the generated condition layout,
overrides and override cycles mean what the IR means. The tests find the tool through `PANFORMAL_L4` or
`l4` on PATH, and are skipped with that reason when it is missing.

**Mapping.**

| IR | L4 |
|---|---|
| parties | `DECLARE Party IS ONE OF`, one constructor per label; the IR id in a comment |
| parent | `` `kind of` `` : Party → MAYBE Party |
| obligation, prohibition, permission | `PARTY … MUST` / `SHANT` / `MAY`, a `DEONTIC Party Action` rule named by the statement id |
| right | `MAY`, with a comment (L4 has no rights) |
| constitutive | ``DECIDE `id` IF …``, with the wording as `@nlg` |
| action (+ object) | a constructor of `DECLARE Action IS ONE OF` |
| condition atom | an `ASSUME … IS A BOOLEAN` input, `@desc` fact, judgement or reference |
| conditions | `` `id applies` ``; the rule is `IF … THEN rule ELSE …` |
| closed / open conditions | `ELSE FULFILLED` / `ELSE REFUSE "…"` (no answer, rather than a guess) |
| requirements, time standard | a `PROVIDED` guard on the action; on a constitutive rule, ANDed into the `DECIDE` |
| deadline with an upper bound | `WITHIN n`, the unit in a comment |
| overrides | `` NOT `overrider applies` AND … `` first in the overridden rule's `applies`; the rule tests the overrider first and gives `FULFILLED` (or `FALSE`) |
| overrides in a cycle | no override; the rule refuses (`REFUSE "conflict: …"`) when it and a rule in the cycle that overrides it both apply |
| reparation between regulative rules | `LEST` on the breached rule (`RAND` for several) |
| provenance, timing details, labels, terms, readings | comments, and `@ref` for the provision |

Judgements are never defaults. An `ASSUME` has no value, and evaluating a rule that needs
one stops with "I needed to know the value of …": that is Belnap `neither`. L4 is
two-valued, so `both` has no form. `WITHIN` is a bare number on one timeline and counts
from when the rule starts. So units, `runs_from`, conventions and lower bounds stay in
comments, and the coverage table marks them partial.

**Evaluation order (output version 2).** L4 evaluates `AND` and `OR` from the left and
stops at the first input nobody supplied, even when a later operand would decide the
answer. So `<unsupplied> OR TRUE` gives no answer where Belnap gives true, and the
coverage table marks `conditions` partial. Overrides go first for this reason. Output
version 1 wrote `conditions UNLESS overrider`, which got stuck on the conditions before it
looked at the override, and it sent an overridden rule with open conditions to its
`ELSE REFUSE` branch: no answer where the text gives a definite no (GDPR Article 34(3)
says the communication "shall not be required"). Version 2 writes the override first in
`applies`, and the rule reads `IF overrider THEN FULFILLED ELSE IF applies THEN … ELSE
REFUSE`. A constitutive rule gives `FALSE` in the same place.

**Override cycles.** The IR allows rules that override each other in a cycle; validation
only warns. As exceptions they would make L4 loop forever. The writer finds cycles
(strongly connected groups of overrides) and writes no exception for an override inside
one. The overridden rule refuses with "conflict: …" when it and its overrider both apply:
Belnap `both`, which L4 cannot hold as a value. In a cycle of three or more this is
coarser than the text may be.

**Other limits.** A `LEST` must name a regulative rule, so a constitutive statement that
repairs a rule is a comment. A relation to a reading the writer does not carry (any
reading but the primary one) is a comment, not an exception on the primary reading.
`TRUE` and `FALSE` are reserved names, because a quoted identifier with either name is
ambiguous with L4's constants; a condition with that text is named `TRUE (2)`. Names are
the IR text made one line, with backquotes made `'`, and a clash adds a number, so the
exact text survives only in a provenance comment, where there is one; the coverage
table marks atoms partial.

**How stable the syntax is (SPEC section 9).** I read one release's docs, not its
history. The writer uses only forms that the language reference documents and the
tutorials use: `DECLARE`, `ASSUME`, `DECIDE … IF`, `MEANS`, `PARTY …
MUST/MAY/SHANT … WITHIN … LEST`, `IF … THEN … ELSE`, `REFUSE`, `@desc`, `@nlg`, `@ref` and `§`. It
avoids `HENCE`, `#TRACE`, `@export` and the libraries. The project releases every few days, and the linter keeps growing (for example
`and-or-same-indentation`, which shaped the one-line layout of nested groups). So the
writer pins a release, its output version is bumped when the output changes, and the
checker test catches drift on upgrade. I did not ask the L4 project directly.

**An L4 reader (M4).** Feasible for L4 that this writer produced, and for hand-written L4
that keeps to the same subset. It should use L4's own parser, not a Python copy of it,
but neither output I tried is a ready interchange format: `l4 ast` prints the parsed tree
as Haskell values, not JSON, and `l4 render --format json` is a document for reading,
not a syntax tree. M4 would either parse `l4 ast` output or ask the L4 project for a JSON
AST. General L4 is a typed functional language with
records, functions over values and `HENCE` chains, much of which has no IR form. A reader
would have to refuse it or report it as lost. Start with a round trip of this writer's
output, reading the comments back only for the partial constructs.

(Decided during M3, 11 December 2026.)

## D10. Catala writer (superseded in part by D13, D20)

**Which Catala.** Catala **1.3.2** (16 November 2026), the English dialect (`.catala_en`),
from github.com/CatalaLang/catala (Apache-2.0). The sources read were the syntax cheat
sheet at the 1.3.2 tag and the chapters of the Catala book on literate files, types,
scopes, definitions and exceptions, expressions and the command line.

**Getting the compiler.** Catala publishes no Linux binaries for its releases (only a
nightly `.deb` and a Windows installer), and nixpkgs has no `catala` package. The
repository's own flake at 1.3.2 does not build: its locked opam-repository lacks
`cmdliner >= 2.0.0`, and with a current one opam-nix fails on a missing `ocaml-config`.
So the compiler comes from opam, the way the book installs it: an OCaml 4.14 switch and
`opam install catala.1.3.2`. opam checks the release archive against the sha512 in
opam-repository. On NixOS this needs OCaml, a C compiler, pkg-config and gmp from Nix,
`PKG_CONFIG_PATH` and `C_INCLUDE_PATH` pointing at gmp, and `--assume-depexts`. The CI
job `catala` uses `ocaml/setup-ocaml` and the same `opam install`. The tests find the
compiler through `PANFORMAL_CATALA` or `catala` on PATH, and skip with that reason
when it is missing; CI sets `PANFORMAL_NO_SKIP`.

**How it is checked.** `catala typecheck --no-stdlib FILE` on every fixture's output, on
a made-up document that uses every construct and on an empty document. A test fails on
any warning as well as on an error: Catala warns about a type or constructor nothing
uses. The generated code uses no standard library, so `--no-stdlib` avoids setting up a
clerk project. More tests append a `Test` scope that calls `Reading` with chosen answers
and run it with `catala interpret`. They check GDPR Article 34(1) and (3) (an override,
open conditions and unmade judgements), closed and open conditions, a statement with
two overriders, override cycles of two, three and four statements, and a cycle whose
member is defeated from outside it. Another test makes every word Catala reserves a
statement id and a condition, and typechecks the result.

**Mapping.**

| IR | Catala |
|---|---|
| document | a literate Markdown file; one scope, `Reading` |
| statement | a section: a heading with the provision and id, the law text, then a code block |
| condition atom | `input <name> content Answer`; its exact words and quotes in `##` doc comments |
| and, or, not | `all_of`, `any_of`, `negation`: Belnap's operators over `Answer`, declared in the file |
| conditions | `internal <statement>_conditions content Answer` |
| any statement | `output <statement> content Answer`: whether it holds |
| no conditions | `definition s equals Yes` |
| closed conditions | `definition s equals s_conditions`, so failed conditions give No |
| open conditions | `label s_open definition s equals Unknown`, and an exception that gives Yes when the conditions are Yes |
| requirements, time standard on a duty | `output <statement>_requirements content Answer` |
| overrides | exceptions to the overridden statement (below) |
| bearer, counterparty | `output <statement>_bearer content Party`; parties are an enumeration, `kind_of` gives the parent |
| exact time bound | a `duration` output (`14 day`; a week is 7 days) |
| date | a `date` output (`\|2025-01-17\|`) |
| readings | an output per reading; the statement equals the primary one |
| quotes | the statement's quote is the law text; others are JSON strings in comments |
| kind, action, object, as drafted, other timing, reparation, labels, terms, offsets | comments |

**The Belnap question.** Catala's booleans have two values, and its `condition`
variables default to false, which would guess every judgement nobody has made. So the
writer does not use booleans for the reading at all. Every input and every statement is
an `Answer`: `Yes`, `No` or `Unknown`, and `Unknown` is Belnap `neither`. An input has
no default: the caller must pass each answer, and passing `Unknown` is how they say a
judgement is not made. The operators are Kleene's strong ones, so `any_of of [Unknown;
Yes]` is `Yes`: the answer does not depend on evaluation order, unlike L4's (D9).
Belnap `both` is not a value. It is Catala's own conflict error: when two definitions of
the same priority apply at once, evaluation stops and names both. The writer produces
that only for an override cycle (below). Catala's other error, "no definition applies",
never arises, because every statement has a base definition.

**Overrides.** An override is a Catala exception, which is what Catala's default logic
is for. Each overridden statement gets, in its own section, two definitions labelled
`<s>_overridden` that are exceptions to its own definitions (`<s>_holds`): No when an
overrider surely applies, and Unknown when whether one applies is Unknown and the
statement would otherwise say Yes. "Applies" (`<o>_applies`) means the overrider's
conditions are met and nothing outside its own override cycle overrides it: Belnap
`and` of its conditions and `not` of those overriders. It does not mean the overrider
holds. That matters for an open list:
GDPR Article 34(3) does not hold when none of its points is met (its conditions are open,
so it is Unknown), but it does not apply either, so the duty in Article 34(1) stands.
An override from a reading other than the primary one is a comment, so the alternatives
do not mix. An override of a reading's own statement is carried; that reading's output
changes, and the ambiguous statement follows only if it is the primary reading.

**Override cycles.** Exceptions that depend on each other would be a dependency cycle,
which Catala refuses. The writer finds strongly connected groups in the dependency graph
(overrides, and each ambiguous statement's dependence on its primary reading). An
override inside a group is written instead as a definition with the same label as the
overridden statement's own: No when the overrider applies and the statement's own
would be Yes. When both are Yes, two definitions of equal priority apply, and Catala
stops with a conflict error: Belnap `both`. An overrider in a cycle that applies while
nothing in the cycle that could override it (or its primary reading) applies is
*unopposed* (`<o>_unopposed`); it is sure, so it gives an exception, like an overrider
outside the cycle, and there is no conflict. So a statement that something outside the
cycle defeats never causes a conflict by itself, and an Unknown makes the answer Unknown rather
than guessing. Neither `<o>_applies` nor `<o>_unopposed` reads a statement in the
cycle, so Catala sees no dependency cycle. The conflict aborts the whole scope, not
only the two statements; a host that wants the other answers must call again with the
conflict's inputs changed.

The writer looks one step round a cycle. A test compared it with the stable models of
the overrides (a statement applies when its conditions are met and no overrider of it
applies; one model is an answer, none or several is a conflict), over every Yes and No
input and every input with an Unknown. Its answers never disagree with the models. For
cycles of two and three statements, and for two cycles of two that share a statement,
it is exact when every input is Yes or No. In a cycle of four, or in a cycle of three with a chord, it can stop with
a conflict where there is one answer: in a ring a→b→c→d→a where d does not apply, a
applies and b falls, so c stands, but the writer sees that c's overrider b applies and
that b's overrider a also applies, and reports a conflict. Looking further round would
need a variable per statement per step, which is not linear in the cycle's size.

**Time.** Catala's durations have days, months and years, and no hours. A bound in whole
days, weeks (as days), months or years becomes a `duration` output, and a stated date a
`date` output. Neither is wired into the logic: comparator, `runs_from`, convention and
qualifier stay in comments, because adding a duration to a date in Catala is not the
counting rule of Regulation 1182/71 or the Interpretation Act 1978 (which, for example,
move a period that ends on a holiday). Hours, working days and fractions are comments
only. So is a whole number larger than Catala reads in a literal (2^62 − 1, OCaml's
largest integer; a bigger one stops the compiler with `int_of_string`). The comment
says which of these it is.

**Quotes are `full`.** Catala's own idea of provenance is the law text beside the code, so
each statement's quote is written as law text exactly as quoted. Catala reads a line
that starts with `#` as a heading, `>` as a directive and three backquotes as a code
fence, so a quote that starts with one of those, or holds a line break, is shown in
typographic quotes and also given exactly as a JSON string in a comment. Every other
quote (atoms, actions, timing, relations, party definitions) is a JSON string in a
comment, on one line, with control characters and unusual spaces escaped. A test checks
that every quote in every fixture is in the output unchanged, as a line of law text or
as its JSON string. Offsets are comments, so they stay `partial`.

**Names.** A statement's variable is its id in snake case (`art34-3.r1` gives
`art34_3_r1`); an input's is the first words of its text, up to about 40 characters.
Words are folded to ASCII and lowercased, a name must start with a letter (`v_` is
prepended otherwise), and the file's own names (`all_of`, `any_of`, `negation`,
`kind_of`) are reserved. So is every word of every English keyword in Catala 1.3.2's
lexer (`compiler/surface/lexer_en.cppo.ml`), with the builtins it reads from a name
(`round`, `number`, `impossible`) and `as` and `external` from module directives; a
word of a phrase such as `with pattern` may not need it, but reserving it costs only a
suffix. A clash adds `_2`, `_3` and so on, in document order. Party constructors are
the labels in CamelCase. Each input is one exact text: two atoms that differ only in
their spaces (a no-break space, say) are two inputs, and each input's doc comment gives
its text exactly as a JSON string, so a short name loses nothing.

**Other limits.** Catala has no deontic modalities: an obligation, prohibition,
permission and right are all an `Answer` that says whether the statement holds, with the
modal in a comment (`partial`). A constitutive statement is a plain definition (`full`).
Reparation has no form, since Catala has no notion of breach. A reference atom is an
input whose doc comment names the statement it refers to, as in L4 and Lean; it is not
linked to that statement's output, because "the provision applies" and "the statement
holds" are different questions. No Catala reader is planned: the output is a model of
the reading, and general Catala (money, lists, scopes calling scopes) has no IR form.

(Decided 11 December 2026.)

## D11. s(CASP) writer (superseded in part by D13, D20)

**Which s(CASP).** The `scasp` pack for SWI-Prolog
([SWI-Prolog/sCASP](https://github.com/SWI-Prolog/sCASP), Apache-2.0), tag **V2.0.2**,
commit `962548162fbe4598ea5745fc728c5d8b207afd83`, with **SWI-Prolog 10** (10.0.2 from
nixpkgs locally; the pack needs 10 or later). The writer targets the `scasp` executable
that `make scasp` builds from the pack: the established implementation
(`library(scasp)`), not the new ssCASP that ships beside it. It uses only the core
language: rules, `not`, `-`, `#pred` and `#abducible`.

**How it is checked.** The tests run `scasp --unknown=error --json=-` on every fixture's
program, so a call to an undefined predicate is an error. For each statement they ask,
with inputs assumed, whether it can apply (or, if an exception always blocks it, whether
the exception holds), so no rule is dead or contradictory. They run queries on the GDPR
Article 34, Article 8 and AI Act Article 6 fixtures and on a made-up document, and one
`--human --tree` run checks that the `#pred` texts print, including texts with `~`,
`@(X)` and `{{Y}}`. One test sends awkward texts through the solver and checks that
each comes back exactly (see Atoms). The tests find the solver
through `PANFORMAL_SCASP` or `scasp` on PATH and skip without it. The CI job `scasp`
installs SWI-Prolog 10 from the `swi-prolog/stable` PPA, builds the pack at the pinned
commit (a git commit is its own checksum) and runs `pytest -k scasp` with
`PANFORMAL_NO_SKIP=1`.

**Mapping.**

| IR | s(CASP) |
|---|---|
| source, parties, parent, terms | `source/2`, `party/3`, `kind_of/2`, `term/3` facts; definitions in comments |
| statement | `statement(S, Kind)`; `applies(S)` when its conditions are met |
| obligation, prohibition, permission, right | `must/2`, `must_not/2`, `may/2`, `entitled/2` (bearer, statement) `:- applies(S)` |
| constitutive | `applies(S)` is the status itself |
| no bearer | the reserved atom `unstated` |
| action, object, as_drafted, counterparty | `action/2`, `object/2`, `as_drafted/2`, `owed_to/2` facts |
| condition atom | an input `fact(X)`, `judgement(X)` or `reference(X)`, with `input/3` holding the exact words and `refers_to/2` the target; two references with the same words and different targets are two inputs |
| and, or, not | rules for "told true" and, under `-`, for "told false"; `not` swaps them |
| conditions | `met(S)`; inner nodes `cond(S, N)` |
| closed conditions | `-applies(S) :- -met(S)`; open conditions have no such rule |
| requirements | `requirements_met(S)`; an obligation or right is breached when they fail; a constitutive statement needs them to apply |
| breach | `breached(S)`, from `applies(S)` and the input `performed(S)` (for a right: honoured) |
| overrides | `exception(S)` from S's trigger; `ab(T) :- exception(S)`, `-ab(T)` when every overrider's `-exception` holds; `applies(T) :- …, -ab(T)` and `-applies(T) :- ab(T)` |
| overrides in a dependency cycle | `conflict(T, S) :- applies(T), applies(S)`, no exception |
| reparation | the breach `breached(T)` is ANDed into the repairing statement's `met` (any one breach, if several) |
| readings | every reading is written, with `reading_of(P, R, primary or alternative, Id, Question, Answer)`; `reading(P, R)` picks the primary one unless the fact `choose(reading(P, R))` picks another |
| timing | `time/4`, `time_bound/5`, `time_bound_reason/3`, `time_runs_from/3`, `time_convention/3`, `time_qualifier/3`, `time_date/3` facts |
| relations | also `relation(S, Type, 'Target', Basis)` facts |
| provenance, labels | comments |
| words | `#pred` for every literal the program derives |

**Inputs and judgements.** An input is supplied as a fact (`judgement(x).`) or its
classical negation (`-judgement(x).`). One nobody supplies is unknown, and nothing
follows from it, so a conclusion that needs it is neither proved nor refuted. Nothing
defaults an input. With the fact `choose(abduction).`, the solver may assume any input it
needs, through `#abducible assume_true(X)` and `#abducible assume_false(X)`; each answer
then names the inputs that conclusion depends on. This is the format's strongest point:
"what would have to be judged for this duty to arise?" is one query.

**Belnap reading.** Each condition node has two halves, like a Belnap value: a positive
literal for "told true" and its classical negation for "told false". A statement is
true when `applies(S)` is proved, false when `-applies(S)` is proved, neither when
neither is, and `both` when the inputs would prove both: s(CASP) keeps `p` and `-p`
apart by a constraint, so such inputs leave no model at all. Since a conclusion is
proved or not as a whole program, `both` is global in s(CASP) rather than local to one
statement.

**Overrides need the exception judged.** An exception nobody has judged does not count as
false: judgements are never defaulted (SPEC 2.3). So the writer uses the semantics of the
Catala writer (D10), in Belnap's two halves. `exception(S)` says the exception S makes
applies: S's trigger is told true (its conditions, and for a reparation the breach; not
its `applies`, since open conditions never make that false), and nothing that overrides
S applies in turn. `-exception(S)` says it does not: its trigger is told false, an
override of S applies, or S is a reading and another reading is chosen. An overridden
statement T applies only when its own conditions hold and every overrider's
`-exception` holds (`-ab(T)`); it is false when one overrider's `exception` holds
(`ab(T)`); otherwise it is neither. With abduction, the answer for T lists
`assume_false(...)` for the judgements of each exception: the query shows that the
conclusion depends on someone judging the exception false. There is no `not` in these
rules. GDPR Article 34(3) has open conditions, so it never derives `-applies`, but each
of its points told false gives `-exception`, and then 34(1) stands. An exception to an
exception (AI Act Article 6(3) and profiling) restores the rule once the second
exception is told true, and leaves it unproved while that one is not told. An override
of an ambiguous statement blocks each of its readings.

**Dependency cycles.** A conclusion that depends on itself is not proved in s(CASP), and
a cycle through `not` can leave no model at all. So the writer builds a dependency graph
with an edge for each override (from each statement it blocks to the overrider), each
reparation (from the repairing statement to the duty) and each reading (from the
ambiguous statement to the reading), as the Catala writer does for readings, and finds
the strongly connected groups as the L4 writer does. An override within a group, or one
a statement makes of itself (a reading that overrides its own ambiguous statement), is
not an exception: the writer writes `conflict(T, S) :- applies(T), applies(S)`
instead. That covers overrides in a cycle and a statement that both repairs and
overrides the same duty, whose override is then a conflict: the duty applies, the cure
applies on its breach, and `conflict/2` reports both.

**Solver limits.** s(CASP) 2.0.2 with its default `forall` algorithm finds no model for
some abductive queries in a program where a reading makes an exception (in the GDPR
Article 34 fixture, assuming any judgement of Article 34(3)), unless the reading's
told-false clauses also carry its guard; `--forall=prev` finds a model either way. So
every clause of a reading carries its guard, and the fixture test asks for each
statement under abduction.

**Atoms.** s(CASP) 2.0.2 changes some atoms wherever they appear, in a predicate name
or as data. It reads a last `_` part that SWI-Prolog takes for a number as an arity
and drops it, so `art34_1`, `art34_2` and `'…#art_16'` lose their numbers and `a_1`
and `a_2` become one atom. It strips a leading `c_` (making `-`), `d_`, `n_` (making
`not`) or `_` as its own prefixes. So an IR id becomes an atom of its own text with each
`_` made `-` (`'art34-1'`, quoted where needed). A condition becomes a slug of its words
(at most about 48 characters) in which each trailing number joins the word before it
until the last part does not start with a digit (`less_than1000`, `less_than10000`),
and which never starts `c_`, `d_`, `n_` or `o_`. Clashes add `-2` to an id and `_v2` to
a slug, in document order. Strings are quoted atoms, exact, with `\xHH\` for control
characters and every space but the plain one. A string that s(CASP) would change (a
leading `c_`, `d_`, `n_` or `_`, or a last `_` part that starts with a digit, perhaps
after a sign; a little wider than s(CASP)'s own rule) is written `padded(' text ')`: the
text with one space added at each end. A test sends such strings through the solver and
gets each back exactly. A `#pred` text cannot hold `~` (the human output crashes) or
`@(Var` and `{{Var`, which are placeholders, so those are spelt out or spaced there, and
a `#pred` text s(CASP) would change gets a space at each end; the exact words are in
the `input/3`, `action/2` and `object/2` facts. The provision in a numbered part's text
(`part @(N) of …`) is spelt out the same way.

**Limits.** s(CASP) does not compute dates, so timing is data, and whether a duty was
done in time is part of the `performed` input. A reparation of something that cannot be
breached (a permission or constitutive statement) or of a statement outside the
document is a fact and a comment, not a rule. A reference atom is an input, not linked
to the statement it names, because "the provision applies" and the atom's words are
different questions. Fragments are each statement's facts and rules; the input
declarations they call are shared and sit before the statements.

(Decided 11 December 2026. Overrides, dependency cycles, atoms, readings and bound
reasons revised after review the same day: output version 2.)

## D12. L4 reader (M4) (superseded in part by D13, D14, D20)

`panformal -f l4 rules.l4 -t ir` reads L4 into the IR. The modules are
`src/panformal/formats/l4_syntax.py` (lexer and parser) and `l4_read.py` (syntax tree to
IR); `l4.py` registers the reader on the `l4` format and imports it on first use.

**Approach: a Python parser for a documented subset.** I looked at three options.

- `l4 ast` prints L4's parsed tree as Haskell `Show` values: several hundred lines of
  annotations and token ranges for a short file, with no stated format. Parsing it would
  tie panformal to the internals of one release, and the reader would need the `l4`
  binary at run time.
- No other export is a syntax tree. `l4 render --format json` and the LSP request
  `l4/exportDocument` give a rendered document; `l4 state-graph` gives GraphViz; the wasm
  build (`jl4-core/src/L4/API.hs`) exports check, hover, completions, semantic tokens,
  evaluation and visualisation, but no tree.
- A Python parser for a subset needs no binary, keeps `import panformal` cheap, and can
  refuse precisely. It copies only what the subset needs from L4's own parser
  (`jl4-core/src/L4/Parser.hs` at 8252640c): the keyword list, operator priorities and
  the layout rule in `combine` (on one line priority decides; across lines the operator
  further right binds tighter; `NOT` reaches over every operator indented past it). A
  test evaluates thirteen layouts under the reader and under `l4 run` and they agree on
  every input. The reader refuses `NOT a AND b` on one line, as L4 does. Columns are
  counted as L4's lexer counts them (Megaparsec's default): a tab moves to the column
  after the next multiple of 8, and three of the layouts are indented with tabs.

**Two routes.** The writer (output version 3) now also writes each statement, and the
document's source, parties and terms, as one-line JSON in a `-- panformal-ir:` comment
(ASCII only, so no invisible character hides in it). When a file has these comments, the
reader rebuilds the document from them, writes it again with the writer, and compares
the code (every token and its column, without comments or blank lines). If they match,
it returns the stored IR, so IR → L4 → IR is exact for every fixture, all readings
included. If they differ, the code was edited after panformal wrote it, and the reader
refuses rather than choosing between the comment and the code; deleting the comments
reads the code alone. When the file's header names another output version of the
writer, the refusal names that version instead, since the code may differ only because
the writer changed. Edits to the other comments make no difference.

Because the comment carries every reading, the writer's coverage for `readings` moves
from `none` to `partial` (the primary reading is the L4 rule; every reading is in the
comment). One side effect: the loss report walks every reading of a format that carries
readings and judges what it finds there by the table, so a `full` construct inside a
non-primary reading (its kind, say) is not listed, although only the comment carries it.
The `readings` entry for that statement does say the reading is approximated.

**The subset** (everything else is refused with its line number):

- `DECLARE T IS ONE OF` constructors without fields (on lines, or with commas);
  `ASSUME x IS A BOOLEAN`; `GIVEN` parameters of type `BOOLEAN`; `GIVETH A BOOLEAN` or
  `GIVETH A DEONTIC P A`;
- `DECIDE r IF e`, `DECIDE r IS e`, `r MEANS e`, with `WHERE` local definitions;
- boolean expressions over names with `AND`, `OR`, `NOT`, `UNLESS` (L4's `AND NOT`) and
  brackets; `IF … THEN … ELSE` chains;
- `PARTY p MUST | MUST NOT | SHANT | MAY a`, then `PROVIDED e`, `WITHIN n`, `HENCE x`,
  `LEST x`, where x is `FULFILLED`, `BREACH [BY p] [BECAUSE "…"]`, a nested rule, or
  rules joined by `RAND`; two rules joined by `RAND`;
- `REFUSE "…"`, `TRUE`, `FALSE` in the places the writer uses them, and the writer's
  `kind of` function (`CONSIDER … WHEN a THEN JUST b … OTHERWISE NOTHING`) over party
  constructors;
- strings with no escape other than `\"` and `\\`, the two the writer makes (L4 reads
  every Haskell escape, and `\n`, `\t` and others stand for control characters, which
  the IR does not hold);
- the writer's `` `r applies` `` rule, in the writer's exact shape: `GIVETH A BOOLEAN`,
  `DECIDE … IF`, no `GIVEN`, `WHERE` or annotation, and tested by r where the writer
  tests it (the last `IF` test of r, or the first operand of r's `AND`). Anywhere else
  that name is refused. A rule with that name in any other shape is an ordinary rule;
- before r's own test, the writer's override tests (`IF o applies THEN FULFILLED`, or
  `FALSE`) and then its conflict tests (`IF r applies AND o applies THEN REFUSE …`). L4
  tries the tests of an `IF` chain in order, so a test after r's own test cannot undo
  what that test decided, and reading it as an override would drop a duty that stands.
  Such a test is refused;
- `@desc`, `@ref` and `@nlg` lines; `@export` is ignored; `§` headings are skipped; the
  directives `#EVAL`, `#ASSERT`, `#CHECK`, `#TRACE` and `#EVALTRACE` are tests, not rules,
  and are skipped.

Refused, among others: anything `l4 check` rejects that the reader can see (a name
defined twice, `ASSUME` included; a `GIVETH A DEONTIC` rule whose body is no `PARTY`
rule, or a `GIVETH A BOOLEAN` rule whose body is one), records and constructors with
fields, `IMPORT`, numbers and strings as inputs, comparisons and arithmetic, function application, the genitive `'s`,
action arguments, `DO`, `ROR`, `IMPLIES`, `HENCE` naming another rule, an `IF` chain with
more than one outcome, a last `ELSE` other than `FULFILLED`, `FALSE` or `REFUSE`,
`TRUE`/`FALSE` as a condition, `LET`, `CONSIDER` outside `kind of`, inline `<<…>>`
citations, ditto `^`, and a `PROVIDED`/`WITHIN`/`HENCE`/`LEST` left of its `PARTY`
(L4 attaches it to the inner rule, which the layout does not show).

**Mapping (the code route).**

| L4 | IR |
|---|---|
| a rule | one statement; id from its name (characters outside `[A-Za-z0-9_.-]` become `_`, a clash adds `_2`) |
| `PARTY` … `MUST` / `SHANT`, `MUST NOT` / `MAY` | obligation / prohibition / permission |
| a boolean rule | constitutive, no bearer; the wording is its `@nlg`, else its name |
| constructors of every type a `PARTY` names | parties (label the name; id from it, as for rules) |
| `IF c THEN rule ELSE FULFILLED` (or `FALSE`), `DECIDE r IF c` | conditions c, closed |
| `… ELSE REFUSE "…"` | conditions c, an open list |
| `PROVIDED e` | requirements |
| an `ASSUME` or `GIVEN` boolean | an atom; its text the name |
| a boolean rule used as a condition | a reference atom to that rule's statement |
| a `WHERE` name | its definition, put in its place |
| `WITHIN n` | a deadline (a period for a prohibition) with text `WITHIN n` and no bound |
| `HENCE` rule | a statement with condition: reference atom "`<parent id>` is fulfilled" |
| `LEST` rule, or a rule named after `LEST` | a reparation relation from it to the breached rule |
| `(a) RAND (b)` | statements `<id>.1`, `<id>.2`; a relation to or from the rule goes to or from each of them |
| `BREACH BY p BECAUSE "s"`, a rule's `@desc` | labels `l4.breach_by`, `l4.because`, `l4.desc` |
| the writer's `` `r applies` `` rule, its `NOT` prefix, its override and conflict tests | r's conditions; overrides relations |

**Filling what L4 does not say.**

- Source id: the first `@ref url <URI>`; else the file name, when a caller passes one to
  `l4_read.read(text, name=…)`; else a named-information URI of the file's bytes
  (`ni:///sha-256;…`, RFC 6920), which identifies exactly what was read and claims
  nothing more. `convert.read(text, "l4", name=…)` passes a name to a reader that takes
  one, and the CLI passes the input's file name, without its folders (none for stdin).
- Provenance: the source id, and the rule's nearest `@ref` as `provision`. No quotes.
- Atom kind: `fact`, unless the input's `@desc` begins `judgement:` (judgement) or
  `reference:` with `decided by X` (reference to X). Nothing else marks a judgement, so a
  hand-written input is a fact unless its author said otherwise.
- Relation basis: `inferred`, as in D7: no quote states the relation. A relation or a
  reference that names no statement the reader made is refused, not left dangling.
- WITHIN has no unit (L4 counts on one timeline), so `bound` is null and `bound_reason`
  says so. The reader does not assume days.
- HENCE has no IR relation. Reading the follow-on rule as conditional on the first being
  fulfilled is what L4's `HENCE` means for `MUST` and `SHANT`; for `MAY`, L4 also takes
  the `HENCE` branch when the deadline passes unused, which "fulfilled" covers in L4's
  own terms.
- `LEST BREACH` is L4's default and adds nothing.
- Comments, `@desc` on inputs beyond the kind word, declared types that no `PARTY`
  names, and unused inputs are not read.

**Limits.** The code route reads back exactly only what the coverage table marks `full`
(kinds, `NOT`, closed conditions, the party hierarchy); a test strips every comment from
each fixture's output and checks those. Names come back as the writer made them (a
clash suffix such as ` (2)` stays), action and object come back joined, a constitutive
rule's requirements cannot be told from its conditions unless the writer's `applies`
rule separates them, and a regulative rule's time standards come back inside its
requirements. General L4 (records, numbers, functions, libraries) is refused, not
approximated.

**Examples.** Four files from the L4 project's documentation (Apache-2.0) are vendored
unchanged under `tests/l4-examples/` with their IR pinned: `delivery-obligation.l4`,
`sale-contract.l4`, `wedding-vows-example.l4` and `encoding-legislation-example.l4`. The
refusal tests check with `l4 check` that each refused input is valid L4.

(Decided during M4, 11 December 2026.)

## D13. Internal model named after LegalRuleML (amends D3, D6) (superseded in part by D14, D15)

panformal's canonical, published form will be a LegalRuleML profile, designed
separately and built in phase 2. The JSON "IR" becomes internal: a Python model of
plain dicts and lists, not a published format. This section reverses D3's "IR names stay
plain": the model takes the names of the LegalRuleML metamodel, in snake_case, as dict
keys. It moves the schema that D6 placed. Phase 1, recorded here, is a rename with no
change in behaviour; phase 2 implements the profile.

**Where things live.**

- The schema is `src/panformal/model/schema.json`. `panformal.model` holds `validate`,
  `check`, `VERSION` and `load`/`dump` (JSON, for tests and debugging). The version
  field is `profile_version`, now `"0.2"`. Nothing was published, so the bump changes
  nothing outside.
- The IRIs panformal mints are in `src/panformal/vocab.py`: `PROFILE_NS`
  (`https://w3id.org/panformal/ns/profile#`), `READING_BASE`
  (`https://w3id.org/panformal/readings/`), the LegalRuleML extension namespace and the
  schema's `$id`. A change of domain is a one-line change there.
- The `ir` format is gone from the registry and the CLI. A loss report now names its
  source format `model` when the caller does not give one.
- Fixture readings are `fixtures/<name>/reading.model.json` for now (phase 2 moves them
  to `.lrml`), rewritten from `reading.ir.json` by a one-off script that applies the
  tables below.
  `expected/ir/` is gone.

**Keys.** Old IR 0.1 name, then the model 0.2 name. A key not listed keeps its name.

| Where | IR 0.1 | Model 0.2 | Why |
|---|---|---|---|
| document | `ir_version` | `profile_version` | The profile continues this version line, as `dcterms:conformsTo` the profile version IRI. |
| document | `source` | `primary_source` | The LegalSource typed `pf:PrimarySource`. |
| document | `parties` | `roles` | `lrml:Role`. |
| legal source | `id` | `same_as` | `LegalSource/@sameAs`. |
| role | `id`, `parent`, `definition` | `key`, `sub_class_of`, `source` | `@key`; `rdfs:subClassOf`; the Association that ties a part to its source. |
| term | `id`, `term`, `definition_ref`, `source_ref` | `key`, `label`, `defined_at`, `introduced_at` | `rdfs:label`; where the term is defined, and where this document introduces it. |
| statement | `id` | `key` | `@key`. |
| statement | `kind` | `modality` | The DeonticSpecification's modality. A constitutive statement has `modality: null` (a small reshape: a ConstitutiveStatement has no deontic). |
| statement | `as_drafted` | `paraphrase` | `lrml:Paraphrase` on the deontic. |
| statement | `counterparty` | `auxiliary_party` | `lrml:AuxiliaryParty`. |
| statement | `conditions`, `conditions_closed` | `if`, `closed` | `ruleml:if`; `Rule @style="pf:closed"`. |
| statement | `timing` | `times` | Content's time items. |
| statement | `readings` | `alternatives` | `lrml:Alternatives`. |
| everywhere | `provenance` | `source` | A source link: one Association from a LegalReference and a quote to the part. |
| source link | `source`, `provision` | `system_source`, `ref_id` | `LegalReference/@refIDSystemSource` and `@refID`. `quote`, `start`, `end` stay. |
| formula | `children` | `formulas` | `ruleml:formula` edges. |
| atom | `text`, `ref` | `rel`, `target` | `ruleml:Rel`; the target of `pf:holds`. |
| time item | `text`, `bound`, `bound_reason`, `runs_from`, `convention` | `paraphrase`, `duration`, `comment`, `begins`, `conforms_to` | Paraphrase; `time:hasDuration`; Comment; `time:hasBeginning`; `dcterms:conformsTo`. `comparator`, `qualifier` and `date` stay. |
| relation | `basis` (`"text"` or `"inferred"`) | `inferred` (boolean) | `@type="pf:Inferred"` is present or not. A small reshape. |
| alternative | `id` | `key` | `@key`. |

**Enum values.**

| Where | IR 0.1 | Model 0.2 |
|---|---|---|
| statement modality | `constitutive` | `null` |
| formula `op` | `not` | `neg` (`ruleml:Neg`) |
| atom `kind` | `reference` | `holds` (`pf:holds`) |
| relation `type` | `overrides` | `override` (`lrml:Override`) |

Other values stay: `obligation`, `prohibition`, `permission`, `right`; `and`, `or`,
`atom`; `fact`, `judgement`; `reparation`; the time kinds and units; the conventions.

**Constructs** (`constructs.py`, coverage tables and loss reports).

| IR 0.1 | Model 0.2 |
|---|---|
| `source` | `legal_source` |
| `parties`, `parties.hierarchy`, `parties.definition` | `role`, `role.sub_class_of`, `role.source` |
| `terms`, `terms.external_definition` | `term`, `term.defined_by` |
| `kind.obligation`, `.prohibition`, `.permission`, `.right`, `.constitutive` | `obligation`, `prohibition`, `permission`, `right`, `constitutive_statement` |
| `statement.as_drafted`, `.bearer`, `.no_bearer`, `.object`, `.counterparty` | `paraphrase`, `bearer`, `no_bearer`, `object`, `auxiliary_party` |
| `conditions`, `conditions.closed` | `rule.if`, `rule.closed` |
| `conditions.not`, `.fact`, `.judgement`, `.reference` | `neg`, `fact`, `judgement`, `holds` |
| `requirements` | `requirements` |
| `timing.deadline`, `.standard`, `.period`, `.recurring`, `.from_date`, `.until` | `time.deadline`, `time.standard`, `time.period`, `time.recurring`, `time.from_date`, `time.until` |
| `timing.bound`, `.runs_from`, `.convention`, `.qualifier`, `.date` | `time.duration`, `time.begins`, `time.conforms_to`, `time.qualifier`, `time.date` |
| `relations.overrides`, `.reparation`, `.inferred`, `.external` | `override`, `reparation`, `inferred`, `external_rule` |
| `readings` | `alternatives` |
| `provenance.quote`, `provenance.offsets` | `source.quote`, `source.offsets` |
| `labels` | `labels` |

Loss-report `where` paths follow the keys, for example
`statements[0].if.formulas[1]` for `statements[0].conditions.children[1]`.

**Writers that embed the model.** The L4 writer's comments are now
`-- panformal-model:` and carry the new keys. The LegalRuleML `pf:` extension carries the
new names, under the namespace `https://w3id.org/panformal/ns/legalruleml/0.2`. The L4 writer
goes from output version 3 to 4 and the LegalRuleML writers from 2 to 3; files from the
old versions are not read back. The L4 note for `alternatives` now names the
`panformal-model` comment. Every other output and note is byte-identical.

**Left for phase 2.** Each needs the profile, or more than a rename:

- SourceLink as `{reference: LegalReference, quote: TextQuote}`, with legal references
  gathered once per document and offsets derived from the quote, not stored.
- `Holds(target, paraphrase, source)` and `Judgement(atom)` as their own formula nodes;
  `Neg` with one formula rather than a list of one.
- PrescriptiveStatement and ConstitutiveStatement as separate shapes, with
  `Rule{if, then, closed}` and a DeonticSpecification or ConstitutiveHead in `then`.
- `action` as an Atom (`rel`, `args`) with `object` as an `Ind` argument. Both keep
  `text` for now.
- Override (`over`, `under`) and Reparation (`penalty`, `to`) as their own objects, in
  place of `relations` with `type` and `target`. An external target as an ExternalRule.
- The question on the Alternatives, not on each member.
- `conforms_to` as the IRI of the counting act, not a short name; `term.defined_by` as
  an IRI field; `extent` as a Jurisdiction; removing `labels`.
- The time kind `from_date` as `from`, as the profile sketch names it. It stays
  `from_date` for now, which still matches `pf:fromDate`.
- Dataclasses or TypedDicts. The model stays plain dicts and lists, which is the smaller
  change.

(Phase 1, 11 December 2026. The maintainer decided the direction; the names follow the
profile design's sketch of the model.)

## D14. The panformal profile of LegalRuleML is canonical (amends D3, D7, D12, D13) (superseded in part by D20)

A reading is stored and exchanged as a **panformal profile document**: an ordinary
LegalRuleML Core 1.0 file, valid against the OASIS XSDs in both serializations, that
follows [PROFILE.md](PROFILE.md). The vocabulary is [profile/profile.ttl](profile/profile.ttl),
version 0.1, and every IRI panformal mints is in `src/panformal/vocab.py`, so a change
of domain is one line there. Nothing is published yet. Each fixture's reading is
`fixtures/<name>/reading.lrml`, in the normalized form.

**The profile.** It adds no XML elements. What LegalRuleML has no element for is
carried by `@type` (5.13), the generic `ruleml:Operation` typed `pf:Judgement` and
`ruleml:Rule/@style` `pf:closed` (5.6), atoms and slots whose predicates are IRIs from
existing vocabularies (RDFS, Dublin Core, ELI, OWL-Time) or the profile, and W3C
Selectors and States IRIs for quotes. The maintainer's answers to the design's open
questions:

1. Fixture bases are `vocab.READING_BASE + "<name>/"`. Otherwise the reading's own
   `base`, or one derived from its content (`ni:///sha-256;...`, RFC 6920).
2. Time items stay conjuncts of the deontic content. A from or until that is a
   calendar date and nothing more is an `lrml:TemporalCharacteristic` instead.
3. A judgement is `@type` on `ruleml:Operation`.
4. Offsets are derived from the quote, not carried. A quote that occurs more than once
   in its provision carries a W3C `prefix`. `panformal.model.locate` finds the offsets.
5. UK extents: legislation.gov.uk has no IRIs for extents (its XML writes
   `RestrictExtent="E+W"`; its RDF gives Ordnance Survey country IRIs in
   `dct:spatial`), so the profile names the three the fixtures use: `pf:extentEW`,
   `pf:extentEWS`, `pf:extentEWSNI`.
6. Facts about the source, roles and terms are FactualStatements in a register.
7. No rule strength is written.
8. Stable IRIs for fact predicates: later.
9. The profile version is 0.1, written as `dcterms:conformsTo(<base>, <.../ns/profile/0.1>)`.
10. The larger size is accepted.

Two items the design left open were checked against the published sources:
`eli:version_date` exists (ELI ontology 1.4: "The point-in-time at which the provided
description of the legislation is valid", range `xsd:date`), and the W3C Note (section
5) gives the `#selector(key=value,...)` syntax, requires percent-encoding at least of
space, `=`, `,` and `#`, fixes no key order and allows one fragment. The profile
encodes every character but the unreserved ones and fixes the order `type`, `exact`,
`prefix`.

**Keys carry positions.** Time items (`ti-<j>-`, `tc-<j>-`) and relations
(`re-<j>[.<k>]-`) are keyed by their position, and the reader orders them by it. A
relation to an ambiguous statement is one element per member, `re-<j>.<k>`, as D7 had,
and the reader joins them again. This is part of the profile, and `panformal check`
enforces it.

**The comment rule.** `lrml:Comment` and `lrml:Paraphrase` hold only words for people,
and the reader never builds structure from them. D7's `pf:` elements inside
`lrml:Comment` are gone. A test removes every Comment and Paraphrase from each fixture
and checks that only the word fields change.

**Writer and reader.** Both LegalRuleML formats write the profile (output version 4)
and carry every construct in `full`. The reader reads a profile document (its root is
typed `pf:Document`) exactly, and any other LegalRuleML as D7 describes; the three
pinned OASIS examples still read.

**The checker.** `panformal check FILE` and `panformal.check_profile(text)` run rules C1
to C24 (PROFILE.md section 13). It exits 0 when the file conforms and 1 when it does not
(D4), and lists each broken rule with its number and line. C1 needs the OASIS XSDs at
run time, so they moved from `tests/schemas/` into the package
(`src/panformal/formats/legalruleml/xsd/`), unmodified and with their notices, which
their licences allow. The OASIS examples stay under `tests/`.

**The model.** Of D13's "left for phase 2", only what the profile needs was done:
offsets removed (with `prefix`), `labels` removed (`extent` became `jurisdiction`), the
question moved onto the ambiguous statement, alternatives numbered by position (their
own keys were always r1, r2, ...), an optional `base`, and source IRIs that are absolute
(a quoted one with no fragment). A canonical form (`panformal.model.canonical`) drops
null optional fields and orders keys, so a reading has one spelling. The rest (a
nested SourceLink, Holds and Judgement nodes, separate statement shapes, the action as
an Atom, Override and Reparation objects, `conforms_to` as an IRI, `from_date` as
`from`, dataclasses) changes no field the profile carries, only the Python shape, and
would rewrite every writer; it is left for a later decision.

**Migration and proof.** Before the change, every lean, catala, scasp and l4 expected
output was snapshotted. A script moved each reading to the
new model, another wrote `reading.lrml` and checked that it conforms, reads back to the
same model and writes back to the same bytes, and a third applied each
documented change to the old outputs and found the new ones equal, with no file left
unexplained. Six repeated quotes needed a person to say which occurrence they quote;
the rest were placed by their statement's own quote. Only then were the old words the
writers print renamed: s(CASP) `source(id, ...)` became `source(same_as, ...)` and
`relation(..., overrides, ...)` became `override`, and an L4 note no longer says "IR
id". The lean, catala, scasp and l4 writers' output versions went up by one.
`expected/legalruleml/` is gone: it would repeat `reading.lrml`, which a test requires
the writer to reproduce byte for byte.

**The L4 reader.** With no `@ref url`, a file's source is now the digest of its text,
never its file name: a file name is not an IRI, and a profile document names every
source by one. `panformal.read` lost its `name` argument. `@desc` and `BREACH BY ...
BECAUSE ...` are still checked but no longer kept, because the model has no `labels`.

(Phase 2, 11 December 2026.)

## D15. The JSON form is published (amends D13) (superseded in part by D20)

D13 made the model's JSON internal only. The maintainer reversed that: the profile's
content is also published as JSON, for programs, as pandoc publishes its document tree
with `-t json`. The LegalRuleML profile document stays the canonical form for storage
and exchange.

- The format is `json` (read and write, extension `.panformal.json`), described as "the
  panformal profile's content as JSON, for programs". It carries every construct.
- It is versioned by the profile version, the top-level key `profile_version` (now
  `0.1`). The model's own version line from D13 (0.2, 0.3) ends here.
- Its schema stays at `src/panformal/model/schema.json`, now published, with its `$id`
  from `vocab.JSON_SCHEMA_ID`.
- Every key is named after the profile element or term it stands for. Where the model
  departed, the model changed: `version` became `version_date` (`eli:version_date`), a
  term's `defined_at` became `is_defined_by` (`rdfs:isDefinedBy`) and its
  `introduced_at` became `source` (the Association, as for a role), and a time item's
  `begins`, `value` and `unit` became `has_beginning`, `numeric_duration` and
  `unit_type` (OWL-Time). The construct `time.begins` became `time.has_beginning`.
  PROFILE.md section 16 maps every key; a test checks that the table and the schema
  list the same keys.
- The writer emits the canonical form, so profile to JSON to profile and JSON to
  profile to JSON are exact for every fixture, and the tests check both.

(Phase 2, 11 December 2026.)

## D18. Lean reader (superseded in part by D20)

`panformal -f lean rules.lean -t json` reads a Lean 4 file of data on
`Panformal.Kernel`: the writer's own output, or a file a person writes with the
kernel's types. The modules are `src/panformal/formats/lean_syntax.py` (lexer and
parser) and `lean_read.py` (types and model); `lean.py` registers the reader and
imports it on first use, so `import panformal` stays cheap. The writer is unchanged
(output version 2).

**Approach: read the data as Lean would.** A generated file is data in Lean syntax, so
the reader works out the value of each definition the way Lean's elaborator does for
this small part of the language, checking every value against the kernel's types.
`lean_read.STRUCTURES` and `INDUCTIVES` copy the kernel's fields, defaults and
constructors, and a test checks them against `lean/Panformal/Kernel.lean`. Arbitrary
Lean (other libraries, functions, proofs) is out of scope.

**The subset** (anything else is refused with its line number):

- `import Panformal.Kernel` (or `Panformal`), and no other import; `open A B`,
  `open A in`; `namespace`, `section` and `end` (Lean closes what is still open at the
  end of a file, and so does the reader).
- `def name : T := value` and `def name : T where fields`, where T is a kernel type,
  `String`, `Nat` or `Bool`, or a `List` or `Option` of one (so a helper such as
  `def breach : Cond := …` or a string constant is read). Names are looked up in the
  enclosing namespaces, then the opened ones, as Lean does, and a definition must come
  before its first use.
- Values: structure instances `{ f := v, … }` (commas or new lines; as in Lean, no
  field may start left of the first one), `{ s with … }`, `where` fields, `⟨…⟩`;
  constructors `.c args`, `T.c args` and `Panformal.T.c args`; `some`, `none`, `true`,
  `false`; lists; `(v : T)`; numbers (a `Nat`, or a `Decimal` through the kernel's
  `OfNat`); string literals with Lean's escapes (`\\ \" \' \n \t \r \xHH \uHHHH` and
  the string gap), and raw strings `r"…"`, `r#"…"#`; references to other definitions.
  Lean's coercion to `some` is followed where Lean follows it: a name, an applied
  `T.c …`, `(v : T)` or a string where an `Option` is expected. Lean rejects `.c`,
  `{ … }`, `⟨…⟩` and numbers there, and so does the reader.
- **Theorems and proofs are skipped, not refused.** `theorem`, `example` and every `#`
  command (`#eval`, `#check`, …) run to the next command that starts at column 0, and
  nothing in them is read. They are checks about the data, not data, and a person who
  writes a file on the kernel will often add them.

Refused, among others: parameters, `fun`, `let`, `if`, `match`, `by` in a definition,
`<|` and `|>`, operators (`++`, `*`, …), function calls, field access (`s.action`),
named arguments, interpolated strings, attributes, `private`, `abbrev`, `structure`,
`inductive`, `instance`, `set_option`, a definition without a type, a definition of a
type that is not data (`Inputs`), and decimal literals such as `2.5` (the kernel has no
`OfScientific Decimal`, so Lean rejects them too). The tests compile every refused
input against the kernel with Lean, so each refusal is about the subset, and check
that Lean also rejects the few inputs the reader rejects as not Lean.

**From the kernel's values to the model.** The `Document` gives the source and the
order of roles, terms and statements. Every top-level `Statement`, `Ambiguous`,
`Party` and `Term` must then be in it (a party reached as a bearer, counterparty or
parent counts). With no `Document`, the file's one `Source` (or none) and every such
definition in file order are read, and a statement used as a reading is not also a
statement of its own. The rest maps field for field: `kind` to the modality
(`constitutive` to none), `asDrafted` to the paraphrase, `.reference t r` to a `holds`
atom, `.not` to `neg`, `conditionsClosed` to `closed`, `bound` to the duration
(`⟨25, 1⟩` is 2.5, and a `Decimal` with no places is an integer), `boundReason` to its
comment, `basis` to `inferred`. Where the model is stricter than Lean, the reader
refuses rather than repairs: an empty `.and []`, `conditionsClosed := true` without
conditions, an `Ambiguous` with fewer than two readings, readings whose ids are not
`r1`, `r2`, … in order (the model numbers them) or whose questions differ, an id that
is not a model key, an id used twice, two parties with one id and different labels,
a time item with both or neither of `bound` and `boundReason`, a reference or relation
whose target is no statement in the file and no URI, and a stated relation
(`basis := .text`) with no quote.

**Comments.** Comments carry provenance only (D8): the reader never builds structure
from them. In a file the writer made (its module comment says "Generated by
panformal's Lean 4 writer (output version 2)"), every comment where the writer puts
one is read in the writer's form: `<provision>[, <source IRI>]: "<quote>"`, a
statement's doc comment with its optional "Reading rK of …" note and
`Jurisdiction: <IRI>` paragraph, a party's `Defined in …` and a term's `Defined in …`
and `Used in …`. A file from another output version is refused by name. In a file a
person wrote, a comment is prose unless it has that form: a block or doc comment
before a statement, an atom, an action, an object, a time item or a relation is read
as its source only when it is a quote (`"…"`, optionally after `<provision>: `), and
`Defined in`, `Used in` and `Jurisdiction:` paragraphs are read as they are written.
Any other comment is ignored. The constructs comments carry (`role.source`, `term`,
`term.defined_by`, `source.quote`, `jurisdiction`) stay `partial` in the writer's
table.

**Filling what a file does not say.** A statement with no source comment gets the
document's source with no provision or quote. A file with no `Source` is named by a
named-information URI of its text (`ni:///sha-256;…`, RFC 6920), as for L4 (D12, D14).
A relation stated by the text needs a quote, which a person's file may lack; the
reader refuses it and says to write `.inferred` or add the quote, rather than choosing
for them.

**Round trips.** For every fixture and the writer tests' awkward document, model →
Lean → model gives back the canonical model except for three things the writer does
not carry exactly: the reading's `base` (not written), a quote's `prefix` (not
written), and `/-` or `-/` inside a comment, which the writer splits (`/ -`, `- /`) so
the comment cannot close early. Lean → model → Lean is byte-identical for every
fixture's pinned output. With every comment deleted (except the quotes of stated
relations, which the model requires), the model comes back with only sources, quotes,
jurisdictions and term provenance changed. A citation whose provision itself contains
`: "`, or ends in `, ` and something that looks like an IRI, reads back differently;
no fixture has one.

**Examples.** There are no published files on this kernel, so `tests/lean-examples/`
holds three written by hand in a person's style (see its README): tenancy deposits
(Housing Act 2004 s. 213, with quotes), consumer cancellation (Consumer Contracts
Regulations 2013, with an `Ambiguous` and a `theorem`) and annual leave (Working Time
Regulations 1998, with a decimal bound). Each compiles against the kernel, and the
model the reader makes of each is pinned beside it.

(Decided 11 December 2026.)

## D19. Conversion fidelity: L4 reader losses, foreign LegalRuleML, chains (amends D7, D12) (superseded in part by D20)

**L4 `@desc` and `BREACH BY … BECAUSE …`.** Phase 2 removed `labels`, and both had lived
there. I looked for an honest home in the model and found none, so the reader records
them as lost in its documented subset (its module docstring and this section) instead of
dropping them unannounced:

- A rule's `@desc` is words for people about the whole rule. The model's only statement
  field for words is `paraphrase`, which PROFILE.md defines as the modal as drafted
  ("shall not be required"). Putting a description there would make the L4 writer print
  "as drafted" before it and change what the field means. An input's `@desc` is still
  read for its kind (`judgement:`, `reference: decided by …`).
- `BREACH` is the end state of a duty that was not met, with nothing to repair it. It is
  not a reparation: LegalRuleML's Reparation links a PenaltyStatement, a further deontic
  formula, to the breached statement (4.2.3.2), and a BREACH starts no further duty.
  `LEST BREACH` is L4's default and adds nothing. `BY p` names the party in breach; where
  p is the bearer (as in every vendored example) it says what the model already implies,
  and where p is another party it is lost. `BECAUSE "…"` is words with no field.

A field would carry both, and needs a schema change I may not make. My proposal: an
optional statement `description` (words for people about the rule), written as the
Comment of the statement's `ruleml:Rule` (5.14 allows a Comment on any branch node; the
profile uses the statement's own Comment for an alternative's answer, so not that one).
A breach's party and reason have no LegalRuleML element; they could go into that
description, or stay lost.

**A wider L4 subset.** Each new form is tested against `l4 run` (`#EVAL` over every
input, or `#TRACE`), as D12's layout test is.

- *An IF chain with more than one outcome.* L4 takes the first test that holds, so the
  outcome of test n has the conditions `NOT t1 AND … AND NOT t(n-1) AND tn`, and a last
  ELSE the negation of every test. On a regulative rule each outcome that is a PARTY
  rule becomes statements keyed `<id>.<n>` (n its position in the chain); an outcome
  FULFILLED gives none. Every case is decided, so the conditions are closed. On a boolean
  rule the outcomes make one constitutive statement whose conditions are the OR of the
  cases that give TRUE or a condition. A chain with REFUSE among several outcomes is
  refused: the model cannot say that some cases are decided and others are not. D12's
  refusal of a test after the rule's own test is lifted by this: the earlier outcome
  stands, and the later test adds nothing to it, which is what L4 does.
- *HENCE naming a rule.* The named rule's statements get the condition "`<parent>` is
  fulfilled" (a `holds` atom, as a HENCE written in place has), ANDed with their own and
  joined by OR when several rules start it. A rule that starts itself (directly or round
  a loop) is refused, since the model cannot say when it first starts, and so is a rule
  named both after HENCE and after LEST, whose model reparation would wrongly wait for
  the other rule. L4 can also start a named rule directly from a `#TRACE`; the model reads
  the file's rules, not its tests.
- *Simple DO.* DO names an action "neither required nor forbidden", so it gives no
  statement. The rules after its HENCE hold when the party does it (a fact atom such as
  "the seller does pay WITHIN 5"), and the rules after its LEST when the party does not,
  each under the rule's own conditions too; neither is a reparation. Without HENCE or
  LEST, L4 says DO "behaves like MUST", so DO whose LEST is BREACH (written or by default)
  is refused: it would be a duty that the text calls no duty. DO with PROVIDED, DO with no
  WITHIN before a LEST rule (time alone never reaches it), and a relation or HENCE naming
  a DO rule are refused.

**Should the L4 writer keep the `-- panformal-model:` comments?** Measured on the 28
fixtures (153 statements) by writing L4, deleting only those comment lines, reading the
code alone and comparing with the original:

| What | Survives |
|---|---|
| the whole document, or any whole statement | 0 |
| leaf values of the model, statements matched by key | 2,377 of 6,749 (35.2%) |
| conditions: shape, atom words, closed | 153 of 153 each |
| modality (rights come back as permissions) | 131 (85.6%) |
| bearer, by label | 144 (94.1%) |
| action text (an object is joined to it) | 121 (79.1%) |
| requirements, by shape | 131 (85.6%) |
| time items, exactly | 82 (53.6%; WITHIN keeps the number only) |
| relations, type and target / exactly | 146 (95.4%) / 114 (74.5%) |
| provenance (source, provision, quotes), terms, jurisdictions, alternatives | none |

So the code carries the logic and loses the provenance, which is what the coverage table
says in outline. But the table is not yet true of the code route. Run through the chain
check below with the comments deleted, 597 of the 3,217 differences (18.6%) lie at no
place the L4 loss report names: the base and each statement's source (no construct
covers them), an object joined into the action text (reported at `object`, changed at
`action`), a time standard moved into `requirements`, a constitutive statement's
requirements moved into `if`, the placeholder party added to the roles, and an ambiguous
statement read as its primary reading.

Recommendation: remove them. Structure that hides in comments is what D14 rules out for
the profile, the reader trusts the comment over the code whenever they agree, and a
user who edits the L4 has to delete them anyway. The exact round trip they give is not a
property of L4; the profile document beside the L4 file gives the same. Before removing
them: add constructs for the base and for provenance (the reference, not only the
quote), so their loss can be reported; give the L4 table notes, or report places, for the
moves listed above; and set `alternatives` to `none`. Then the chain check holds for the
code route. The maintainer decides; this section changes nothing in the writer.

**LegalRuleML from other tools.** I looked for LegalRuleML that neither OASIS nor
panformal wrote:

- The OASIS committee specification drafts (csprd01, csprd02, cs01, cs02) have the same
  examples as the standard.
- The LegalRuleML TC's GitHub repository has two examples from the DAPRECO knowledge base
  of the GDPR. The repository is governed by the OASIS IPR policy, the files carry no
  notice, and the knowledge base itself (dapreco/daprecokb) has no licence, so I did not
  vendor them. The reader now refuses them: their atoms carry a `keyref` with content to
  keys that do not exist, which 5.12 calls a syntactic error.
- Three Akoma Ntoso files with LegalRuleML inside, generated by an AI model for their
  author and published under the MIT License (grantcv1/us-wright-brothers-contract-1908,
  us-faa-ad-2020-24-02, eu-gdpr-2016-679). Two are vendored as their LegalRuleML element
  cut out unchanged, `other-*.lrml`, with their models pinned
  (tests/schemas/legalruleml/README.md has the sources and the licence). They are not
  valid against the OASIS XSDs (RuleML keys lack the colon); the reader does not require
  foreign input to validate. The GDPR one is refused for its defeaters. *Later removed
  (D20):* their own READMEs say an AI model generated them, and they are not valid
  against the OASIS XSDs, so they are not LegalRuleML "written by people other than
  panformal" and do not meet the bar for a vendored example. The files, their pinned
  models and their test are gone; what they showed (no source, a Reparation over several
  statements) is tested on small documents.

**Constructs that were refused.** For each, whether a reading fits the profile:

- *No source* (examples 8, 8b, 8c, and all the files above). The source is now a
  named-information URI of the text read (`ni:///sha-256;…`, RFC 6920), as the L4 reader
  does: it identifies exactly what was read and claims nothing more.
- *A LegalReference applied by an Association* now gives the provision (`ref_id`, its
  `@refID` as written) and, if it names one, its source. Before, it was ignored.
- *Strength.* DefeasibleStrength and StrictStrength are read as nothing, which D7 already
  did. A defeasible rule is what a model statement is: it yields to the statements that
  override it. Strictness is lost: a strict rule beats a conflicting defeasible rule with
  no Override, and the model resolves conflicts only by Override (without one it gives
  both). The profile writes no strength (D14), so a field would need a decision first.
- *Defeaters* (lrml:Defeater, `@strength="defeater"`) are now refused. A defeater blocks
  the opposite of its head and never concludes it, and the model has no such statement:
  read as an ordinary statement, as D7's reader did once a source was found, it would
  assert its head. So examples 8, 8b, 8c and 10 stay refused, now for this reason.
- *Keyref mergers* (5.12: a new construct "based on the referenced construct, modified
  by the attributes and/or content of the parent"). The specification does not say how
  content modifies, but example 3 shows the intent ("Constitutive Statement 2. with
  referenced body": a Rule stating only `then`). The reader now reads a Rule merger edge
  by edge (each edge it states replaces the referenced one; the rest is kept) and an Atom
  merger that states only its Rel (the arguments are kept). Any other merger is refused.
  Before, the reader ignored the keyref and read example 3's second rule with no
  conditions: a silent loss. Example 3 is now vendored and pinned.
- *A Reparation over several statements* (the Wright contract's penalty repairs two) gave
  one relation, to the first. It now gives one per penalty and statement.
- *Example 9* stays refused: statement `ps1` is a member of two Alternatives, and an
  alternative there is a collection of statements, while a model alternative is one
  statement. A bare statement reference in a Statements collection now defines no new
  statement, and both refusals say why.
- *Examples 10 and 12* stay refused: they name keys that do not exist (10 also defines
  keys twice and has defeaters), which 5.12 makes a syntactic error.

**Chains.** `tests/test_chains.py` runs model → A → model → B → model for every fixture
and every ordered pair of formats that can be read and written, found in the registry
when the tests are collected, so a new reader joins without an edit. It checks that every
place where the final model differs from the original lies inside a place that A's or
B's loss report names (a missing list or object counts as each of its parts), that a
second run gives the same texts, fragments and models, and, across two processes with
different hash seeds, the same outputs. Among `json`, `legalruleml`,
`legalruleml-compact` and `l4` every chain passes. The readers being written now (Lean,
s(CASP), Catala) fail it; the reasons are in my report to the maintainer, and two of them
need constructs: the base and a statement's provenance (`system_source`, `ref_id`,
`prefix`) are named by no construct, so no writer can report their loss.

(Decided 11 December 2026.)

## D17. s(CASP) reader (amends D11) (superseded in part by D20)

`panformal -f scasp program.pl -t …` reads s(CASP) into the model. The modules are
`src/panformal/formats/scasp_syntax.py` (tokens and terms), `scasp_read.py` (the entry
point and panformal's own vocabulary) and `scasp_rules.py` (hand-written programs);
`scasp.py` registers the reader and imports it on first use, so `import panformal` stays
cheap.

**Approach: a Python reader for Prolog terms.** I looked at two options. The `scasp`
executable can print a program back (`--code`), but only after its own compilation: it
adds a dual `not` rule for every predicate and drops the comments, so provenance would be
lost, and the reader would need SWI-Prolog and the pack at run time. A
Python tokenizer and operator-precedence parser for standard Prolog needs no binary and
refuses precisely. It reads what SWI-Prolog's reader reads that a rule needs: names,
variables, numbers (`0'c`, `0x…`, floats, negative literals), quoted atoms with the ISO
and SWI escapes (`\xHH\`, octal, `\uXXXX`, `\n` and the rest, `''`), strings, back-quoted texts,
`%` and `/* */` comments, lists, `{}` terms, and SWI-Prolog's default operator table
plus the operators the pack adds (`not`, `::`, `#`, `pred`, `abducible`, `include`, `#=`
and the rest, from `prolog/scasp/ops.pl`). Text that is not Prolog is refused with its
line. The checker tests run `scasp` on every refused program to show it is s(CASP) that
loads; two refusals (`;` and a variable as a goal) are not s(CASP) at all, as the solver
itself reports, and are tested apart.

**Two kinds of program.** A program with a `statement/2` fact of one of the writer's
kinds, a `reading_of/6` fact or `source(same_as, _)` is panformal's own output; any other
program is hand-written.

**Panformal's own output.** The writer's facts are structured data, so the reader reads
them: `source/2`, `party/3`, `kind_of/2`, `term/3`, `input/3`, `refers_to/2`,
`statement/2`, `as_drafted/2`, `owed_to/2`, `action/2`, `object/2`, the time facts,
`relation/4` and `reading_of/6`, with `padded(' … ')` undone. The bearer is the first
argument of the `must`, `must_not`, `may` or `entitled` rule. Conditions and requirements
come from the clauses for `met`/`cond` and `requirements_met`/`req`: told-true clauses
where there are any (one clause is an `and`, several an `or`), else the told-false ones,
which are their dual. The breach a reparation adds to its trigger is taken off again.
`closed` is the clause `-applies(S) :- -met(S)` (after a reading's guard). A statement's
key is its atom with the exact key from its header comment, or from a relation or
reference target that names it, since the atom turns `_` into `-`.

Then the reader writes the model it read and compares the code, clause by clause, without
comments and `#pred` lines (which are words made from the model). A clause the writer
would not make is refused with its line: an edit that the facts do not account for (a
kind changed without its rules, a rule removed or added) is never read by guesswork, and
nothing in a program goes unread. An edit the writer would make from the edited facts,
such as new words in `action/2`, reads. When the header names another output version,
the refusal says so.

Comments in the writer's regular form are read back as provenance, as the coverage
table's `partial` entries allow (D11): the source link before a fact
(`ref_id[, system_source]: "quote"`), the statement header and `Jurisdiction:` line, and a
term's `Defined in` and `Used in` lines. Comments are never needed for structure: with
every comment removed, each construct the table marks `full` still comes back (a test
checks every fixture), though a relation the text states then lacks its quote and the
model fails validation.

**The writer, output version 4.** Two things in version 3 could not be read back. It
wrote a statement's overrides before its reparations, so their order in the model was
lost; it now writes relations in the model's order. It left out a quote's `prefix`; the
provenance comment now ends `(after "prefix")` when there is one. Every fixture's
expected output was regenerated; only the version in the header and those lines changed.

Round trips: for every fixture and the kitchen-sink document, model → s(CASP) → model →
s(CASP) is byte-identical, and the model read back equals the original except for `base`
(the writer does not carry it) and one thing in provenance: a condition used in several
places is one input, which keeps its first occurrence's source, so later occurrences come
back with that source (eight fixtures). No construct names an atom's `ref_id`, so the
chain tests see this; the fix belongs in `constructs.py` (D19 says the same).

**Hand-written programs: the subset.**

- Clauses `H :- B1, …, Bn.` and facts `H.`, where H is a predicate or its classical
  negation `-p(…)`, and each Bi is `p(…)`, `-p(…)`, `not p(…)` or `not -p(…)`.
- Arguments are variables, atoms and numbers only.
- `#pred H :: 'text'` gives words; `#pred not p :: …` is read and ignored (the model
  words negation itself). `#abducible p(…)` marks an input. `#show` is ignored.
- Directives `module/2`, `use_module/1,2`, `style_check/1`, `set_prolog_flag/2`,
  `dynamic/1` and `discontiguous/1` are ignored; queries `?- …` are tests and skipped.

Refused, with the line: arithmetic and comparisons (`is`, `#>=`, `\=`, `<` and every
other operator built from symbol characters), lists, strings, a compound term as an
argument (structured data or a sentence about a sentence), cuts, `assert` and `retract`,
any built-in the program does not define itself (`member`, `findall`, `forall`, …),
`;` and `->`, global constraints (`:- Body.`), `#include` and every other `#` directive,
grammar rules, a variable or number as a goal, and `not -q` on an input (whether q has
not been told false, which the model cannot say).

**Mapping (hand-written).**

| s(CASP) | model |
|---|---|
| a clause | a constitutive statement, no bearer; its action is the head in its `#pred` words (`@(X)` and `@(X:type)` filled with the arguments, spaces collapsed), else the head as written |
| the body | its conditions: one literal, or an `and` |
| the only clause for its predicate, not abducible | `closed`: s(CASP) proves `not p` exactly when the body fails |
| a literal of a predicate that clauses define | a `holds` atom for each clause whose head unifies with it (an `or` if several); `not` adds a `neg` |
| a literal of a predicate no clause defines, or abducible | a `fact` atom (both, as an `or`, for an abducible predicate with clauses) |
| `-q` or `not q` on an input | `neg` of the atom |
| `p :- not q.` with `q :- not p.`, each the only clause for its head, same arguments | p is a `judgement` atom, q its `neg`; neither is a statement |
| `not ab(…)` (or `ab_…`) in a body, `not -p(…)` in a rule for p | taken out of the conditions; each clause defining the literal overrides the rule (`inferred`) |

Keys: the predicate's name (characters outside `[A-Za-z0-9_.-]` made `_`, `p_` before a
name that does not start with a letter, `neg_` before a classically negated head), with
`.1`, `.2` … when a predicate has several clauses and `_2` on a clash.

**Filling what s(CASP) does not say.** The source is the digest of the program's text
(`ni:///sha-256;…`, RFC 6920), as for L4 (D14); each statement's source is that IRI with
no citation or quote. Relations are `inferred`: no quote states them. Nothing in s(CASP)
marks open texture, so an input is a `fact` unless the program leaves it to a choice in
an even loop, which is how s(LAW) (Arias et al., arXiv 2401.14511) models discretion and
vague concepts. `#abducible` marks something supplied from outside, a `fact`: the solver
may assume it either way, but it is not a standard someone weighs.

**Limits.** The model has no variables: a variable stays in the words (`X is a bird`), so
the link between its occurrences is carried only by its name. Every hand-written
statement is constitutive; a predicate called `must_not` is not read as a prohibition by
its name. Under s(CASP), `not q` on an input is true when nobody supplied q; the model's
`neg` asks for q told false, which is stricter. A program that proves both p and `-p` has
no model in s(CASP); the reader does not look for that. A literal no clause head unifies
with is an input. Even loops other than the two-clause form, and `#pred` texts for
compound patterns, are read as ordinary rules or ignored.

**Examples.** Six published programs are vendored unchanged under `tests/scasp-examples/`
(Apache-2.0; sources and commits in its README), with what the reader makes of each
pinned: from the s(CASP) pack, `birds.pl` and the Logical English contract
`minicontract-scasp.pl` read, and `loanwithcure-scasp.pl` (`#>=`) and
`citizenshiptrust-scasp.pl` (a sentence as an argument) are refused; from the Rule 34
encoding (smucclaw/r34_sCASP), `test3_abducible.pl` reads and `r34.pl` is refused
(`#include`). I found no published s(LAW) program files, and Blawx (MIT) keeps its
examples as Blockly workspaces in YAML, not s(CASP), so neither is vendored.

(Decided 11 December 2026.)

## D16. Catala reader (amends D10) (superseded in part by D20)

`panformal -f catala rules.catala_en -t json` reads Catala (English dialect) into the
model. The modules are `src/panformal/formats/catala_syntax.py` (the literate file, the
lexer and a parser for a subset of Catala 1.3.2's surface syntax) and `catala_read.py`
(syntax to model); `catala.py` registers the reader and imports it on first use, so
`import panformal` stays cheap. Like the L4 reader (D12) it is a Python parser for a
documented subset, not a call to the `catala` binary: Catala has no export of its syntax
tree, and the reader should not need OCaml at run time. The grammar, the keyword phrases
and the operator priorities follow `compiler/surface/parser.mly` and `lexer.cppo.ml` at
the 1.3.2 tag; `and`, `or` and `xor` mixed without brackets are refused, as Catala
refuses them.

**Computation: read the rule-shaped part, refuse what depends on computation.** Much of
a Catala program computes money, numbers and dates. The model holds rules, not values,
so:

- every scope output must be a `condition`, a `boolean` or an enumeration. An output of
  any other type (money, integer, decimal, date, duration, list, structure) is refused
  with its line: "`income_tax` is an output of type money; the model holds rules, not
  computed values";
- a condition may compare inputs (and their fields) with constants, with arithmetic
  inside the comparison. Such a comparison is a `fact` atom whose words are the Catala
  text, whitespace made single (`firm.turnover <= $1,000,000`, `today < firm.founded + 2
  year`): a supplied fact decides it, and the words say exactly which. A comparison
  that reads a value the program computes (an internal money variable, say) is refused,
  naming that variable;
- an internal variable of a computed type that no output uses is not read: nothing the
  reader returns depends on it.

The other choice, refusing any file that computes anything, would refuse every Catala
program in the examples repository. The declarations are checked even when a later code
block holds syntax outside the subset, so a file that computes values is refused for that,
at its first such output, rather than for a test scope at its end.

**The subset** (anything else is refused with its line):

- literate files: headings, law text, `catala` and `catala-metadata` blocks; other fenced
  blocks are law text. `>` directives (modules, `Using`, `Include`) are refused;
- `declaration enumeration` (constructors with content only where no statement uses
  them), `declaration structure`, `declaration scope` with `input`, `output`, `internal`,
  `context` and `input output` variables of a type or `condition`. Scopes marked
  `#[test]` are skipped. Refused: sub-scopes, states, variables that depend on
  parameters, top-level declarations other than the writer's (below);
- `scope S [under condition c]:` with `definition` and `rule` items, `label`,
  `exception` (to a label, or to the unlabelled definitions); a scope-wide condition is
  added to each item's own;
- expressions: `and`, `or`, `not`, comparisons, `+ - * /`, `contains`, `with pattern C`
  (without a bound variable), field access, brackets, literals (booleans, numbers,
  percentages, money, dates, durations), constructors. Refused in a condition: `if … then
  … else`, `match`, `xor`, function calls, list operations (`exists`, `for all`, `map`,
  `sum` and the rest), `let`, scope calls, structure values, assertions, date rounding,
  definitions of a context variable or of a sub-scope's variable.

**Mapping.**

| Catala | Model |
|---|---|
| a `condition` or `boolean` output, or an internal one with more than one definition | one constitutive statement, keyed by the variable's name (characters outside `[A-Za-z0-9_.-]` become `_`; a clash adds `_2`) |
| its base definitions: `rule v under condition c consequence fulfilled`, or `definition v under condition c consequence equals true` | `if` = the OR of the c |
| a `condition` (false when no rule applies), or a base `equals false` | `closed` |
| a `boolean` with no default (Catala stops with an error when nothing applies) | an open `if` |
| `definition v equals e` | `if` = e, closed |
| exceptions that only fill in a default of false (or the writer's `Unknown`) | part of `if` |
| any other exception | a statement of its own, keyed by its label (else `<v>_exception`), action `<v> is <value>`, which overrides the statements of the label it is an exception to |
| an enumeration output | one statement per definition, keyed by its label (else `<v>_<C>`), action `<v> is <C>`; exceptions override as above |
| a boolean internal with one plain definition | read in place where it is used, as L4's WHERE is |
| a boolean or `condition` input, a boolean field | an atom; `fact` unless the input's docstring begins "judgement" (or "A judgement") |
| a comparison or `with pattern` test of inputs and constants | a `fact` atom, its words the code |
| a statement variable used in another's condition | a `holds` atom to that statement; `v with pattern C` on an enumeration output is a `holds` atom to each statement that gives C |
| `not`, `and`, `or` | `neg`, `and`, `or` (a run of one operator is one junction) |
| the heading above the block that defines a statement | `ref_id`; the law text between it (or the previous block) and the block is the `quote` |

**Filling what Catala does not say.** The source is the IRI on a `Source: <IRI>[, <date>][,
<language>].` line before any code (the writer's header), with the first level-one
heading as the title; otherwise a named-information URI of the text, as D12 and D14 do.
Every statement is constitutive (`modality` null, no bearer): Catala has no deontic
modalities. The action text is the variable's name. Relations are `inferred` unless a
writer's note quotes them (below).

**The writer's own files.** When a file declares the writer's `Answer` enumeration and
`all_of`, `any_of` and `negation` exactly as the writer does (compared token by token),
the reader also reads the writer's shapes, all from the code and its docstrings, which
are Catala `Doc` attributes, not comments:

- `Answer` is a boolean: `Yes`, `No`, `Unknown`; `x = Yes` is x; `all_of`, `any_of` and
  `negation` are and, or and not. A base of `Unknown` with an exception `Yes` under c is
  open conditions c.
- `<s>_requirements`, `<s>_bearer`, `<s>_counterparty` outputs are s's requirements,
  bearer and auxiliary party; duration and date outputs named after s and a time kind
  (`_deadline`, `_until`, `_due`, `_from` …) are s's time items, with the Catala literal as
  paraphrase (a week comes back as seven days). The `Party` enumeration gives the roles
  (key and label from the constructor's words) and `kind_of` their parents.
- An exception that gives No when `<o>_applies` or `<o>_unopposed` is Yes, its Unknown
  twin, and a cycle's definition of equal priority are an override from o.
- An input's docstring gives its kind ("A judgement", "A reference: decided by `x`"), its
  exact words (the JSON string line) and, when there is exactly one `From` line, its
  source. With several, the code does not say which use is which, so none is given.
- A heading `<provision> (<key>)` gives a statement its key when the writer would name
  that key the statement's variable.

From `#` comments the reader takes only provenance in the writer's regular form, as the
brief for readers allows: `Action from`, `Relation from` (after the `Overrides` note it
belongs to, for an override the code carries), `Defined in` under a party, and `The law
text exactly`. It never reads a modality, object, term, reparation, jurisdiction,
paraphrase or alternative from a comment.

**Round trips.** For every fixture and three made-up documents (the writer tests' kitchen
sink, a document of reserved words and a cycle of overrides), model → Catala → model
gives back, statement by statement and by key, everything the writer's table marks
`full`: constitutive statements, conditions (shape, `neg`, atom kinds, words and
targets), `closed`, dates, the role hierarchy, and also each statement's own quote and
its bearers by constructor. Catala → model → Catala is not byte-identical for the
writer's output, and cannot be: the modality, the action text, objects, terms,
reparations, alternatives and jurisdictions are comments (D10 says so), and the reader
reads none of them. Instead the tests check that the reader's model of the writer's
output is a fixed point: writing it and reading it again gives the same model.

An ambiguous statement comes back as what its code is: the statement, defined as its
primary reading (a `holds` atom, closed), and each reading as a statement of its own. An
override by the primary reading comes back as an override by the statement.

**Changes to the writer's table (amends D10).** Three entries claimed more than a reader
can get back from the code, and are now `partial`: `source.quote` (only a statement's
quote is law text; the others are JSON strings in comments and docstrings, and the quote
of something the code does not carry, such as an object or a reparation, cannot come
back), and `bearer` and `auxiliary_party` (the constructor comes back; the role's key is
a comment). The output is unchanged, so the output version stays 3; the pinned reports
were regenerated.

**Examples.** Seven files from the CatalaLang/catala-examples repository (Apache-2.0),
the New South Wales community gaming rules, are vendored unchanged under
`tests/catala-examples/` with their models pinned: each reads as one statement,
`authorized`, whose conditions are comparisons of money and counts, enumeration tests
and boolean fields, through internal booleans read in place. Two more are pinned as
refusals: `section_132.catala_en` (US tax code, Apache-2.0) and the book's
`tutorial_end_2_2.catala_en` (CC BY 4.0), both for outputs of computed types. The
README there has the sources, commits and licences. Every refusal test input, the
hand-written test file and every vendored example pass `catala typecheck --no-stdlib`
with Catala 1.3.2, except one input that calls the writer's `negation` without declaring
it, which is refused before that matters.

**Limits.** Statements are constitutive and named after variables, so a reading of
hand-written Catala needs a person to add modalities and wording. A statement's quote is
the law text just above its definition's block, which for a rule at the end of a list is
only the last item. The tests in `test_chains.py` (D19) fail for chains through Catala,
for reasons a reader cannot fix alone: no construct names the base, the action text, a
source's `ref_id`, `system_source` or `prefix`, so their loss is never reported; the
writer moves a duty's time standard into its requirements; and the ambiguous
statements' readings, as statements of their own, move the statements after them.

(Decided 11 December 2026.)

## D20. Loss reports name every place: base, citations, chains (amends D8 to D12, D14 to D19)

D19's chain check found differences that no loss report could name, so a writer could
lose them silently. The rule is now: carry it exactly, or report it. Never lose it
silently.

**New constructs** (`src/panformal/constructs.py`), in LegalRuleML's terms (D13):

- `base`: the reading's own IRI, the `xml:base` of its profile document. Its place is
  `base`.
- `association` replaces `source.quote`. It is the whole source link, the
  `lrml:Association` that applies a LegalReference (the source's IRI, `refIDSystemSource`,
  and the citation, `refID`) and the quote with its `prefix` to a part. Its place is the
  link, `….source`, so losing `ref_id`, `system_source` or `prefix` is reported where it
  happens. I chose this over a separate citation construct because in every writer the
  citation and the quote travel together (a LegalRuleML Association and selector IRI, or
  one comment), so one construct says it once.
- `action`: the words of the action. Its place is `….action.text` (the action's own
  source is an `association`). Catala names an output after the key and keeps the words in
  a comment; L4 joins the object onto the action's constructor.
- `description` (decided by the maintainer): words for people describing a statement as
  a whole, as L4's `@desc` and the `BECAUSE` of `BREACH BY … BECAUSE` give them. It is an
  optional statement field in the model and the JSON schema, and in the profile the
  `lrml:Comment` on the statement's `ruleml:Rule` (PROFILE.md 7.1, 11 and 16). The
  statement's own Comment is not used, because on a reading it is the answer. By D14's
  comment rule it is words, never structure; no checker rule needed it.

`alternatives` now has the ambiguous statement itself as its place, `statements[i]`, not
`statements[i].alternatives`: its question is part of it, and a format without
alternatives gives the statement back as some other shape of statement. A test checks
that every field of every fixture, keys and the profile version aside, lies inside the
place of some construct.

**The chain rule is strict and keyed** (`tests/test_chains.py`).

- Statements, roles and terms are compared by key, not by position. A statement given
  back with the key of one of the original's readings is compared with that reading.
  Items left unmatched on both sides are paired in order (a key that changed); an item
  left over on the reading side was added, and no report can name it.
- Each leg answers to its own report. A difference introduced in model → A → model must
  lie inside a place A's report names. A difference introduced in the second leg,
  measured against the model after the first leg, must lie inside a place B's report
  names. Before, a difference anywhere could hide behind either report.
- The L4 code alone is checked too: with panformal's `-- panformal-model:` comments
  deleted, every change must still be one the L4 report names, for every fixture and
  three made-up documents.

With this, all 1,008 chains (28 fixtures, 36 ordered pairs of the six readable formats)
pass, with no skip.

**Coverage tables.** Each writer's level and note now say what a reader can get back
from its output, and nothing more:

| Writer | base | description | action | association |
|---|---|---|---|---|
| json, legalruleml, legalruleml-compact | full | full (the Rule's Comment) | full | full |
| lean | none | partial (a doc comment paragraph) | full | partial (comments; `prefix` not written) |
| scasp | none | full (`description/2`) | full | partial (comments; a condition used in several places keeps its first use's source) |
| catala | none | full (a JSON string line in the output's docstring) | partial | partial |
| l4 | partial (only panformal's comment) | partial (`@desc` lines) | partial (object joined) | partial |

Other changes, each found by the chains:

- *s(CASP)* wrote a constitutive statement without its bearer, so the Catala reader's
  bearers were lost silently in a Catala → s(CASP) leg. A `bearer/2` fact now carries
  it.
- *Catala* moved a duty's time standard into its requirements as the judgement
  `<key> is done <words>`, and the reader left it there. The reader now takes each such
  conjunct back out as a time standard (its reason, a comment, does not come back: it
  reads "a standard with no number, which Catala holds as a judgement in the
  requirements"). The writer now does this for a constitutive statement too, since the
  reader cannot see the modality; no fixture has one, and without it the reader's model
  was not a fixed point. The `requirements` and `time.standard` notes say so.
- *L4, code alone.* The reader does the same for the time standard in PROVIDED; reads
  the writer's placeholder party `no stated bearer` as no bearer, adding no role
  (`no_bearer` is now full); and a constitutive statement with requirements and no
  conditions now gets an `applies` rule (always true), so its requirements are not read
  as conditions. The `requirements` note no longer says the two cannot be told apart.
- *LegalRuleML.* A document with no base gets one derived from its content (D14). That
  base says nothing the content does not, so the reader now drops it when it equals the
  one derived from the rest; a reading that comes back from Lean, s(CASP) or Catala and
  goes through LegalRuleML no longer gains a base. A document whose own base happens to
  equal its content's digest loses it on reading, and writing derives the same one again.
- *What was not a bug.* D19 saw s(CASP) change a relation's type and target. It was the
  positional comparison: Catala gives each reading back as a statement of its own, which
  moved every later statement, so the old check compared one statement's relations with
  another's. Compared by key, s(CASP) carries relations exactly. The remaining Catala
  differences in relations (order, `inferred`, reparations) lie inside places its
  `override`, `reparation` and `inferred` entries name.

**Still lossy, now reported:** every base through Lean, s(CASP) and Catala; every source
link through Lean (the prefix), s(CASP), Catala and L4's code; Catala's action words,
modalities, objects and readings (the readings as statements of their own, reported at
the ambiguous statement); a time standard's reason through Catala and L4's code; L4's
`@desc` for a description with runs of whitespace or control characters; the party of
`BREACH BY p` with no `BECAUSE` when p is the rule's own party (it says what the model
implies).

**The L4 comments stay** (the maintainer's decision, against D19's recommendation). The
`-- panformal-model:` comments let panformal give back the exact model from its own L4
output, which is what a panformal user converting through L4 needs, while the coverage
table now describes what the L4 code itself carries, which is what an L4 user needs.
Every L4 entry that is not `full` ends "panformal's own comment gives it back exactly",
so one report serves both. The code-only chain test keeps the table true of the code.

**The L4 reader and description.** A rule's `@desc` lines are its statements'
description (joined by new lines), and `BREACH BY p BECAUSE "r"` adds a line
`Breach by p because r` (no line when there is no reason and p is the rule's own party).
BREACH itself stays what D19 decided: the end state of a duty that is not met, not a
reparation. The L4 writer writes a description as one `@desc` per line. Other readers
fill it where the mapping is clean: the Catala reader from a hand-written output's
docstring; the Lean reader from a prose paragraph of a hand-written statement's doc
comment that is not a quote, `Defined in`, `Used in` or `Jurisdiction:` (D18 ignored
them). The s(CASP) reader does not: a `#pred` text is already the action's words, and
reading it twice would make the description a copy of the action.

**Two fixtures carry a description** (`gdpr-art33-1`'s `art33-1` and
`uk-theft-act-s1-s4`'s `s1-1`), my own words for people, not quotes, so every writer and
checker sees one. The writers whose output changed have new output versions: L4 6, Lean
3, Catala 4, s(CASP) 5, LegalRuleML 5. Every expected output was regenerated; for the
other 26 fixtures only the version lines changed, and the reports changed for the new
construct names and notes.

**Vendored LegalRuleML from other tools is removed** (see D19).

(Decided 11 December 2026.)

## D21. Reading reports its losses; profile 0.2 (amends D4, D7, D14, D15, D19, D20)

An independent review (work/review-codex-1.md, points 1, 2, 4 and 5) found that a
reader could lose part of its input with nothing said, and that the profile gave some
native LegalRuleML constructs stronger meanings than a reading supports. This section
records what changed. The profile version is now 0.2.

**Import entries.** Loss reports covered only writing: a writer's coverage table
names what it cannot carry, but a reader returned a model and nothing else. Now every
reader takes an `ImportLog` (src/panformal/report.py) and logs what it cannot carry, or
carries only approximately, as an `ImportEntry`: the construct in the input format's
own terms (`lrml:FactualStatement`, `L4 #EVAL`), its place in the input (a line, and for
XML an XPath over the input as written, taken before the compact form is made), and
what happened to it.

- `panformal.read_with_imports` returns the model and the log; `convert(...,
  imports=log)` puts the entries first in the report's `lost` and `approximated`, marked
  `"stage": "read"`. So the exit codes of D4 cover the whole conversion. A writer's
  entries are unchanged, so no pinned report changed shape.
- **Strict mode** refuses instead (`ImportRefused`, a ValueError listing the entries).
  `panformal.read` is strict: a caller that wants a model with nothing said either gets
  the whole input or an error. The CLI is lenient by default, reports the entries and
  exits 3 or 4; `--strict` refuses (exit 1). `panformal validate` prints them.
- A `Format.reader` now takes `(text, log)`. A plugin reader must take the log too.
- Words for people (XML comments, `lrml:Comment` and `lrml:Paraphrase` on a foreign
  document, source comments in other formats that are not in a writer's regular form,
  L4 section headings) are not logged, as 5.14 says of Comments.

**A document that claims the profile is checked when it is read.** Its root typed
`pf:Document` claims the profile, so the reader runs C1 to C25 first. In strict mode a
broken rule refuses the document, with every rule it breaks; otherwise each one is a
`lost` entry (`panformal profile C14`, its line and key) and the profile reader goes on,
refusing only if it cannot read the document at all. The review's case, an unknown
`Rule/@style` in the gdpr-art8-child-consent reading, used to read as an open rule with
exit 0; it is now refused, or read with a C14 loss and exit 3. A document that claims
another profile version is still refused. The cost is an XSD validation per read; the
tests cache each fixture's model once per session.

**Foreign LegalRuleML** (src/panformal/formats/legalruleml/_read_foreign.py) now logs:

- every element with no model form: FactualStatement (the OASIS example 3's `fact1`),
  Authority, Jurisdiction, Agent, Figure, Reference, a Role that is not a party, and a
  Context's appliesStrength and appliesModality. A document with no statement the model
  can carry (the OASIS examples 2, 4, 6 and 7, which hold only metadata) is logged as
  such, at the root;
- strength: StrictStrength is `lost` (a strict rule beats a conflicting defeasible one
  with no Override, which the model cannot say), DefeasibleStrength `approximated` (D19:
  a model statement is defeasible, but the model has no strength to say so);
- every condition that is not an Atom, a non-empty And or Or, or a Neg with one
  formula: still read as one fact in words, as D7 decided for Naf, but now
  `approximated`. That covers Naf, a data value used as a condition (`<Data>true</Data>`,
  found in a published encoding), a deontic inside a condition and an empty And or Or;
- deontic content that is not an atom, or an And of an atom and requirements, such as a
  negated obligation (`Neg(red)`, found in a published encoding): read as the words, and
  `lost`, since the statement's meaning changes;
- per rule, variables (read as their names: a rule over every value becomes one
  proposition), predicates named only by an IRI (read as its last segment) and slots
  other than Bearer and AuxiliaryParty (`lost`);
- a TemporalCharacteristic other than Applicable with Starts or Ends at a dated Time
  (before, any status was read as "applicable"), a second source for one target, an
  Association applying more than one act or provision, an Override or Reparation that
  names no pair, and Alternatives (the first member is read as primary, which
  LegalRuleML does not say).

An `lrml:Violation` that is the whole antecedent, or a conjunct of a top-level And, is
now read as a reparation of the statement it names: the OASIS example 3 writes one so,
and it is how the profile now writes reparations (below). One that names a key not in
the document (example 3's `#ps0`) is logged and read as a fact, as before. The pinned
OASIS examples pin their import entries too (`*.imports.json`); their models changed
only in `profile_version`.

**The SuborderList splitter was right.** The review says it "invents adjacent
reparation links where OASIS requires violation of all preceding norms". 4.2.3.2: "an
element holds in the list only if all the elements that precede it in the list have
been violated". The reader makes element k a reparation of element k-1. In the model a
reparation applies on the breach of its target, and a breach presupposes that the
target applies (the s(CASP) writer's `breached(a) :- applies(a), …`); element k-1
applies only on the breach of k-2, and so on. So "k-1 breached" entails "all before k
breached", and the chain says what 4.2.3.2 says. One case did not hold: a Permission or
Right cannot be violated, so 4.2.3.2 says an element after one never holds, which the
model cannot say. The reader now refuses a SuborderList with an element after a
Permission or Right. A test pins the chain for three obligations.

**Reparation (profile 8.2).** OASIS gives Reparation violation-triggered sanction
semantics, and a PenaltyStatement holds only deontic formulas. The 0.1 profile pointed a
PenaltyStatement at the remedy's deontic and left the remedy's conditions in the
remedy's own rule, so a consumer following the native link granted the remedy on any
breach (Consumer Rights Act 2015 s 24(5) after a breach of s 9(1) alone); and the
remedy's own rule, with no breach in it, asserted the remedy with no breach at all.
Decided:

- every remedy is an ordinary rule whose antecedent is its own conditions and the
  breach: an `lrml:Violation` naming each repaired statement (an Or of them for
  several), keyed `re-<j>[.<k>]-<s>` as the relation was, with `pf:Inferred` and the
  provenance on it. The schema allows a Violation wherever a formula stands, and the
  OASIS example 3 uses one in a rule's `if`;
- a native ReparationStatement and PenaltyStatement are written as well only where the
  penalty is the whole remedy: a deontic remedy with no conditions of its own, no date of
  application, no Override naming it, repairing only obligations and prohibitions of the
  document. They repeat the Violations (`rn-` keys) and the checker holds them to it
  (C21). No fixture has such a remedy; the tests build one. A constitutive remedy never
  has a PenaltyStatement, since a penalty is a deontic formula (4.2.3.2).

**Timing (profile 7.2).** `[FOR](A ∧ period)` forbids A and the period together; it
does not say the period is when A happens. RuleML ties a time to an atom only through a
shared argument (the specification's 6.2 example shares `year` between `earned` and
`reported`). So content with time items is now `Exists occurrence (...)`: the action
atom's first argument and every time item's first argument is that one variable. A
native consumer now reads `[OBL] ∃e (notify(e) ∧ pf:deadline(e, …))`: the deadline is
a property of the same doing of the action. What it still cannot do is evaluate
`pf:deadline` (bound, comparator, beginning, convention) without the profile; section 14
says so. Qualifiers stay strings, which section 14 now says too.

**Quotes (profile 4).** The W3C Note combines a selector "with the IRI of the Source",
so a selector on the act's IRI selects in the whole act. A quote's selector is now on
the provision's own IRI where the profile can derive one from the act and the citation:
ELI `…/art_N[/par_M]/oj` for an EU act as published in the Official Journal (the
Publications Office's example is `/art_1/par_2/oj`), and the legislation.gov.uk
identifier URI `…/section/N/x/y` (or regulation, article) for UK law, every one of which
the fixtures use was checked against the publisher's XML. Any other citation (points,
subparagraphs, "introductory words") keeps the act's IRI: 820 of the fixtures' 1,033
quotes now select in their provision. The LegalReference stays and is where the reader
takes the act from. Versions: an EU `/oj` IRI is the Official Journal text the fixtures
quote, which their source.md records; a UK `id` IRI is unversioned, because source.md
records a point in time, not a version IRI, and the version stays in
`eli:version_date`. The Note also says fragment identifiers are per media type and
should be registered; section 4 now says the profile uses the IRI as a name for the
words.

**Interoperability (profile 14).** The table now says, construct by construct, what a
LegalRuleML consumer that does not know the profile can infer and what needs the
profile. In particular: a consumer that ignores `@type` on an Operation may read a
judgement as an ordinary fact; an RDF-aware consumer gets the register's facts as
triples only through a mapping from atoms to triples that nothing defines; and with it,
`rdfs:subClassOf` between Role IRIs gives the class hierarchy but not that a duty
borne by a parent role binds a child role, because a Bearer slot names the role, not a
filler.

**Base.** D20 dropped a base equal to the content's digest on reading, so a stated base
that happened to equal it was lost, and `base` was not `full`. Now a stated base is
always kept. When the writer derives the base (the reading has none), the register says
so with `pf:derivedBase(<base>)`, and only then does the reader drop it; a document that
says so of a base that is not its content's digest is refused. `base` is `full` and
exactly recoverable.

**The other readers.** Each takes the log, refuses or logs, and is otherwise unchanged
(a later audit will go through them):

- L4: `#EVAL`, `#ASSERT`, `#CHECK`, `#TRACE` and `#EVALTRACE` (tests, not rules) are
  `lost`; a `WHERE` definition read in place is `approximated` (its name is lost).
- Lean: `theorem`, `example` and `#` commands (proofs and checks, not data) are `lost`.
- Catala: a `#[test]` scope is `lost`.
- s(CASP): a `?-` query is `lost`; a hand-written program with variables is
  `approximated` once, at the first clause that has one. Entries are logged after the
  program is read, so a refusal comes first.

Not yet logged, found by a survey of the four readers and left for the audit: in L4, a
DECLAREd type that names no party and no action, a REFUSE reason, `@export`, `@nlg`
other than the last, later `@ref`s and an ASSUME nobody uses; in Lean, prose in
comments the writer's forms do not cover and definitions a Document does not reach; in
Catala, local definitions inlined (their names), heading hierarchy, docstrings and
attributes on declarations and fields, unused inputs and computed internals, and a
comparison read as words; in s(CASP), `#pred` lines on the vocabulary route, type
annotations, `#show`, and `not ab(...)` read as an override.

**A writer defect the read-time check found.** In a rule's `then`, the LegalRuleML 1.0
schema allows only atoms in a conjunction. The 0.1 writer put a `pf:Judgement` Operation
there for a constitutive statement's time standard or judged requirement, which only
models read back from Catala have (Catala reads every statement as constitutive). Nobody
noticed, because nothing validated on reading; with the check, 32 Catala to LegalRuleML
chains were refused. Now, in a constitutive `then` only, a time standard is a bare
`pf:standard` atom and a judged requirement atom is typed `pf:Judgement` by a register
fact, `rdf:type(<atom IRI>, pf:Judgement)` (PROFILE.md 7.2, C12). Every fixture, through
every writer and back, now writes conforming LegalRuleML that reads back exactly. A Neg
or Or in a constitutive statement's requirements would meet the same schema limit; no
reader produces one today, and the read-time check would refuse or report it.

**Migration.** Each fixture's reading.lrml was written again by the new writer from its
pinned JSON model (`expected/json`, the model before the change, with `profile_version`
set to 0.2). Each conforms to C1 to C25, reads back to that same model, and writes back
to the same bytes. The changes in every reading.lrml are the four encodings above and
the version IRI. Expected outputs, one by one:

- `lean`, `catala`, `scasp`: byte-identical, every fixture.
- `json`: only `"profile_version": "0.2"`. Output version 1 to 2.
- `l4`: only the version in the `-- panformal-model:` comment and the writer's version
  line. Output version 6 to 7.
- `legalruleml-compact`: the profile changes, as reading.lrml. LegalRuleML output
  version 5 to 6.
- every `report.json`: only `writer_version`, for those three writers.

The pinned models of the vendored examples (tests/*-examples, tests/schemas) changed
only in their `profile_version` line, edited in place.

(Decided 11 December 2026.)

## D22. A statement's scope; strict chains; `full` claims audited; profile 0.3 (amends D8 to D11, D14 to D17, D20, D21)

Round 2, part 1. Three jobs: closure within a scope, a stricter chain test, and making
every `full` in every coverage table true.

**Scope (SPEC 2.2, PROFILE.md 6.1).** The fixture review (work/review-fixtures.md) found
`closed` wrong in five readings (Theft Act s 4(2), GDPR Art 8(1) and 17(3), AI Act Art
6(3), Late Payment Directive Art 3(1)): each closed statement's if-part mixes the general
trigger with the decisive test, so where the trigger is absent the model negates the
conclusion, which the law does not say. "Only if" is usually closed only within a scope.

- *Model.* A statement has an optional `scope`, a condition tree like `if` and placed
  before it. The statement holds when the scope and the if-part both hold. The scope is
  always open. In Belnap's terms, with s the scope's value and c the if-part's (true
  where either is absent), a statement has evidence for it when s and c both do, and a
  closed one has evidence against it when s has evidence for it and c has evidence
  against it; an open one never has evidence against it. So a closed statement is false
  only where the scope holds and the conditions fail, and neither where the scope fails
  or is unknown. Without a scope nothing changes. `closed` still needs an if-part. The
  construct is `rule.scope`, placed at `statements[i].scope`, and the atoms inside it are
  occurrences of their kinds as in `if`. SPEC section 9's open question about an
  "unless" that makes a statement false while the trigger stays open is answered by
  this: the trigger is the scope, the exception goes in the closed conditions.
- *Profile.* LegalRuleML has no place for a second, scoped rule: a prescriptive
  `ruleml:then` holds only a deontic (not its negation), and neither kind of `then` may
  hold a `ruleml:Rule`, so "if scope then (if conditions then deontic)" cannot be
  written. What validates is one rule whose `ruleml:if` is an And keyed `cn-a-<s>`: the
  scope first (condition path `s`), then the rest of the antecedent (the conditions, the
  breach of a remedy, or the And `cn-r-<s>` of both). A closed one has
  `@style="pf:closedInScope"`, a new individual, never `pf:closed`. A LegalRuleML
  consumer that ignores the style reads an ordinary rule over scope and conditions,
  which is the right open reading, and never derives falsity, so it draws no wrong
  conclusion outside the scope. A consumer of profile 0.2 refuses the document at C14
  rather than closing the scope too, which is why the style is new rather than
  `pf:closed` with a new meaning. C14 and C25 cover the new shape; C6 allows the style.
  The key `cn-a-` says which formula is the scope, as `cn-r-` and `cn-b-` already say
  which is a remedy's breach. A remedy with a scope never has a native PenaltyStatement
  (8.2): it has a condition of its own.
- *Profile 0.3.* A new term and a new antecedent shape make a new profile version. Every
  reading.lrml changed only in its version IRI; the vendored examples' pinned models only
  in `profile_version`. No fixture reading was rewritten: the five readings above are
  for the next round.
- *Writers.* Each implements the semantics exactly, and tests/test_scope.py runs each tool
  on a made-up document (`helpers.scope_document`) for seven cases of a closed
  statement with a scope:
  - Lean: `Statement.scope`, and `Belnap.within s c` in `Statement.applies`, with
    theorems that within `.true` is the identity, that outside the scope (false or
    neither) a statement is `neither`, and that a closed statement in scope whose
    conditions are false is `false`. The writer writes `scope :=` only when there is
    one, so the fixtures' Lean is unchanged.
  - Catala: a `<s>_scope` variable; with a scope the statement's base is Unknown and its
    exception, under `<s>_scope = Yes`, is the conditions' answer (closed) or Yes
    (open). An override's trigger includes the scope.
  - s(CASP): `in_scope/1` in the bodies of `applies` and of a closed statement's
    `-applies`, and in an exception's trigger; `-exception` when it is told false.
  - L4: an `<s> in scope` rule, included in the `applies` rule, and a test `IF NOT
    <s> in scope THEN REFUSE` after any override or conflict test, so an overridden
    statement still gives FULFILLED (as Catala gives No and s(CASP) `-applies`) and one
    outside its scope gives no answer. L4's left-to-right evaluation is the one known
    gap, as for conditions: an unsupplied judgement before a failed fact stops
    evaluation where Belnap gives false; the test says so.
- *Readers.* Each reads its writer's form back: the profile reader the `cn-a-` And; the
  Lean reader the field; the Catala reader the base-Unknown-and-scoped-exception shape
  in the writer's dialect; the s(CASP) reader `in_scope` clauses; the L4 reader the
  scope rule. The L4 reader also reads a hand-written `IF NOT e THEN REFUSE` before a
  rule's tests as scope e, which is what it means in L4.
- *Coverage.* `rule.scope` is `full` in json, legalruleml, legalruleml-compact, lean,
  catala and scasp, and `partial` in l4 (as `rule.if` is: two-valued, from the left;
  panformal's own comment gives it back exactly).

**The strict chain rule (tests/test_chains.py).** Before, a difference counted as
reported if any report entry named a place containing it, so the `role` entry at
`roles[i]` hid a changed `roles[i].sub_class_of`. Now:

- the changed field belongs to the construct whose place (constructs.py) is the
  innermost one containing it, and an entry must name that construct at the nearest
  place where that construct occurs. `role.sub_class_of` is now placed at
  `roles[i].sub_class_of`, not `roles[i]`, so the two can be told apart;
- an And or Or has no construct of its own; it belongs to its tree's construct
  (`rule.scope`, `rule.if` or `requirements`), at the tree's place. Where a formula's
  operator changed, what lies below it is compared with a different tree, so the entry
  that accounts for the operator accounts for it too;
- a field only the model read back has (a reader that adds a description, say) belongs
  to its own construct in that model, with its place spelt as the original numbers its
  statement;
- `alternatives` accounts for everything in its place except the inside of a reading,
  which its own constructs must account for; a dropped reading is lost whole;
- each leg reads with its import entries (D21). An import entry is placed in the input,
  so it can account for a model difference only when the reader says which model
  construct and place it falls on: `ImportEntry.model`, a new optional field, written as
  `model_construct` and `model_where` in a report. No reader sets it yet, and no reader
  logs anything when it reads a writer's own output, so today the chains pass with the
  writers' reports alone.

The made-up scope document and the awkward document below join the 28 fixtures, so
1,470 chains run (30 documents, 49 ordered pairs of 7 readable formats). What the rule
caught at once: `role.sub_class_of` through Catala and through L4's code, in
dora-art19-1 and uk-employment-rights-act-s86 (26 chains through Catala, and the L4
code-only test for both fixtures).

**`full` claims (tests/test_full_claims.py).** For every format that reads and writes,
and eight made-up documents (an awkward one built for this, the scope document, and
each format's own kitchen sinks), model -> format -> model must change nothing the report
does not account for under the strict rule. L4 is read from its code alone. A test
checks that the documents hold every construct, so every `full` is tried, and another
that each checker (Lean, Catala, L4, s(CASP)) accepts the awkward document's output. The
awkward document has keys that differ from their labels (`legal-parent`, "Parent  label
"), reserved words of each format as keys and labels, text with quotes, backslashes,
`%`, `]`, `--`, `/-`, `-/`, a no-break space, a tab, runs of spaces and a CRLF, atoms that
differ only in spacing or case, every time field, both relation kinds stated and
inferred, external targets, and condition trees with groups of one, a double negation
and a group inside a group of the same kind. Found and fixed:

- *L4 and Catala `role.sub_class_of`* (the review's case): the parent is named by its
  constructor, made from its label, and its key is a comment, so the link comes back
  naming the key the reader makes of that constructor. Lowered to `partial`, as each
  table's `role`, `bearer` and `auxiliary_party` already are for the same reason.
  Carrying keys in the code instead would rename every party constructor.
- *Catala `rule.if` and `rule.scope`*: a group of one was written as its member and so
  read back as it. The writer now writes `all_of of [x]` and `any_of of [x]`, and the
  reader keeps a list call's group whatever its length. The round-trip test had hidden
  this by normalising groups of one away.
- *s(CASP) `rule.if`, `rule.scope`, `requirements` and `neg`*: a group of one has the
  same clauses as its member, and `not not x` was compiled as `x`. A group of one now
  has a fact `one_member(<head>, and|or)` beside its clauses, and a double negation gives
  the inner negation a `cond` head of its own; the reader reads both, and its dual
  reading of a told-false clause no longer cancels a negation that a head stands for.
- *s(CASP) keys*: two keys that make the same atom (`a-b` and `a_b`, written `'a-b'` and
  `'a-b-2'`) read back as one key and an unresolved one, refusing the program. The
  reader now takes each statement atom's key from the header comment before its
  `statement/2` fact.
- *LegalRuleML*: a from_date or until with a date and a duration was written as a date
  of application, losing the duration, and failed when it had no comment. Only a date
  with nothing else is a TemporalCharacteristic (PROFILE.md 7.4 already said so).

Nothing else failed. Output versions: Catala 4 to 5 and s(CASP) 5 to 6 (their output
changes for groups of one and double negations, though no fixture has either), L4 7 to 8
and json 2 to 3 (the profile version in their output), LegalRuleML 6 to 7. Lean stays at
3: it writes `scope :=` only for a statement that has one, which no earlier valid document
did. Every expected output was regenerated and the diffs reviewed: the version lines,
`profile_version` and the conformsTo IRI, and new approximated `role.sub_class_of`
entries in nine Catala and nine L4 reports.

**For the maintainer.**

- Groups of one and double negations mean the same as their member in Belnap's logic
  and carry no source. The canonical form could drop them (one spelling for each
  meaning), which would have spared the s(CASP) marker. I did not, since it changes what
  a reading may say; no fixture has one.
- `ImportEntry.model` is in place for the chain rule but no reader fills it.
- The five closed readings the review found wrong still close their trigger; the next
  agent rewrites them with a scope.

(Decided 11 December 2026.)

## D24. s(CASP): exclusive readings, findings and assumptions; independent oracles (amends D11, D17)

The review (work/review-codex-1.md, points 3 and 7) found three things in the s(CASP)
writer and one in the tests. The writer used the primary reading unless another was
chosen, and two other choices could be active at once. Opt-in abduction could assume
either answer to a judgement, and the answer looked like a finding. Contradictory
evidence left no model, which a query cannot tell from missing evidence. And the
pinned outputs only show that the code agrees with itself.

**Readings are chosen, one at a time.** No reading is used until one is chosen:
`choose(reading(p, r)).` for one statement, or `choose(primary_readings).` for the
primary reading of every statement where no other is chosen. Each pair of readings of
one statement has a constraint, `:- reading(p, r1), reading(p, r2).`, so choosing two
is a constraint violation and the run has no model, never a union of both. With no
choice the ambiguous statement, and any exception it makes, is unknown. Choosing a
reading is an interpretive decision, like a judgement, so nothing makes it by default.

**Findings and assumptions are kept apart.** A person supplies an input as a finding:
`finding(judgement(x)).` or `finding(-judgement(x)).`. The program derives the input
from the finding. With `choose(abduction).` it may instead assume an input for which
there is no finding, through `#abducible assume_true/1` and `assume_false/1`, and every
such clause also needs `hypothetical`, a 0-ary abducible. So an answer that assumes
anything holds `hypothetical` and each assumption in its model, and its justification
reads "for this answer only, … is assumed (not found) to hold", where a finding reads "a
person has found, and supplied, …". An input that has a finding is never assumed as
well. A query can require findings only: `?- applies(s), findings_only.`, where
`findings_only :- not hypothetical.` This works in either order, unlike a check over
`assume_true(X)` with X unbound, which s(CASP)'s constructive negation lets through
when it comes first.

**Conflicting findings are reported.** Two findings that contradict each other are not
used: each input clause needs its own finding and the absence of the opposite one. The
input stays unknown, and `conflicting_input(I)` is proved for it. So a query that fails
because the evidence conflicts can be told from one that fails for want of evidence:
ask `?- conflicting_input(I).`. This maps a `both` input to `neither` plus a report;
docs/SEMANTICS.md section 3 says what that does to each answer. A bare fact
(`fact(x).` with `-fact(x).`) is still accepted and still leaves no model: the `scasp`
executable refuses `p` and `-p` together even under `--no-nmr`, so nothing in the same run can
report it. The usage comment at the top of every program says this.

`performed/1` is an input like the others. `choose/1` and `finding/1` each have one
fact, `nothing`, so that a run that supplies none still loads under `--unknown=error`.

**Output version 7.** Every program's prelude and every ambiguous statement's choice
rules changed, and every fixture's expected output was regenerated with `-k scasp
--update-fixtures`. The reader (D17) needed no change beyond the note it skips ("Choose
a reading …"): it compares the code with what the writer makes of the facts, so the new
clauses read back.

**The published examples.** The two programs vendored under
`tests/scasp-examples/unpinned/` are now pinned beside the others. Both are refused,
each for a construct outside the subset (a list in `criminaljustice-scasp.pl`, `\=` in
`dascasp-r34.pl`), and both load in the solver.

**Independent oracles.** `tests/test_oracles.py` runs hand-made cases
(`tests/oracles/cases.py`) through Lean, Catala, s(CASP) and L4, and compares each
answer with an answer worked out by hand from the semantics in docs/SEMANTICS.md
section 1. The cases cover each kind of atom in all four values through and, or and
not; closed and open statements with a scope; an override, a chained override and a
scoped one; an override cycle; a reparation on breach; exclusive readings; and a
judgement nobody supplies. Each hand-made table is also checked against the same rules
written as formulas, which caught a slip in one table while it was written.
Where a target cannot give the answer (no `both` in Catala or L4, overrides as data in
Lean, L4's left-to-right evaluation), the test expects the mapping that
docs/SEMANTICS.md section 3 documents for it, and nothing else.

What the oracles found: no writer bug. Every target matches the reference wherever it
can express the answer. The differences are mappings, now documented: Lean keeps
overrides, reparations and readings as data; Catala gives Unknown to both members of a
cycle where one member is told true and the other's conditions are Unknown (the
reference says true and false); s(CASP) keeps a cycle member's own value and reports
the clash with `conflict/2`; and L4 stops at an unsupplied input before a later one
decides, which in the override cases includes stopping on the override before the
rule's own conditions say no.

(Decided 11 December 2026.)

## D23. Reader audit: no silent drops, a wider L4 subset, real-law examples pinned (amends D12, D16, D18, D19, D21, D22)

Round 2, part 2. D21 left a list of things the L4, Lean and Catala readers still dropped
with nothing said, and D22 added `ImportEntry.model` with no reader filling it. This
section closes both, widens the L4 reader as far as real L4 asks without a model change,
and pins every vendored real-law example.

**Every reader logs after it reads.** The L4, Lean and Catala readers, and the foreign
LegalRuleML reader, now keep their entries until the document is built and log them
then, in the order of the input (as the s(CASP) reader already did). So a refusal comes
before a loss in strict mode, and each entry can name its place in the model.

**`ImportEntry.model` is filled** wherever the reader knows where an entry lands, with
places as constructs.py spells them: an atom by its kind at its formula path, a negation
as `neg`, a group by its tree's construct at the tree's place (D22's rule), an action at
`statements[i].action.text`, a provision at `statements[i].source`, and in LegalRuleML a
strength or slot at the statement's modality and Alternatives at `statements[i]`. An
entry on something the model has no place for (a test, a type, a document-level element,
an unused definition) has none. A local definition or WHERE used twice gives one entry
per use.

**The silent drops of D21's list**, one by one:

- *L4.* Each is now `lost`, unless said otherwise. A DECLAREd type that names no party
  and no action (`L4 DECLARE`; a record type is `L4 DECLARE … HAS`): the model has no
  types, and a constructor or field a condition reads is in that condition's words. A
  REFUSE reason (`L4 REFUSE`), unless it is one of the writer's own three. `@export`. An
  `@nlg` that is not a statement's wording: all but the last on a DECIDE rule (placed at
  its action), every one on a PARTY rule, an input or a constructor. A `@ref` that is not
  the provision (all but the last; placed at the statement's source), and a `@ref url`
  other than the file's first. An ASSUME no rule reads. A `WHERE` stays `approximated`,
  now with its place. An input's `@desc` is still read only for its kind (D20): it is
  words for people.
- *Lean.* A definition the Document does not reach (`Lean def`; with no Document, one
  that no Statement, Ambiguous, Party, Term or Source reaches). A quote or source in a
  comment on a part with nowhere to hold it (`Lean comment`: a junction, a party or term
  other than "Defined in"/"Used in", a statement field, a Reading, the Source or the
  Document), and a `/-- -/` paragraph nothing reads (`Lean doc comment`). A person's
  `/- -/` prose and `--` comments are words for people and are not logged.
- *Catala.* A local definition read in place (`Catala local definition`, approximated,
  except the writer's own helper variables). A comparison, pattern test or field read as
  words (`Catala comparison`, `Catala pattern test`, `Catala field`, approximated). The
  heading hierarchy above a statement's own heading (`Catala heading`, approximated).
  Docstrings and attributes on declarations and fields (`Catala docstring`, `Catala
  attribute`; not logged in the writer's dialect, where they are the writer's fixed
  words). An input nothing reads (`Catala input`), and an internal that is computed or
  that nothing reads (`Catala internal variable`). On the way, the parser had let a
  docstring or attribute in front of the next item be swallowed by the loop over the
  item before; they now go to the next item, so a `#[test]` after another declaration is
  found.
- *LegalRuleML (foreign).* An audit found more: a Context's `inScope` and its own sources
  and temporal characteristics, an Association applied by a Context, a temporal
  characteristics group, a source applied to an Atom, a Statements collection or an
  Alternatives as a target are now carried; a keyref that names nothing, a source that
  nothing applies, and a PenaltyStatement's variables and slots are reported; a Context
  or Association that applies `lrmlv:Defeater` is refused, as a Defeater is (D19). The
  profile reader drops nothing: anything outside the profile breaks a C-rule.

**L4: three bugs.**

- *A false refusal.* "WITHIN is left of its PARTY" was raised inside `HENCE (PARTY …`,
  which `l4 check` accepts. L4 gives a clause to the innermost PARTY still open and asks
  only that the clause's expression start right of that PARTY. A clause left of its
  PARTY is now read when the PARTY opens a bracket the clause is inside, since there the
  layout cannot mislead; elsewhere it is still refused.
- *The first problem.* The lexer ran over the whole file before the parser, so a later
  lexer-level problem was reported before an earlier one, and syntax inside a test block
  refused the file (697 Commons files for `'s` alone). Text the lexer cannot read is now
  a token that carries its refusal, raised only where the parser reads it; test blocks
  are skipped whatever they hold. Refusals name the construct (the ditto mark ^, an
  unclosed string) rather than quoting raw text.
- *Accepting what L4 rejects.* `#ASSERT REFUSED … BREACH BECAUSE "…"`, with the BECAUSE
  outside brackets, is ambiguous and L4 rejects it (l4-ide
  `jl4/examples/not-ok/tc/assert-refused-breach-because.l4`). The reader skipped it and
  read nothing with exit 0; it now refuses it. It was the only file in l4-ide's
  `not-ok/` with rules or tests that the reader read.

**L4: what the subset now reads.**

- `IMPORT prelude` and `IMPORT daydate`, L4's built-in modules, are accepted. Any other
  import is refused naming the module: the reader reads one file. (D34 replaces this.)
- Inputs (GIVEN, ASSUME) of any named type, and record types (`DECLARE … HAS`). A BOOLEAN
  field used as a condition (`p's ok`) is an input atom whose words are the code, with
  the field's `@desc` giving its kind. A comparison (`EQUALS`, `=`, `AT LEAST`, `>=`,
  `LESS THAN`, `ABOVE` and the rest) whose operands are inputs, their fields, constants
  (numbers, strings, percentages, constructors, TRUE and FALSE) and arithmetic over those
  is one `fact` atom whose words are its code, whitespace made single (as D16 reads a
  Catala comparison), logged `approximated` as `L4 comparison`. Percent literals and
  arithmetic inside a comparison stay in its words.
- Refused: a value that is not a condition (a number input or field, arithmetic or a
  literal where a condition must be), a comparison that reads what the file computes (a
  rule or a WHERE definition), a rule that gives a value other than a BOOLEAN or DEONTIC
  ("a computed value", D16), a field of a type the file does not declare.
- `...` and `..` (L4's asyndetic AND and OR) and `&&`, `||`.
- Letters outside ASCII in bare names (`ação`).
- `@lang`: the language of the file's `@nlg` wordings, not of its source text, so it is
  not carried; any language but English is logged `lost`. `@nlg:xx` is an `@nlg`.
- `LEST FULFILLED` on a permission is L4's default (an unused permission is no breach)
  and reads as no LEST; on a duty it is refused. `WITHIN` may give a NUMBER input or
  field, kept in the paraphrase as `WITHIN n` is.

Each new form is checked against L4 (tests/test_l4_reader.py, "forms read since D23"):
comparisons, fields and percentages by `#EVAL` over sixteen inputs, the new connectives
by the layout test, names outside ASCII by `#EVAL`, the built-in imports by comparing
results with and without them, the bracketed clause by a `#TRACE` whose breached
deadline is the inner one, and `LEST FULFILLED` by a `#TRACE`. Every new hand-written
input the reader reads passes `l4 check`; each new refusal case is valid L4 outside the
subset, or is in the list of what L4 rejects too.

Still outside the subset, by what blocks the most Commons files: function application
(including dates such as `Date d m y`), `TYPE` parameters, `BRANCH`, `WITH` record
construction, lists, `MAYBE` patterns, constructors with fields and the ditto mark.

**Catala: other dialects.** A French or Polish file was read as English and failed on
its first non-ASCII letter (`cannot read 'ż' here`). The reader now says, for example,
`line 12: this is Polish Catala (`deklaracja`); this reader reads English Catala only`,
from the dialect's keywords at the start of a line or its `> Usage de`, `> Użycie` or
`> Moduł` line.

**Pinned examples.** Every vendored file in an `unpinned/` folder moved up into its
examples folder, except the s(CASP) ones (another agent's), and its outcome is pinned:
the model and its import entries, or the exact refusal.

- L4 (`tests/l4-examples/`, `<name>.model.json`, `.imports.json`, `.refused.txt`): the
  four documentation examples read as before, now with their import entries pinned.
  `british-citizen-act.l4` and `anti-social.l4` are refused for a `TYPE` declaration,
  `ny-environmental-7.3.l4` for an action with arguments.
- Catala: the seven NSW files read (every one with approximated comparisons, pattern
  tests, fields or locals; `nsw_social_housie` a heading too); `section_121`,
  `section_132` and `tutorial_end_2_2` are refused for computed outputs,
  `rozdzial_3.catala_pl` as Polish and `droit_successions.catala_fr` as French. The test
  globs `*.catala_*`. Lean's three examples pin their import entries too.
- LegalRuleML: OASIS example 12 (17 U.S.C. § 504), normal and compact, is refused with
  one pinned message: ten of its Contexts apply `lrmlv:Defeater`. (It also has an
  Override naming `#rule2-tblock3` where the Rule is keyed `rule2-tblock23`; read with
  that patched in memory it gives 20 statements and reports the rest, including
  conditional reparations, which the model cannot hold.)

**The L4 stress set and L4 Commons** (tests/test_l4_commons.py). Each of the eight
AI-written stress files has its outcome pinned beside it. They are not trusted readings
(their README says why), and the pins record the reader, not the law. Three read:
`psa-1999-s39.l4` (2 statements), `coa30-regulative.l4` (15) and `snap5-s2025-duties.l4`
(18, its nested `HENCE (PARTY …` chains among them). Five are refused, each at its first
construct outside the subset: a rule or a function applied to arguments (`bkv-law`,
`cp-vigencias`, `ei-core`) or a `TYPE` parameter (`dc-income-tax`, `itra-rates`).

A second test reads every `.l4` file of the L4 Commons clone in `work/sources/l4-commons`
(commit `c3aa77b1`, 10,888 files), and skips with a reason when the clone is absent. It
asserts only that each file is read to a valid model or refused with an `L4Error`, and
prints the counts:

| | Read | Of which with statements | Statements | Refused | Crashed |
|---|---|---|---|---|---|
| Before D23 | 5 | 2 | 4 | 10,883 | 0 |
| After D23 | 164 | 8 | 91 | 10,724 | 0 |

The 156 other files read are type modules (`*-nouns.l4` and the like), each logged
`L4 DECLARE` losses and no statement. Of the 10,724 refusals, 9,061 are imports of a
module of the encoding's own, which this reader cannot resolve: every Commons encoding
of any size is split into modules, so further widening of single files shows little in
this count until the reader reads several files. The next blocker is function
application (1,098 files).

**Crashes.** None. No reader raised anything but its own refusal on any vendored file,
on the Commons, on l4-ide's `not-ok/` examples or on the pinned examples.

**For the maintainer.**

- The model has no place for a type or a language of wordings; both are logged lost. A
  record's fields that conditions read survive only as words.
- A comparison is read as words, so `p's age AT LEAST 18` in two files over the same
  record is the same atom only if spelt the same.
- Reading several L4 files (resolving `IMPORT` of a module of the encoding's own) is
  the change that would most widen what the reader reads in practice. (D34 does it, and
  records that function application is what still stops most files.)

(Decided 11 December 2026.)

## D25. The steel thread: a ledger and a check on every run (amends D4, D20, D21, D22)

The coverage tables make loss-report entries, the readers log import entries, and the
chain tests prove no silent loss on the fixtures. But on a user's own file nothing
checked that every construct occurrence went somewhere. Now every conversion accounts
for each one, and reads its own output back to check the account.

**The ledger** (src/panformal/ledger.py). For one conversion, every occurrence that
`constructs.occurrences` finds in the model (every reading included) goes into exactly
one bucket:

- `carried`: no writer entry names it, and the writer's table says `full`;
- `approximated` or `lost`: a writer entry names it at its place, or it lies inside a
  reading the writer drops whole (one `alternatives` entry at the reading).

The invariant is occurrences = carried + approximated + lost, each occurrence in
exactly one bucket. It fails when an occurrence is named twice or by entries of both
levels, when one cannot be placed (the table says `partial` or `none` and no entry
names it), when an occurrence is yielded twice, or when a writer entry names no
occurrence. Each failure is a **critical** error naming the construct and place, never a
warning. The reader's import entries are a stage of their own: what a reader lost never
reached the model, so it has no occurrence there, and the ledger counts those entries by
level (`ledger.read`). A strict reader refuses instead (D21); then there is no model and
no ledger, and the CLI exits 1 as before.

**The check after writing** (src/panformal/verify.py). For every target that has a
reader, the output just written is read back with that reader, and every occurrence the
ledger marks carried must be present and equal in the canonical model, under the strict
rule of D22: a changed field belongs to the innermost construct whose place contains
it, and only an approximated or lost occurrence of that construct at that place, or a
reading dropped whole, accounts for it. A carried occurrence that is missing or
different, or a reader that refuses the output, is critical: a coverage table claimed
something the writer did not do, or the reader dropped it. The comparison moved from
tests/test_chains.py into the library, so the chain tests and the run-time check share
one implementation. Import entries the reader logs on the way back do not account for
anything here (none is logged today: `read_back_entries` is 0 for every fixture), since
a `full` claim means the reader gets the construct back with nothing said.

The L4 table describes the L4 code (D20), so the check reads back the code alone. A
format can say which part of its text its table describes, `Format.coverage_text`; L4's
is `l4.code_only`, which deletes every `-- panformal-model:` line before reading. The
comments themselves are not checked at run time: they give back the model exactly,
which the chain tests show.

**The check at reading.** When `read_with_imports` reads a format that also writes, it
re-writes the model in that format. The same text proves the reading: everything the
writer writes came through the reader (`"result": "exact"`). Other text proves nothing
either way, since an input may be written differently from what the writer makes
(`"not exact"`); then the re-write is read back and checked like any output, so a
reader and writer of one format that disagree about a `full` construct are critical
(`"failed"`, stage `read`). Every readable format's own output reads back exact on every
fixture, except Catala's: its table approximates modalities and some time items, so the
model it reads back is written differently.

**Defaults.** The check is on in `convert()`, in `read_with_imports()` and in the CLI.
`verify=False` (CLI `--no-verify`) skips both reads, for bulk precomputation; the ledger
is always kept. A critical failure raises `SteelThreadBroken` (a RuntimeError holding
the failures and the report) unless the caller passes `raise_critical=False`. The CLI
passes it, writes the output and the report as usual, prints the summary with every
critical line, and exits 5.

**Exit codes** (D4's table, with the new code):

| Code | Meaning |
|---|---|
| 0 | Converted. Nothing was lost or approximated, or everything that was is accepted with `--accept` |
| 1 | Error: bad input, a schema validation failure, or an I/O failure |
| 2 | Usage error (the `argparse` default) |
| 3 | Something was **lost**: a construct the target could not carry at all |
| 4 | Something was **approximated** (carried in a weaker form, such as a comment), and nothing was lost |
| 5 | Internal: **the steel thread broke**. A ledger invariant or a check failed; the report's `critical` names each place. `--accept` does not cover it |

**The envelope.** `LossReport.to_dict()` keeps its keys and their order and adds
`stages` (read: format, import entries and the reading check; model: occurrences;
write: format and output version; verify: done or skipped with a reason, and the
result), `ledger` (the counts per bucket, the read stage's counts, and per construct the
counts of each construct that occurs, in constructs.py order) and `critical`. There is
no reader version: no reader has one. `to_text()` adds one line, such as `ledger: 35
occurrences = 3 carried + 32 approximated + 0 lost; verify ok`. Every pinned
`report.json` was regenerated; a script compared each with its old version and found
only the three keys added, with no critical failure and every check `ok`.

**Cost.** Measured on the largest fixture, nis2-art23-4 (138 kB of LegalRuleML, 222
occurrences), as the median of seven runs of `convert(doc, fmt, validate=False)` with
and without `verify`, on one core:

| Target | verify=False | verify=True | Factor |
|---|---|---|---|
| catala | 3.3 ms | 53.8 ms | 16.2 |
| json | 0.5 ms | 1.1 ms | 2.0 |
| l4 | 3.2 ms | 137.9 ms | 43.2 |
| lean | 1.2 ms | 15.7 ms | 13.3 |
| legalruleml | 5.6 ms | 57.0 ms | 10.2 |
| legalruleml-compact | 7.5 ms | 50.6 ms | 6.7 |
| scasp | 2.9 ms | 24.9 ms | 8.7 |
| all seven | 24.2 ms | 341.0 ms | 14.1 |

The check costs a read of the output, and readers are slower than writers: the L4
reader parses the whole program, and the LegalRuleML reader validates against the XSD
and the profile's rules. The ledger alone is 0.13 ms and is always kept. Reading the
fixture's LegalRuleML takes 51.6 ms, and 56.1 ms with the check at reading, which here
is one write and a comparison, since the file is exactly what the writer makes. So for
an interactive conversion the check is cheap next to starting Python; for bulk
precomputation over many readings, `verify=False` saves about 93% of the conversion's
time (the figures are in the table), and a host can run the check once per reading and
writer version instead.

**Performance.** The first version of the check was quadratic: for every difference it
re-walked the occurrences of both documents to find the construct that owns it. The
comparison (`verify.Leg`) now finds each model's places once and indexes them by place,
so a difference costs only the length of its path, and verification is linear in the
size of the documents. The profile check compares qualified tags instead of splitting
each node's namespace, and finds the statements, contents and time items that several
rules share once. Measured as above (median of seven, one core; the table above is the
first version), verify=True on nis2-art23-4 went from 127.7 to 5.7 ms for L4, 50.2 to
8.2 ms for Catala, 48.3 to 20.4 ms for LegalRuleML and 309.7 to 85.5 ms for all seven
targets; reading the fixture's LegalRuleML with the check at reading went from 52.9 to
26.1 ms. Every report, verdict and profile-check message stayed byte-identical; the
comparison script, the proof and the full table are in the maintainer's work notes.
Later the same day, a verdict cache and parallel batch conversion (D26) were added.
Measured on a loaded, shared machine (so every figure is slower than those above): for
all seven targets on nis2-art23-4, verify=True took 159.7 ms and a cache hit 39.4 ms,
against 34.5 ms with verify=False, so a hit costs a key and a hash over no check at all.
For the 28 fixtures through all seven targets, read from LegalRuleML with verify on,
the batch took 3.45 s serially, 1.20 s serially with a warm cache, 1.11 s in four
worker processes and 0.65 s in four with a warm cache. The reading (0.92 s, not cached)
is then most of what is left.

**What the ledger and the check found.**

- *loss_report and alternatives.* A format whose table says `none` for `alternatives`
  got one lost entry per reading it dropped, and none for the ambiguous statement
  itself, so its question was lost with nothing said. The ledger cannot place that
  occurrence. loss_report now adds a lost `alternatives` entry at the statement. No
  built-in writer says `none`, so no pinned report changed; the fake format in
  tests/test_report.py did.
- *Catala, a reading with no statements.* The writer writes the prelude and nothing
  else, and the reader refused that ("no scope has a condition or enumeration output").
  The reader now reads a program that is exactly the writer's prelude as a reading with
  no statements, and refuses any other program with no statements as before. Only the
  reader changed, so the output version stays.
- *L4 code, a statement key that clashes.* The writer names a rule after its
  statement's key, and a key that clashes with another name or with TRUE or FALSE gets
  a numbered suffix (`TRUE (2)`). The reader made the key `TRUE_2` of that, so the key
  changed with no entry (tests/test_l4.py has such a document; no fixture does). A key
  has no space, so the reader now takes the suffix off. Only the reader changed.

Nothing else failed: every fixture and the eight made-up documents of D22 through every
writer keep the invariant and pass the check.

**The compliance test** (tests/test_steel_thread.py) checks that every registered
format goes through the contract (a reader takes the import log; a writer has a table
entry for every construct and an output version); that nothing in src/ has a bare
`except` or an `except Exception`/`BaseException` that swallows the error (an AST scan;
one that re-raises or logs an import entry is allowed, and the explicit allow-list is
empty); that the ledger counts every construct; that every fixture through every
format keeps the invariant and passes the check; that a writer whose table claims
`full` for something it drops exits 5; and that a reader that drops something is caught
when its format is written to. The chain tests stay, with the run-time check off, so
they stand on their own.

**What cannot be verified.**

- *A reader's input.* A reader's input has no count in model terms, so a reader that
  drops something from a hand-written file, and logs nothing, cannot be caught when its
  format is only read from. The check at reading proves a reading only when the input is
  exactly what the writer makes; otherwise it says `not exact` and nothing more. The
  same reader is caught as soon as its format is a target, since the check after
  writing reads with it.
- *Targets with no reader.* Nothing can be read back; the verify stage says why it was
  skipped. Every built-in writer has a reader today; a plugin may not.
- *Approximated and lost occurrences.* By definition they may differ; the check says
  only that what changed was named. Whether an approximation is faithful (a comment that
  says the right thing) is for the tool checkers and the oracles (D24).
- *Meaning.* The check compares models, not behaviour: a writer that carries every
  construct back exactly could still compile it to code that evaluates differently. The
  tool checkers and the oracle tests cover that, not this.
- *The L4 comments.* Run time checks the code alone; that the comments give back the
  model exactly is checked by the chain tests on the fixtures, not on a user's file.

(Decided 11 December 2026.)

## D26. Verification cache and batch conversion (amends D1, D25)

The check after writing (D25) reads every output back, and readers are slower than
writers: on the largest fixture it makes a conversion to all seven targets about four
times as slow. A host that precomputes (D1) converts the same reading again whenever
it reruns a batch, and checks the same output each time. Output is deterministic, so
the same input through the same code gives the same output and the same verdict; the
verdict can be kept.

**The key** (src/panformal/cache.py, `key`) is a SHA-256 over: the model as JSON (the
`json` module's text, two-space indent, as the json format's writer spells it), the
target's name, its writer's output version, its reader's version, panformal's version,
and a fingerprint of panformal's own files. Readers have no version of their own, so the
format's output version stands for the reader's. Two departures from the obvious key,
each found while building it:

- *The canonical model.* While building the cache, a reordered copy of every fixture
  was found to be written differently by L4 (which copies objects into its
  `panformal-model` comments) and s(CASP) (which writes facts in key order): 56
  outputs in all. That broke D1's promise in spirit, since one meaning gave two
  outputs. The coordinator fixed it at the source: `convert()` now hands every writer
  the canonical model (`model.canonical`: schema key order, no empty optional fields),
  so output depends only on meaning, and the cache key, taken over the same canonical
  model, hits for any key order. A test reverses every key of a fixture and expects
  the same bytes and a cached verdict.
- *The code's fingerprint.* D25 records two reader fixes that kept the output version
  ("only the reader changed"), and panformal's version moves only at a release. Without
  the fingerprint, a verdict from before a reader fix would survive it. The fingerprint
  is a SHA-256 over every file in the package (names and contents), found once per
  process (6 ms). A plugin format's code is not in it: a plugin keys on its output
  version alone.

**An entry** holds the key, the verdict (`stages.verify` as the check made it), the
ledger's counts (everything but `read`, which depends on the reader of the input, not
on the key), and the SHA-256 of the output text, with a SHA-256 over all four. An entry
whose checksum, layout or key does not match, or whose verdict is not `ok`, is a miss:
the check runs and the entry is rewritten. Only a successful verdict is stored. A failed
check, a broken ledger or a conversion with no reader never reaches the store, so a
failure is critical every time.

**A hit** skips the read back, nothing else. The writer runs, the loss report and the
ledger are made as always, and then the output's SHA-256 and the ledger's counts are
compared with the entry's. A difference means determinism broke under one key: it is
critical (stage `cache`, exit 5), never a silent hit, and the verdict says `failed`.

**The report.** With a cache, `stages.verify` gains `"cached": true|false` and
`"key"`, after the check's own fields. Nothing else changes: a test converts every
fixture to every target without a cache, then with an empty cache (a miss) and again (a
hit), and compares text, fragments and the report's JSON, key order included, with the
two fields taken out. Without a cache, no report changes at all.

**The stores.** A store is anything with `get(key) -> bytes | None` and `put(key,
bytes)` (`VerifyCache`, a Protocol), so a host can keep verdicts in its own database.
Two come with panformal:

- `MemoryCache(maxsize=4096)`: least recently used, behind a lock, for one process.
  There is no default store: `verify_cache=None` (the default) means no cache, so the
  library keeps no state between calls and no report changes unless a host asks.
- `DirectoryCache(path)`: one file per key (`path/ab/abcd....json`), written to a
  temporary file in the same directory and renamed over the key's name, so a reader
  sees a whole entry or none, across processes. Two writers of one key write the same
  verdict, and the last rename wins. A key that is not 64 hex digits is refused, so a
  key cannot name a path outside the directory. A test runs six spawned processes that
  write shared and own keys and read shared ones meanwhile; it fails when the rename is
  replaced by a plain write.

API: `convert(..., verify_cache=store)`. CLI: `--verify-cache DIR` on a conversion and
on `batch`.

**Batch conversion** (src/panformal/batch.py). `convert_many(items, targets, *,
workers=None, verify=True, verify_cache=None, validate=True, strict=False)` takes
models, or (text, source format) pairs, which it reads with `read_with_imports`, and
converts each to every target. It returns a `BatchResult`: one `ItemResult` per item,
in input order, each with an `error` (the item could not be read, or is invalid) or a
`ConversionResult` or error message per target. `critical` counts the items with a
critical conversion, `errors` those with an error, and `exit_code(accept)` is the worst
of them: 5, then 1, then 3, then 4, then 0. Conversions never raise `SteelThreadBroken`
here (`raise_critical=False`); an item that fails does not stop the others.

- `workers=None` is `os.cpu_count()`; `workers=1`, or a single item, runs in the
  calling process with no pool. Otherwise a `concurrent.futures.ProcessPoolExecutor`
  with the `spawn` context: the same on every platform, and safe in a host with threads
  (fork copies held locks). A host's main module must therefore be importable, as for
  any spawned pool. One task is one item with all its targets, so an item is read once.
  `multiprocessing` and `concurrent.futures` are imported inside the function, never at
  module level, and a test checks that `import panformal` does not load them.
- With a pool, each worker gets a copy of the host's store once (the pool's
  initializer), reads from it, and returns the entries it would store; the host's
  process stores them, in input order. So a `MemoryCache` fills in the host, a
  `DirectoryCache` is written by one process, and a host's own store need only be
  picklable. Two equal items in one parallel batch both miss, where serially the second
  would hit; only `cached` differs.
- Results in parallel equal results serially, byte for byte, for every fixture and
  every target (text, fragments and the report's JSON); a test checks it, and that the
  order follows the input when the input is reversed.
- Exceptions other than `ValueError` (which covers an invalid document, a refused
  import and an unknown format) are not caught: a bug in a format stops the batch with
  its traceback, as it would stop a single conversion. Catching everything would hide
  it, which D25's scan forbids.
- A plugin format is loaded in each worker through its entry point; a format added to
  `FORMATS` by hand in the host's process is not there.

**CLI.** `panformal batch INPUT... -t FORMAT [-t FORMAT...]` (SPEC section 5). Inputs
are files, or directories (their files with a readable extension, sorted). `-o PATTERN`
places each output (`{name}`, `{parent}`, `{target}`, `{ext}`; default
`panformal-out/{name}/{target}{ext}`), and two outputs in one place are refused before
anything runs. The report (`--report FILE`, default stdout) is JSON lines: one per
input and target, then a summary. The exit code is the batch's worst; critical items
are also printed to stderr, as a single conversion prints them.

**Measured** (work/perf/results.md; a loaded, shared machine, so absolute times are
high): on nis2-art23-4, a hit costs 0.11 ms of key and an output hash over
verify=False, and is 2.4 to 12.1 times as fast as verify=True per target (4.1 times for
all seven). For 28 fixtures by 7 targets, read from LegalRuleML: serial 3.45 s; serial
with a warm cache 1.20 s; 4 workers 1.11 s; 32 workers 1.37 s (spawning and importing
dominate at 28 items); 4 workers with a warm cache 0.65 s. With a warm cache, reading
the inputs (0.92 s, not cached) is most of what remains.

**Risks that remain.**

- *A change that moves no version and is not panformal's code*: a plugin's reader
  fixed without a new output version, or lxml or jsonschema upgraded under the same
  panformal. The verdict outlives it until the store is cleared. A host that upgrades
  dependencies should clear its store or key it on its own deployment.
- *A store shared with someone untrusted.* The checksum finds damage, not forgery:
  anyone who can write the store can write a valid `ok` entry for output that was never
  checked, provided they write that output's hash. The output itself is still written
  by panformal, so a forged entry can only skip a check, never change output. A store
  belongs to one host.

(Decided 11 December 2026.)

## D27. A cache of readings; cheaper reading and writing; a kept pool (amends D1, D21, D26)

With D26's verdict cache warm, reading the inputs was half of what a batch still did:
on 28 fixtures by 7 targets, JSON Schema validation about 0.42 s, the profile check
inside the reader 0.40 s and the check at reading 0.22 s (under a profiler). A reading
is as deterministic as a conversion: the same bytes through the same code give the same
model, the same import entries and the same check. So a successful reading is kept too.

**The key** (cache.py, `read_key`) is a SHA-256 over: the input text's bytes (UTF-8,
lone surrogates passed through so each text keeps its own bytes), the source format's
name, its output version (which stands for its reader's, as in D26), panformal's
version, the code's fingerprint and the options that change what a read checks or
gives (`strict`, `validate`, `verify`). It starts `read-`, so a reading and a verdict
never share a key in one store; `DirectoryCache` keeps readings under `read/`. An entry
also says `"kind": "read"`, and each kind's decoder refuses the other's.

**An entry** holds the model as canonical JSON (the json format's text, key order as
the reader made it) with that text's own SHA-256, the import entries (construct, place,
detail and model place) and the check at reading, sealed with a SHA-256 over all of it
as D26's entries are. On a hit the seal and then the model's SHA-256 are checked before
the model is parsed; either failing is a miss, and the read runs and the entry is
rewritten.

**Only success is stored.** A refusal (strict mode, an unreadable text), an invalid
model, a critical check at reading, or a profile document that breaks a rule of the
profile it claims (read leniently, D21: `ImportLog.nonconforming`) is never stored, so it
fails or is reported every time. Nor is a model whose JSON would not give it back
exactly (a tuple, a key that is not a string, NaN, a lone surrogate): the reading is
then not cached, so a hit can only give what a read gave.

**A hit gives exactly what a fresh read gives.** The model, the import entries, the
check and the loss report they make are identical, key order included: a test reads
every fixture file and every tests/ example a reader claims, in every format with a
reader and in four modes (lenient, strict, verify=False, validate=False), without a
store, through a miss and through a hit, and compares them as JSON; the identity script
did the same over 2,828 reads with both stores. Nothing in the report says a read was
cached; `ReadResult.cached` does (None without a store).

**API and CLI.** `read_with_imports(..., cache=store)`. `convert_many(..., cache=store)`
reads and converts through one store; `verify_cache=` stays as its older name (both
at once is an error). The CLI option is now `--cache DIR`, on a conversion and on
`batch`, with `--verify-cache` kept as an alias: one directory holds both kinds, and the
old name had become misleading. `convert(..., verify_cache=)` is unchanged, since it
only verifies.

**Validation is kept.** It looked redundant after a profile read: the profile check and
the reader might guarantee a valid model. They do not. Of 331 mutants of the fixtures
that still conform to C1 to C25, 3 read to a model the schema refuses (an emptied
action, term label or version date). A test pins one. The validator was already
compiled once per process; no format checker is used.

**Cheaper reading and writing**, each change proved by the identity script (every
record byte-identical, reads included):

- The profile check and the reader share one parse and one compact tree: C1's XSD and
  `@index` checks run on the input as written, then the tree is made compact in place
  for the other rules and for the reader (`_check.checked`). Before, a profile
  document was parsed twice, copied and made compact twice.
- `parse_selector` is cached (bounded, 4,096 IRIs) and returns a dict of its own each
  call; the profile reader compares qualified tags.
- The LegalRuleML writer indents the whole document in place, last, instead of a deep
  copy of it, and passes attributes to lxml in one call. Fragments keep their copies:
  an element serialized in place declares every namespace of its document, a copy only
  those it uses (the first try changed 72 fragments; the identity script caught it).
- The s(CASP), Lean, Catala and L4 helpers that escape or check text classify each
  distinct character once (`unicodedata` per character was the s(CASP) writer's hot
  spot). They still ask `unicodedata`, so they follow the runtime's Unicode version.
- The s(CASP) and Lean lexers take runs of word characters, spaces, quoted text and
  comments with regexes. In a str pattern `\w` is exactly `isalnum() or "_"` and `\s`
  exactly `isspace()`, from the same Unicode tables; tests check every code point.

**A kept pool.** `convert_many` starts one pool per call, never per item, and now sends
work in chunks of about four per worker. A pool's start-up (interpreter, imports, and
the first read's lxml, jsonschema and XSD) is a few hundred milliseconds per call, so a
host that converts batch after batch can keep one: `Converter(workers, cache=store)`,
with `convert_many(items, targets, ...)`, `close()`, and use as a context manager. It is
an object the host holds, never module state. Its processes start on first use and keep
the copy of the store they were given then: entries the host stores later in a
`MemoryCache` are not seen there (the work is done again, with the same results); a
`DirectoryCache` is shared as it is.

**Measured** (work/perf/results.md; alternating snapshots of each step, pinned cores, a
loaded machine): from D26's code to this one, the warm serial batch 1.39 to 0.35 s, the
warm 4-worker batch 0.60 to 0.32 s (0.15 s with a kept pool), the cold serial batch
2.29 to 2.00 s, the cold 4-worker batch 1.18 to 0.83 s (0.53 s with a kept pool);
reading nis2-art23-4 with every check 41.6 to 34.7 ms, and 0.3 to 0.5 ms on a hit;
writing it to all seven targets 31.5 to 26.0 ms, 130.1 to 110.7 ms with verify. Cold,
the check after writing is still most of the time (the s(CASP) reader parses each
program twice, by design); warm, the writers are.

**Risks.** D26's remain. One is sharper: a forged verdict can only skip a check, but a
forged reading changes what is read, and so every output made from it. The checksums
find damage, not forgery. A store must be writable only by the host that reads it.

(Decided 11 December 2026.)

## D28. Namespace and first public versions (amends D2, D14, D22)

**Namespace: w3id.org, not a domain of our own.** Every IRI panformal mints now starts
`https://w3id.org/panformal/`: the profile vocabulary
(`https://w3id.org/panformal/ns/profile#`), its version IRIs, the JSON Schema's `$id`
and the base of the fixtures' readings. w3id.org is a community-run service of
permanent identifiers that redirect to wherever the content lives, so the IRIs stay the
same if hosting moves, and no domain has to be bought or renewed. The redirect is
registered once, by a pull request to the w3id.org repository, when the project is
published; until then the IRIs are stable names that do not yet resolve. All of them
come from `src/panformal/vocab.py`.

**Versions reset for the first release.** The profile went through three unpublished
drafts (0.1 to 0.3, D14, D21, D22). Nothing was published, so the first public version
is 0.1 again: it is the 0.3 draft under its new namespace. The package starts at
0.1.0. From here on, any change a consumer could notice moves the version, as D21 and
D22 did.

**Publishing.** `.github/workflows/release.yml` publishes with PyPI's Trusted
Publishing, so no API token is stored. A manual run publishes to TestPyPI as a
rehearsal; a tag `v<version>` matching `pyproject.toml` publishes to PyPI after the
tests pass and the built wheel passes a smoke test in a clean environment.

(Decided 12 December 2026.)

## D29. Optional native acceleration and foreign interchange

The package version moves to 0.2.0. The profile remains at 0.1. The existing
profile serializations and writer version markers stay unchanged. The pinned
conversion reports change only in the package version.

The Linux wheel bundles a Rust library behind the Python API. The portable
wheel supplies the same API. The installed native wheel must match the
portable implementation on output bytes, fragments, loss reports and exit
codes. The verifier reads generated Lean and JSON independently and delegates
inconclusive results to the general verifier. Cache identities include the
native library. See [RUST.md](RUST.md) for the build and checks.

The optional JSON extension `ruleml.version = 1` carries a foreign document's
structure independently of its projection. A reported structural round trip
makes no assertion about execution. The executable writers refuse documents
with this extension. Profile claims retain the same conformance checks.
[PROFILE.md §17](PROFILE.md#17-foreign-structure-in-json) describes the
migration and supported edits.

## D30. Lossless Lean 4 format (amends D8, D18, D20, D29)

The Lean 4 format (`lean`, output version 5) carries every construct of the model as data
on `Panformal.Kernel`, making Lean a lossless target alongside `legalruleml`,
`legalruleml-compact` and `json`. Every entry in `lean.py`'s coverage table is `full`,
and converting any valid reading to Lean exits 0 with zero lost or approximated entries.

**Why.** In D8 and D20, seven constructs were still `none` or `partial` in Lean because
they lived in comments or were omitted: `base`, `role.source`, `term`, `term.defined_by`,
`description`, `association` (including a quote's `prefix`) and `jurisdiction`. Putting
them in comments also meant a quote or jurisdiction containing `/-` or `-/` was altered
by `comment_text`. Carrying them as structured Lean data makes `Panformal.Document`
lossless in Lean, keeps each statement's provenance, description and jurisdiction inside
its per-statement fragment (a slice of the generated module, which still references the
module's `Party` and `Source` definitions as in D1), and lets downstream Lean proofs and
semantics layers inspect provenance, descriptions and jurisdictions directly.

**Kernel additions (`lean/Panformal/Kernel.lean`).**

- `SourceLink` (`source`, `ref`, `quote`, `quotePrefix : Option String := none`; `prefix`
  is a Lean keyword). `source := none` means the document's primary source, so generated
  files repeat the act's IRI only on cross-act links.
- `Document.base : Option String := none`.
- `Party.sourced (party : Party) (source : SourceLink)`: wraps a party with where it is
  defined; `Party.id`, `label`, `parent` and `isA` unwrap it (`Party.isA_sourced_left`
  and `Party.isA_sourced_right` prove transparency), and `Party.source` reads it.
- `Term.definedBy` and `Term.source : Option SourceLink := none`.
- `Cond.sourced (link : SourceLink) (atom : Cond)`: wraps a condition atom with its
  provenance; `Cond.eval` unwraps it (`Cond.eval_sourced`).
- `Statement.description`, `actionSource`, `objectSource`, `source`, `jurisdiction` and
  `Ambiguous.source`, `jurisdiction`, plus `TimeItem.source` and `Relation.source`.

**Compatibility.** Every new structure field defaults to `none`, so hand-written files
using named structure literals (`{ … }` or `where`) and `Party.mk` keep compiling
unchanged. Positional anonymous constructors (`⟨…⟩`) break for `Party` (now two
constructors) and for every structure whose arity or field order changed (`Term`,
`TimeItem`, `Relation`, `Statement`, `Ambiguous`, `Document`), and exhaustive `match`
expressions over `Party` and `Cond` need a branch for `.sourced`. Use named structure
literals for hand-written records.

**Writer, reader and supported subset.** Generated modules live under
`Panformal.Reading.<name>` so generated declarations cannot collide with Lean's own
namespaces (`Lean`, `Prod`, `Int`, `Array`). Both the Python and Rust writers emit the
exact same lossless output (output version 5) and both the Python reader (`lean_read.py`)
and native Rust verifier (`rust/lean_read.rs`) read all new fields back. The writer omits
optional fields whose value is `none` and drops the now-redundant provenance and
description comments from generated files (leaving only the module header comment). The
Python reader enforces the model's invariants (`quotePrefix` needs `quote`, `objectSource`
needs `object`, `Cond.sourced` wraps only a condition atom, `Party.sourced` does not nest,
and non-empty strings where the schema requires them), and still falls back to reading
legacy comment-based quotes, descriptions and jurisdictions on hand-written files whose
data fields are `none`. When both a data field and a legacy comment are present on the
same part, the data field wins and the displaced comment is logged in `ImportLog` at its
line.

(Decided 15 December 2026.)

## D31. How a step ended (amends D12, D20)

A `holds` atom may carry `outcome`: `performed`, `expired` or `breached`. Without it the
atom asks whether the target holds, as before, and nothing that was written changes.

**Why.** The L4 reader read `HENCE` as "`r` is fulfilled". That is one phrase for
different events. After a MUST it is the act being done; after a SHANT it is the time
ending with the act not done. A rule that follows "if nobody objects within 30 days" and
one that follows "if somebody objects" had the same condition.

**What it is.** Three words, on an atom that already names a statement. A constitutive
statement has no outcome, and a permission is not breached; validation warns about both.
It does not refuse them, because Catala has no modalities and its reader gives every
statement back as constitutive. Each outcome is an input of its own in every target. None is derived from
another: that a step was performed does not show that it was not also late, and what
counts as performance is the reading's business. s(CASP) has its own `performed/1` and
`breached/1` for reparations; an outcome is not wired to them, as a `holds` atom is not
wired to `applies/1` (D11). A remedy stays a reparation.

**L4.** The reader gives `HENCE` after MUST the outcome `performed`, and after SHANT or
MUST NOT `expired`. For MAY the releases differ. L4 1.6.114, the pinned one, takes
`HENCE` when the act is done and also when its time runs out, and never takes `LEST`.
The source on L4's main branch at dff75dc2 (22 December 2026) takes `HENCE` only when the
act is done, and `LEST` when time runs out. So `HENCE` on a MAY keeps "is fulfilled" with
no outcome, and `LEST` on a MAY is a condition that the step expired. Both are logged as
approximated, with the reason. `LEST` on a MAY was read as a reparation before, which said
that somebody had breached a permission. A test runs each case through the pinned
checker, so a new pin that changes this shows.

**Coverage.** A new construct, `outcome`. A writer plugin must add it to its table, as for
any construct: a table that leaves one out is refused.

**Rust.** The library does not write outcomes yet. The binding never sends it a document
that has one, and the library declines one itself, so the Python writers make the output.

(Decided 22 December 2026.)

## D32. Periods that run from the later or earlier of several events

A time item may carry `beginnings`: `latest` or `earliest`, and two or more events in
words. `has_beginning` is then required and still gives the whole start in words.

**Why.** The Limitation Act 1980, section 11(4), gives three years from the accrual of the
cause of action or the date of knowledge, if later. The reading held that as one phrase,
so a consumer had to parse English to learn that two dates matter and which one wins. The
Consumer Rights Act 2015, section 22(3), runs from the day after the last of three events.

**Why beside `has_beginning`, not instead of it.** A reader that knows only the words loses
nothing, and every document valid before is still valid and means the same.

**What it does not do.** panformal works out no date. The profile defines the two words:
the latest has no value until every event has happened, the earliest is the first. Nothing
says how an event that never happens is treated; where the text does say, that is a
condition. Events are words, not links to statements, as in `has_beginning`. There is no
nesting ("the later of A and the earlier of B and C"): no fixture needs it.

**Targets.** Data in LegalRuleML (`pf:beginnings`), JSON, Lean (`TimeItem.beginnings`) and
s(CASP) (`time_beginning/5`). A comment in L4, whose `WITHIN` counts from when the rule
starts, and in Catala, whose durations have no start. The Rust
writers and the Lean reader carry it too, so the fixture keeps its byte-for-byte check.

(Decided 22 December 2026.)

## D33. Presumptions

A constitutive statement may carry `presumption`: a `kind` (`rebuttable`, `conclusive` or
`unstated`), and optionally a `burden` (the role that must prove the contrary) and a
`source`.

**Why.** AI Act Article 40(1) says that a system built to a harmonised standard "shall be
presumed to be in conformity". Read as a plain constitutive rule, it told a consumer that
the system conforms. Three fixtures' notes already named a burden of proof as a gap.

**`unstated` is a value, not a default.** Article 40 does not say whether its presumption
can be rebutted. Leaving the field out would hide the presumption, and `rebuttable` would
be the reading's guess about the law. The words "the text does not say" are what the reader
of the output needs.

**It changes no value.** The statement holds when its conditions do. A target that made a
presumed statement less than `true` would invent a rule of evidence. "Unless the contrary
is proved" is a condition, as it was.

**Its own source.** Product Liability Directive Article 10 presumes in paragraphs 2 and 3
and gives the right to rebut in paragraph 5. The statement's source is the paragraph that
presumes, so the rebuttal has a source of its own.

**Limits.** Only a constitutive statement can be presumed: "a national court shall presume"
is a duty of the court. A burden goes only with `rebuttable`. A burden of proof with no
presumption (Article 10(1)) and the standard of proof stay in words.

**Targets.** Data in LegalRuleML (rule C26), JSON, Lean (`Statement.presumption`) and
s(CASP) (`presumption/2`, `burden/2`). A comment in L4 and Catala. The Rust writers and the
Lean reader carry it.

(Decided 22 December 2026.)

## D34. L4 split over several files

The L4 reader reads a file together with the modules it imports, directly or not, as one
document. D23 refused any `IMPORT` but the built-in ones, and that refusal hid what else
stopped 9,061 of the 10,888 L4 Commons files.

**A reader never opens a file.** The host gathers the modules with `load_modules(text,
format, where)`, where `where` is a folder or a function from a name to a text, and passes
them on. What a reading was made from is then known: the modules' names and bytes are in
its cache key (D27), and a host that keeps encodings in a database needs no folder. The
command line looks in the input's own folder and nowhere else. A name with a path in it
finds nothing, and standard input has no folder. `Format.modules` is how another format,
or a plugin, says it can be split; the two-argument reader is unchanged.

**One document.** The statements are the file's own, then each module's in the order they
are first imported, so a file's keys do not change when it gains an import. The primary
source is the file's. Every statement's own `source` is that of the file it is written in:
its first `@ref url`, or the digest of its text. Log entries and refusals name the line in
its own file (`` line 3 of module `m` ``).

**What L4 refuses, the reader refuses.** Checked against L4 1.6.114:

- files that import each other in a ring;
- a name that the file using it does not import, directly or through another module. The
  merged document would otherwise make sense of files that L4 rejects;
- a rule, input or type that two files declare. L4 refuses this only where the name is
  used, so the reader is stricter: a merged document has one set of names. No Commons file
  is refused for it;
- a module that is not there. The refusal says where to put it.

A file named `prelude.l4` or `daydate.l4` beside the input takes the built-in module's
place, as in L4. L4 also looks in the folder it is run from and in `JL4_LIBRARY_PATH`;
panformal does not, so that a reading does not depend on where the command was run.

**A module that panformal wrote** carries its model in comments, which count only when the
file is read on its own (D12). Imported, it is refused rather than read without them.

**What it gains, measured.** With their modules, 178 Commons files read instead of 164, and
they give 234 statements instead of 91. The refusals now say what really stops the rest:
mostly record construction with `WITH`, `BRANCH`, and rules or functions applied to
arguments, dates among them. Those are the next things to read, and splitting was not the
main obstacle that D23 took it for.

(Decided 22 December 2026.)

## D35. Cases

A case is a worked example of a reading: the inputs that are known, and the value each
statement should then have. `validate_cases` checks that cases fit a reading, and
`write_tests` writes them as L4, Catala, s(CASP) or Lean tests. docs/SEMANTICS.md section 4
is the guide.

**Why.** A lawyer can check "in this story the controller must notify" more easily than a
condition tree. Every target has its own way to write a test, and none could be written
once. A case stated once and run by four independent tools also checks the writers.

**A file beside the reading, not a part of it.** A case says nothing about the law, and two
people may hold different cases against one reading. Inside the document, cases would need
a form in the LegalRuleML profile and in every target, and adding one would change the
reading's bytes, its cache entries and everything that cites them.

**panformal evaluates nothing.** It would be a fifth implementation of the semantics, and
the one everybody trusted. The targets' own tools run the tests.

**Values are named, and `neither` is one of them.** "The text does not settle it" is an
answer worth testing. `both` is not offered: three of the four targets cannot take or give
it.

**Not tested is reported.** Where section 3 says a target answers differently, the
expectation is left out of that target's files and returned with a reason. It is never
rewritten into something the target would pass.

**`author` is required.** An expected value is a judgement about the law, so a file must
say who made it.

**What it found.** L4 and s(CASP) treat a constitutive statement's requirements as part of
whether it holds, and Lean and Catala do not. SEMANTICS never said. It now records the
difference, and a case cannot test such a statement until it is settled.

**L4's `#ASSERT` is still not read as a case.** Its assertions apply rules to arguments,
which the reader does not read, so they stay in the import log as lost (D21).

**Checked.** Every row of the oracle tables (D24) that a case can say is written as a case
and run by each tool. For made-up rules of each kind, every wrong value is also shown to
fail.

(Decided 22 December 2026.)

## D36. Lint

`panformal lint` asks questions of a reading that is already valid. Each is a warning, and
the command exits 0 whatever it finds.

**Why.** The commonest way a formal reading misleads is a legal question entered as a plain
fact: "the data were unlawfully processed" looks like something a system could look up.
`validate` cannot object, since the document is well formed.

**What it asks.**

- A `fact` that turns on a standard ("reasonable", "appropriate", "likely"): is it a
  `judgement`?
- A fact or a judgement that states a legal conclusion ("is liable", "is entitled",
  "unlawfully"): does a rule decide it, so that it should be a `holds` condition?
- An input whose words are what a constitutive statement of the same reading establishes:
  should it be a `holds` condition on that statement?
- Two inputs that differ only in kind, or only in case, spacing or punctuation: are they
  one? Answering one leaves the other unknown.
- A constitutive statement with requirements: are they part of the test for the status, and
  so conditions, or a duty on somebody who already has it, and so a statement of their own?
  "Is a recognised body if it has a constitution" is the first, and "a recognised body
  shall have a constitution" the second. The targets differ on which one requirements mean
  (D35), and once the reading says, they no longer can.

**Why never an error.** The first two work from lists of English words and cannot know the
law. "The final report includes the type of threat that is likely to have triggered the
incident" is a fact about a report. They are asked only of a reading whose source is in
English, or does not say. The others look at the reading itself and work in any
language.

**Not in `validate`.** A host treats a validation warning as something wrong with the
document. These are for the person writing the reading, who may have already answered them.

**On the fixtures.** It asks 15 questions, in 7 of the 30 readings. One is whether "evidence
which the prosecutor thinks is sufficient" is a fact; another is whether "unlawfully
processed" is left to a person or decided by another provision. The fixtures are not
changed here: each question is to be decided on its own.

(Decided 22 December 2026.)
