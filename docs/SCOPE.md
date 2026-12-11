# panformal: scope

## The problem

Machine-readable legal rules live in incompatible languages:

- **LegalRuleML** (OASIS standard): an XML language for legal norms, with deontic
  operators, defeasibility and overrides, and links back to the source text.
- **L4** (Legalese): a typed language for rules and contracts, with tools for
  running and checking them.
- **Catala** (Inria): code written beside the legal text it implements, built on
  default logic; used for tax and benefits law.
- **Lean 4**: a proof assistant, increasingly used to model rules and prove
  properties of the model.
- **Prolog-family rule languages** (s(CASP), Logical English, Blawx): executable
  rules with explanations.
- **Product JSON**: each legal-technology product holds its own structured readings
  of the law.

Work done in one language stays there. A reading made in LegalRuleML cannot be run in
L4 or reasoned about in Lean without rewriting it by hand.

## What panformal is

A converter, shaped like pandoc:

- **Readers** parse a source format into one shared intermediate representation
  (the IR).
- **Writers** render the IR into a target format.
- **Every conversion reports its losses.** Each construct the target cannot express
  is listed by name and location in a machine-readable report. Nothing is dropped
  silently.
- **Provenance travels.** Every part of a rule keeps its link to the source text (a
  document identifier plus the exact quoted words, or their position) through every
  conversion that can carry it.

## What panformal is not

- **Not an extractor.** It does not read legal prose and produce rules. Its inputs
  are already-structured rules.
- **Not a reasoner.** It does not run rules on facts or prove anything. Writers
  produce inputs for tools that do (an L4 runtime, Lean, a Prolog engine).
- **Not a judge of meaning.** A conversion preserves the structure it is given. It
  makes no claim that the input reads the law correctly, and generated output says so.
- **Not a store of legal content.** It ships converters, a schema and small test
  fixtures, never a corpus.

## Principles

1. **The IR is small and explicit.** It holds what the formats share, plus the
   things a faithful legal representation cannot do without (below). It grows only
   when a real format needs it.
2. **Loss is reported, never hidden.** A writer that cannot express something says
   so. The report is part of the output contract, and tests pin it.
3. **Judgement is not computation.** An open-textured term ("appropriate", "undue
   delay") is carried as a judgement point, never as a boolean that can be set. A
   writer for an executable target renders it as an input that a person supplies.
4. **Unknown has kinds.** "No fact supplied", "needs judgement", "two readings",
   "not modelled", "unresolved reference" and "two norms conflict" are kept apart.
5. **Conflicts are represented, not resolved.** An override exists only where the
   input says so. panformal never infers lex specialis or lex posterior.
6. **Time is typed.** Periods carry a value, a unit, a counting convention, a start
   event and a comparator. Dates of application are kept separate from dates of
   validity.
7. **Round trips are the main test.** A reader and writer pair for one format must
   round-trip its own fixtures without loss.

## Users

- People who write rules in one language and want them in another.
- Products that hold structured readings of law and want to export to open formats.
- Researchers comparing formalisms on the same rule.

## Clean room

panformal is built from public specifications, public documentation and public
examples only: the OASIS specifications, the L4, Catala and Lean documentation and
open-source repositories under their own licences, and hand-written fixtures from
public statute text (EUR-Lex reuse terms, the UK Open Government Licence).

It must not use, copy or be derived from any employer's or client's code, schemas,
data or internal documents. A product-specific JSON format is supported only once
that product has published its format openly, and then only from the published
documentation.
