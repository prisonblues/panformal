# Changelog

## Unreleased

- **How a step ended (`outcome`, D31).** A `holds` atom may say `performed`, `expired` or
  `breached`. Every format reads and writes it. The L4 reader now tells `HENCE` after a
  MUST (performed) from `HENCE` after a SHANT (expired), reports that `HENCE` and `LEST`
  on a MAY depend on the L4 release, and no longer reads `LEST` on a MAY as a reparation.
- **Periods that run from several events (`beginnings`, D32).** A time item may name the
  events it runs from the `latest` or the `earliest` of, beside `has_beginning`.
  LegalRuleML, JSON, Lean and s(CASP) carry them as data, L4 and Catala in a comment.
  The Limitation Act and Consumer Rights Act fixtures use it.
- **Presumptions (`presumption`, D33).** A constitutive statement may say that what it
  establishes is presumed: `rebuttable`, `conclusive` or `unstated`, with the party who
  must prove the contrary and the words that say so. The profile checker has a new rule,
  C26. Two new fixtures (AI Act Articles 40 and 42, Product Liability Directive Article
  10), and the Animal Welfare Act's two presumptions are marked.
- **L4 split over several files (D34).** The L4 reader reads a file together with the
  modules it imports, as one document; each statement keeps the source of its own file.
  The command line finds modules beside the input; a library caller passes
  `modules=load_modules(text, "l4", folder)` to `read` or `read_with_imports`, or a third
  member of a `convert_many` item. Import rings, a name two files declare and a name that
  is not imported are refused.
- **Cases (D35).** Worked examples of a reading, in a JSON file beside it: what is known,
  and what each statement should then say. `panformal tests READING CASES` checks that
  they fit; with `-t l4`, `catala`, `scasp` or `lean` it writes them as that format's own
  tests (`validate_cases` and `write_tests` in the library). What a target cannot test is
  listed with the reason.
- **`panformal lint` (D36).** Questions to ask of a valid reading, as warnings: a fact
  whose words are a standard or a legal conclusion, an input that asks what another
  statement establishes, inputs that differ only in kind or spelling, and requirements on a
  constitutive statement. It never fails.
- **Compatibility.** A writer plugin's coverage table needs an entry for each new
  construct: `outcome`, `time.beginnings`, `presumption` and `presumption.burden`. In the Lean kernel, exhaustive matches over `Cond` need a case for
  `.outcome`.

## 0.4.0

- **First-class exclusive disjunction (`xor`).** Added 1-of-n exclusive
  disjunction (`op: "xor"`, `>= 2` children) across the IR schema, validation,
  verification, all seven output targets, and the Rust native renderer:
  - **LegalRuleML 1.0:** encoded via `<lrml:Paraphrase>` / `pf:exclusiveOr`
    and lowered faithfully to `(⋁ c_i) ∧ ⋀_{i<j} ¬(c_i ∧ c_j)` with lossless
    round-trip read-back.
  - **Lean 4:** added `Cond.xor` and `Belnap.xorList` in `Panformal.Kernel`.
  - **Catala, L4, s(CASP):** native exclusive-choice lowering (`one_of` in
    Catala, explicit pairwise exclusion in L4 and s(CASP)) with full reader
    round-trip and external checker verification.

## 0.3.0

- **Lossless Lean 4 format (D30, output version 5).** `Panformal.Kernel` now
  carries `SourceLink` provenance, `Document.base`, `Party.sourced`,
  `Cond.sourced`, `Term.definedBy`/`source`, `TimeItem.source`,
  `Relation.source`, `Statement.description`/`actionSource`/`objectSource`/
  `source`/`jurisdiction`, and `Ambiguous.source`/`jurisdiction` as Lean data,
  with transparency theorems `Cond.eval_sourced`, `Party.isA_sourced_left` and
  `Party.isA_sourced_right`. Every construct in the `lean` coverage table is
  `full` across both the Python reference implementation and the Rust
  accelerator.
- **Lean and validation fixes.** Isolated generated Lean modules under
  `Panformal.Reading.<name>` to avoid collisions with Lean stdlib namespaces;
  checked `primary_source.same_as`, `primary_source.version_date`, trailing
  newlines in keys/dates, and non-finite float durations in validation;
  canonicalized integral float durations; made Lean role reading iterative;
  refused inexact hand-written Lean decimals and duplicate provenance/norm
  definitions; and closed silent comment-loss paths in `lean_read.py`.
- **Compatibility.** Named Lean structure literals and `Party.mk` remain
  source-compatible because new fields default to `none`; positional `⟨…⟩`
  construction and exhaustive matches over `Party`/`Cond` require updating for
  the new fields and `.sourced` constructors. The LegalRuleML profile version
  remains 0.1.

## 0.2.0

- Added a Linux x86-64 wheel with Rust validation and rendering for all seven
  output formats. Python users keep the existing API and CLI. A portable
  Python wheel remains available.
- Added native read-back for generated Lean and JSON with the existing
  Python diagnostics on fallback. Verification caches distinguish builds.
- Added `read_structure` for foreign LegalRuleML and the versioned `ruleml`
  JSON extension. Schema-valid foreign slots attached to an Atom or Expr
  now trigger structural preservation in the ordinary reader.
- **Compatibility**. L4, Lean, Catala and s(CASP) refuse models containing
  foreign structure. Re-import old projections from the original XML to
  recover omitted constraints. Older clients must reject unfamiliar
  extensions. The profile version remains 0.1.
- Added a foreign RuleML row to CLI coverage and separate structural and
  execution statuses to the ledger for interchange documents.
