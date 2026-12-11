# Catala examples for the reader tests

Twelve Catala programs written by people outside panformal, copied unchanged. The
tests read each one and compare the model with the pinned `<name>.model.json` beside it,
and what the reader could not carry with `<name>.imports.json` (each import entry, with
its line and, where the reader knows it, its place in the model); for a file the reader
refuses, they pin the exact refusal (`pytest --update-fixtures -k catala_example`
rewrites the pinned files; review the diff). Each English file but `section_121.catala_en`
passes `catala typecheck --no-stdlib` with Catala 1.3.2.

Every file the reader reads is approximated, not exact: each comparison, pattern test or
field of the program's data is read as a fact in its words (`Catala comparison`,
`Catala pattern test`, `Catala field`), and each internal boolean is read in place
without its name (`Catala local definition`).

| File | Where it comes from | What the reader makes of it |
|---|---|---|
| `nsw_art_union.catala_en` | catala-examples, `NSW_community_gaming/` | one statement, `authorized`: comparisons of money, enumeration tests and a boolean field, read through five internal booleans |
| `nsw_charity_housie.catala_en` | the same | the same, with arithmetic inside a comparison and `#`-commented code |
| `nsw_club_bingo.catala_en` | the same | `not` and `or`; a `###` heading with no words |
| `nsw_draw_lottery.catala_en` | the same | `with pattern` over an enumeration field |
| `nsw_no_draw_lottery.catala_en` | the same | an integer comparison |
| `nsw_progressive_lottery.catala_en` | the same | indented law text, a bracketed condition |
| `nsw_social_housie.catala_en` | the same | headings at three levels, which give each atom its provision; the headings above the statement's own are reported (`Catala heading`) |
| `section_121.catala_en` | catala-examples, `us_tax_code/section_121.catala_en` (26 U.S.C. § 121, exclusion of gain from the sale of a principal residence) | refused: its output `output_periods` is a list of periods |
| `section_132.catala_en` | catala-examples, `us_tax_code/` | refused: its outputs are money and decimal values |
| `tutorial_end_2_2.catala_en` | the Catala book, `examples/` | refused: its output `income_tax` is a money value |
| `rozdzial_3.catala_pl` | catala-examples, `polish_taxes/podatek_od_czynnosci_cywilnoprawnych/rozdzial_3.catala_pl` (Polish Act on the tax on civil law transactions, chapter 3, art. 7) | refused by name: "this is Polish Catala (`deklaracja`); this reader reads English Catala only" |
| `droit_successions.catala_fr` | catala-examples, `droit_successions/droit_successions.catala_fr` (French Code civil, articles 912 to 917) | refused by name: "this is French Catala (`déclaration`); this reader reads English Catala only" |

## Sources and licences

- [CatalaLang/catala-examples](https://github.com/CatalaLang/catala-examples) at commit
  `7a54cf7ab49c374352e3aa6508bf06f71212e3c6` (fetched 11 December 2026). Licensed
  under the Apache License, Version 2.0 (the same licence as panformal); see
  <https://www.apache.org/licenses/LICENSE-2.0>. The NSW files carry their authors'
  copyright lines: Aïda Ibrahim and Hugo Gimbert (LaBRI, CNRS, Université de Bordeaux,
  Université de Nantes), and for `nsw_social_housie.catala_en` Aïda Ibrahim.
- [CatalaLang/catala-book](https://github.com/CatalaLang/catala-book) at commit
  `9ff745127c2b16db8d4dad57904a69fc70fb0ef2` (fetched 11 December 2026). The Catala
  book © 2025 by the Catala team, licensed under Creative Commons Attribution 4.0
  International (CC BY 4.0); see <https://creativecommons.org/licenses/by/4.0/>. The
  file is not modified.
- `section_121.catala_en`, `rozdzial_3.catala_pl` and `droit_successions.catala_fr` come
  from catala-examples at the same commit, under the same licence, and are not modified.
  They were added on 11 December 2026. Each passes `catala typecheck` with Catala 1.3.2
  and its standard library (set up with `clerk start`); `droit_successions.catala_fr`
  and `section_121.catala_en` need the library, so they fail with `--no-stdlib`, and
  the tests run the checker (with `--no-stdlib`) on the other English files only.
