# s(CASP) examples for the reader tests

Eight published s(CASP) programs, written by people other than panformal, copied
unchanged. The tests read each one and compare the result with the pinned file beside
it: `<name>.model.json` for a program the reader reads, `<name>.refused.txt` (the exact
error) for one it refuses. `pytest --update-fixtures -k scasp_reader` rewrites those;
review the diff.

## From the s(CASP) pack

Source: [SWI-Prolog/sCASP](https://github.com/SWI-Prolog/sCASP), tag V2.0.2, commit
`962548162fbe4598ea5745fc728c5d8b207afd83` (fetched 11 December 2026). The four
`-scasp.pl` files are Logical English documents compiled to s(CASP), kept in that
repository as test programs (added by Jacinto Dávila, 2022).

| File | Path in that repository | What the reader makes of it |
|---|---|---|
| `birds.pl` | `examples/birds.pl` | reads: defaults with `not ab(X)` exceptions, classical negation, `#pred` words |
| `minicontract-scasp.pl` | `test/le_programs/minicontract-scasp.pl` | reads: a small contract, rules over scenario facts |
| `loanwithcure-scasp.pl` | `test/le_programs/loanwithcure-scasp.pl` | refused: arithmetic (`C#>=0`) |
| `citizenshiptrust-scasp.pl` | `test/le_programs/citizenshiptrust-scasp.pl` | refused: a sentence as an argument (`says_that(C, is_the_father_of(A, B))`) |

Licence: Apache License, Version 2.0 (the same licence as panformal); see
<https://www.apache.org/licenses/LICENSE-2.0>.

## From the s(CASP) encoding of Rule 34

Source: [smucclaw/r34_sCASP](https://github.com/smucclaw/r34_sCASP), commit
`2d9881f941c458755368afb401d9e988304d4615` (fetched 11 December 2026): an encoding of
rule 34 of Singapore's Legal Profession (Professional Conduct) Rules 2015.

| File | Path in that repository | What the reader makes of it |
|---|---|---|
| `test3_abducible.pl` | `test3_abducible.pl` | reads: two rules for `must_not/3` over `#abducible` inputs |
| `r34.pl` | `r34.pl` | refused: `#include 'lpdat.pl'` (the reader reads one file; `lpdat.pl` also uses `\=`) |

Licence: Copyright 2025 Singapore Management University. Licensed under the Apache
License, Version 2.0; see <https://www.apache.org/licenses/LICENSE-2.0>.

## Two more, pinned since D24

| File | Source | What the reader makes of it |
|---|---|---|
| `criminaljustice-scasp.pl` | SWI-Prolog/sCASP, tag V2.0.2 (commit above), `test/le_programs/criminaljustice-scasp.pl`; Apache-2.0 as above | refused: a list used as data (`member(B, [life, …])`, line 41). It encodes Directive 2010/64/EU art. 2 (right to interpretation) and Directive 2012/13/EU art. 7 (access to the materials of the case): a Logical English document compiled to s(CASP), with an exception predicate. The solver loads it and answers its query |
| `dascasp-r34.pl` | [smucclaw/docassemble-scasp](https://github.com/smucclaw/docassemble-scasp), commit `4a6599487227f5ac93a7ee0e1a040e907b6d567a`, `docassemble/scasp/data/static/r34.pl` (Jason Morris, 2021) | refused: a comparison (`Rule \= Other_Rule`, line 35). It is rule 34 as above, with the LPDAT defaults-and-argumentation rules inlined instead of `#include`d. The solver loads it with no syntax error; it has no `?-` query of its own (docassemble adds one) |

Licence of `dascasp-r34.pl`: Copyright 2025 Singapore Management University. Licensed
under the Apache License, Version 2.0 (the repository's LICENSE file); see
<https://www.apache.org/licenses/LICENSE-2.0>.
