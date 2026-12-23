# L4 examples for the reader tests

Seven files from the L4 project, copied unchanged. The tests read each one and compare
what the reader does with the pins beside it: the model (`<name>.model.json`) and what
the reader could not carry (`<name>.imports.json`), or, for a file the reader refuses,
the exact refusal (`<name>.refused.txt`). `pytest --update-fixtures -k l4_example`
rewrites them; review the diff. Each file passes `l4 check` (CLI 1.6.114) with no
diagnostics.

Source: [legalese/l4-ide](https://github.com/legalese/l4-ide) at commit
`8252640cc879541907e9a9cbe71911af379ba14d` (fetched 11 December 2026).

| File | Path in that repository | What it shows | What the reader does |
|---|---|---|---|
| `delivery-obligation.l4` | `doc/concepts/legal-modeling/delivery-obligation.l4` | MUST, WITHIN, HENCE FULFILLED, LEST BREACH BY … BECAUSE, #TRACE | reads it; the #TRACE tests are lost |
| `sale-contract.l4` | `doc/courses/foundation/sale-contract.l4` | a HENCE chain and a LEST that gives a permission (MAY) | reads it; the #TRACE test is lost |
| `wedding-vows-example.l4` | `doc/courses/foundation/wedding-vows-example.l4` | RAND of two rules, SHANT, `§` sections, a comma-separated DECLARE | reads it; the #TRACE tests are lost |
| `encoding-legislation-example.l4` | `doc/tutorials/getting-started/encoding-legislation-example.l4` | DECIDE … IF over GIVEN booleans, NOT, WHERE, #ASSERT | reads it; the WHERE definitions are approximated, the tests lost |
| `british-citizen-act.l4` | `jl4/examples/legal/british-citizen-act.l4` | British Nationality Act 1981, section 1 (citizenship by birth; the file calls it the "British Citizen Act"): ASSUME functions over a Person type, a list of territories, `^` ditto marks | refused at line 5: a `TYPE` declaration |
| `ny-environmental-7.3.l4` | `jl4/examples/legal/ny-environmental-7.3.l4` | 16 NYCRR § 7.3 (environmental review procedures): records, dates, IMPORT of prelude and daydate, `@ref` | refused at line 62: an action with arguments |
| `anti-social.l4` | `jl4/examples/legal/anti-social.l4` | the words of section 43(1) of the Anti-social Behaviour, Crime and Policing Act 2014 (community protection notices; the file names no Act): DECIDE … IF with AND/OR layout, WHERE, `OF` application; "satisfied on reasonable grounds" | refused at line 11: a `TYPE` parameter |

The last three were vendored on 11 December 2026 and pinned on the same day
(DECISIONS D23). `work/research/encoded-laws.md` records how they were chosen.

The `modules/` folder holds an example of our own, a made-up library's rules split over
three files, for `tests/test_l4_modules.py` (DECISIONS D34).

The `stress/` folder holds third-party, AI-written encodings of real law, which are not
trusted readings; its own README and `tests/test_l4_commons.py` say how they are used.

## Licence

Copyright 2025 Singapore Management University. Licensed under the Apache License,
Version 2.0 (the same licence as panformal); see
<https://www.apache.org/licenses/LICENSE-2.0>. The files are not modified. The
Alcohol Act in `encoding-legislation-example.l4` is imaginary, as the file says.
