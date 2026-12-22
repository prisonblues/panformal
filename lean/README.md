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

Provenance, descriptions, jurisdictions and the reading's base IRI are carried as data
on the kernel's types, so a round trip through panformal's Lean writer is lossless
(DECISIONS D30). In a hand-written file that omits those fields, the reader still reads
quotes and descriptions from comments (D20).

## What the kernel holds

- `Belnap`: the four values `true`, `false`, `neither` and `both`, with `and`, `or` and
  `not` on the truth order and `join` on the knowledge order. Each value is the pair
  (told true, told false), so negation swaps the pair. A few laws are proved by
  `decide`: De Morgan, double negation, `neither` as the identity for `join`.
- `Inputs`: facts, judgements and the outcomes of other provisions, supplied by a
  person. Anything not supplied is `neither`; a judgement is never defaulted.
- `SourceLink`: provenance as data (`source`, `ref`, `quote`, `quotePrefix`), where
  `source := none` means the document's own source.
- `Cond`: condition trees with `fact`, `judgement`, `reference` and `outcome` (how a
  statement ended: `performed`, `expired` or `breached`) atoms, optionally
  wrapped with `sourced` for provenance (`Cond.eval` unwraps it; proved by
  `Cond.eval_sourced`).
- `Party` (with its parent, and optional `sourced` provenance; `Party.isA` unwraps it,
  proved by `Party.isA_sourced_left` and `Party.isA_sourced_right`), `Term` (with
  `definedBy` and `source`), `Source`, `TimeItem` (whose
  `beginnings` is a `Pick`, latest or earliest, over events), `Relation`, `Presumption`
  (its `kind`, and optional `burden` and `source`), `Statement` (with `presumption`,
  `description`, `actionSource`, `objectSource`, `source` and `jurisdiction`), `Reading`,
  `Ambiguous`, `Norm` and `Document` (with `base`).
- `Statement.applies`: no scope and no conditions gives `true`. Closed conditions
  ("only if", "means") decide it both ways, but only within the statement's scope
  (`Belnap.within`): where the scope fails or is unknown the answer is `neither`. Open
  conditions are sufficient only, so when they fail the answer is `neither`, not
  `false`.

Timing and relations are data. The kernel does not compute deadlines and does not
resolve overrides or conflicts between statements.
