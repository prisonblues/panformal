# Panformal.Kernel

The small Lean 4 library that panformal's Lean writer builds on. A file written with
`panformal -t lean` holds one reading of a legal text as data: parties, terms and
statements, with their conditions, timing and relations. This library gives that data
its types and one evaluation function, `Statement.applies`.

A generated file is a model of a reading. It proves nothing about the law.

The kernel has no dependencies (no Mathlib), so it builds in a few seconds.

## Get Lean

The pinned version is in `lean-toolchain` (Lean 4.29.1).

- With elan, Lean's version manager, the toolchain file picks the version for you:

  ```
  curl https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh -sSf | sh
  ```

- On NixOS or with Nix, `nix shell nixpkgs#lean4` gives `lean` and `lake`. Check that
  `lean --version` matches `lean-toolchain`; on 11 December 2026 nixpkgs had 4.29.1.

## Build and check

```
cd lean
lake build
lake env lean path/to/Model.lean     # check one generated file against the kernel
```

The tests compile every fixture's output when `lake` is on PATH, and skip that step
with a reason when it is not:

```
nix shell nixpkgs#lean4 -c uv run pytest -q -k lean
```

## Reading a file back

`panformal -f lean Model.lean -t json` reads a Lean file of data on this kernel back
into panformal's model (DECISIONS D18): the Lean writer's own output, or a file a person
writes with the kernel's types. The reader works out the value of each definition as
Lean would, for a documented subset of the language (definitions, structure instances,
constructors, lists and literals), and refuses anything else with its line number.
Theorems, examples and `#` commands are skipped: they check the data, they are not data.

Comments carry only provenance and words for people. In the writer's output the reader
reads them in the writer's form; in a person's file a doc comment before a statement is
its source when it is a quote, and otherwise the statement's description (D20). What a
round trip cannot carry (the reading's own IRI, a quote's prefix) is named in the loss
report.

## What the kernel holds

- `Belnap`: the four values `true`, `false`, `neither` and `both`, with `and`, `or` and
  `not` on the truth order and `join` on the knowledge order. Each value is the pair
  (told true, told false), so negation swaps the pair. A few laws are proved by
  `decide`: De Morgan, double negation, `neither` as the identity for `join`.
- `Inputs`: facts, judgements and the outcomes of other provisions, supplied by a
  person. Anything not supplied is `neither`; a judgement is never defaulted.
  Use `inputs.referenceFor "venue listed" "urn:example:register" .true` to
  answer one question about a register. Other questions about the same register
  stay open unless answered separately or through
  `inputs.reference "urn:example:register" value`.
- `Cond`: condition trees with `fact`, `judgement` and `reference` atoms.
- `Party` (with its parent), `Term`, `Source`, `TimeItem`, `Relation`, `Statement`,
  `Reading`, `Ambiguous`, `Norm` and `Document`.
- `Statement.applies`: no scope and no conditions gives `true`. Closed conditions
  ("only if", "means") decide it both ways, but only within the statement's scope
  (`Belnap.within`): where the scope fails or is unknown the answer is `neither`. Open
  conditions are sufficient only, so when they fail the answer is `neither`, not
  `false`.

Timing and relations are data. The kernel does not compute deadlines and does not
resolve overrides or conflicts between statements.

## Updating Lean callers from 0.2.0

The new `referenceAnswers` field defaults to no question-specific answers.
Existing uses of `({} : Inputs)`, named fields and `.reference` continue to work.
If you constructed inputs with `Inputs.mk f j r` or `⟨f, j, r⟩`, use
`{ facts := f, judgements := j, references := r : Inputs }` so Lean supplies the
default. Generated models need no changes.
