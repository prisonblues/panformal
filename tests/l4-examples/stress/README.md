# L4 stress set: AI-generated encodings of real law (not trusted readings)

**These files were written by AI, not by people, and a third party published them.** The
source repository says each encoding was made by a Claude Code session (its `encoding.json`
files name the encoder, for example "31 Sonnet 5.5 agents (claude-sonnet-5-5) working in
parallel"). Every one is marked `draft`, and the repository states that no lawyer has
reviewed any of them.

They are here for one purpose: to test whether panformal's L4 reader reads or refuses
real-world L4 sensibly. They are **not trusted readings of the law**. Never use them, or
anything the reader makes from them, as an expected meaning, a fixture or a source for a
reading. The maintainer allowed them on that condition.

`tests/test_l4_commons.py` pins what the reader does with each one (DECISIONS D23): the
model and its import entries (`<name>.model.json`, `<name>.imports.json`), or the exact
refusal (`<name>.refused.txt`). Those pins record the reader's behaviour, not the law. They
sit in this subfolder so the example tests, which glob the top level of
`tests/l4-examples/`, do not pick them up. `work/research/l4-commons.md` records what the
reader did with each one before D23.

| File | What the reader does (D23) |
|---|---|
| `psa-1999-s39.l4` | reads 2 statements |
| `coa30-regulative.l4` | reads 15 statements; each `WITHIN n` is a deadline with no unit |
| `snap5-s2025-duties.l4` | reads 18 statements, including the nested `HENCE (PARTY …` chains |
| `bkv-law.l4` | refused at line 61: a rule applied to arguments |
| `cp-vigencias.l4` | refused at line 29: `YMD` applied to arguments (a date) |
| `ei-core.l4` | refused at line 43: `FLOOR` applied to arguments |
| `dc-income-tax.l4` | refused at line 50: a `TYPE` parameter |
| `itra-rates.l4` | refused at line 65: a `TYPE` parameter |

## Source

- Repository: <https://github.com/legalese/commons> ("L4 Commons")
- Commit: `c3aa77b1de7a4ac080289da26c42625f53d223dc` (11 December 2026; shallow clone made
  on 11 December 2026)
- Licence: Apache License, Version 2.0 (the repository's `LICENSE` file, SHA-256
  `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`). The repository's
  `NOTICE` reads: "Copyright 2026 Legalese Pte. Ltd. and contributors". Its README says:
  "Everything authored here — encodings, cases, schemas, harnesses, reports — is licensed
  under Apache-2.0" and "Quoted legal text carries its own terms, recorded per subject in
  `SOURCE-LICENSE.md`".
- The files are copied byte for byte and not modified. Each passes `l4 check --json`
  (CLI 1.6.114, `PANFORMAL_L4` in `work/scripts/allchecks.sh`) with `"ok": true` and no
  diagnostics, in its original folder and here. None of them imports a module of its own
  encoding: the only imports are L4's built-in `prelude` and `daydate`.

## Files

Paths are under `subjects/` in that repository.

| File | Path | What it encodes | Terms of the quoted legal text |
|---|---|---|---|
| `psa-1999-s39.l4` | `au/diplomatic-appointments-lqa/psa-1999-s39.l4` | Public Service Act 1999 (Cth) ss 7 and 39 (Heads of Mission), as a boundary module of an encoding of a 2026 Bill | Commonwealth of Australia, CC BY 4.0 (Federal Register of Legislation); the subject has no `SOURCE-LICENSE.md` |
| `itra-rates.l4` | `au/income-tax-rates-act-1986/encodings/naive-2026-10/itra-rates.l4` | Income Tax Rates Act 1986 (Cth): s 3 definitions, s 12(1), Schedule 7, ss 16, 18, 20(1), 23(2) and (6), 23AA | Commonwealth of Australia, CC BY 4.0 |
| `coa30-regulative.l4` | `uk/companies-act-2006/encodings/legalese-sonnet-5.5/coa30-regulative.l4` | Companies Act 2006 (UK), Schedules 10 to 13 (supervision of statutory auditors), as regulative rules | Crown copyright, Open Government Licence v3.0 |
| `snap5-s2025-duties.l4` | `us/food-and-nutrition-act-of-2008/encodings/legalese-sonnet-5.5/snap5-s2025-duties.l4` | Food and Nutrition Act of 2008, 7 U.S.C. 2025(c)(8), (j), (k)(2), (k)(4) and 2028(b), as regulative rules with deadlines | US federal work, public domain (17 U.S.C. 105) |
| `dc-income-tax.l4` | `us/dc/code-of-the-district-of-columbia-title-47-taxation-licensing/encodings/baseline-2026-10/dc-income-tax.l4` | Code of the District of Columbia, Title 47, Chapter 18 (individual income tax of a resident) | Public domain, as the DC Council's site states |
| `ei-core.l4` | `ca/employment-insurance-act/encodings/baseline-2026-10/ei-core.l4` | Employment Insurance Act (S.C. 1996, c. 23) and Employment Insurance Regulations (SOR/96-332) | Open Government Licence – Canada 2.0, as the encoding's `SOURCE-LICENSE.md` records |
| `cp-vigencias.l4` | `br/codigo-penal-1940/encodings/legalese-2026-09/cp-vigencias.l4` | Código Penal (Decreto-Lei 2.848/1940): the dates on which amending laws came into force | Not protected by copyright (Lei 9.610/1998, art. 8) |
| `bkv-law.l4` | `de/bkv-1997/encodings/legalese-sonnet-5.5/bkv-law.l4` | Berufskrankheiten-Verordnung § 9(5), Informationsfreiheitsgesetz §§ 1 and 3, SGB VII § 9(1a), Grundgesetz Art. 80(1) | Official works, no copyright (UrhG § 5) |

Attributions that the terms of the quoted text ask for:

- Sourced from the Federal Register of Legislation: "Public Service Act 1999" and "Income Tax
  Rates Act 1986", Commonwealth of Australia, licensed under CC BY 4.0
  (<https://creativecommons.org/licenses/by/4.0/>).
- Contains public sector information licensed under the Open Government Licence v3.0.
- Contains information licensed under the Open Government Licence – Canada.

SHA-256 of the files:

```
ed655d2d9239aa49d16702e5ea0fcd326ec236fe72d17245b896ca404341c339  psa-1999-s39.l4
c872f2164f29b878cb3b5d9a977cf4ac516124ba528745a7ce4f7bae8fb7072e  itra-rates.l4
2b71d404f226ecf02e6c75bea6f444ca9b65a5f324c4b0837ac5b0354d0db8f1  coa30-regulative.l4
40c03abf58b9766803ccaa0066580e56c63a3d13da95bcf5838de0d08222b359  snap5-s2025-duties.l4
c2017252c3705052d8804d34cc7c9328b9b81a18847322436475790433c42646  dc-income-tax.l4
70a6cc2a94e6fa05bc6ebde8d43f13013587297a31078fae33aaea4982f277db  ei-core.l4
665ca8a50a454f80c5dc7978f95c27fc1ca4ace59d18327403566ac3ec16df10  cp-vigencias.l4
0cb0f9bbda1e4b8917b50f011405984f579dea95b0f7c904e5b7fd7e6f1b102f  bkv-law.l4
```
