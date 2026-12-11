# Lean examples written by hand

These files are panformal's own. No one has published Lean files written on
`Panformal.Kernel`, so there are no outside examples to vendor. Each file was written
by hand in the way a person would write one, not in the writer's layout: comma and
newline separated fields, `{ … }`, `where` and `⟨…⟩` forms, helper definitions, a
`{ s with … }` update for an alternative reading, Lean's coercion to `some`, line
comments, prose doc comments, and `theorem` and `example` checks.

| File | Reads | Shows |
|---|---|---|
| `tenancy-deposits.lean` | Housing Act 2004, section 213 | quotes in comments read back as sources; a shared `Cond`; a `Document` |
| `consumer-cancellation.lean` | Consumer Contracts Regulations 2013, regulations 29 and 34 | no `Document`; `Cond.or` and `Kind.right` spelled in full; an `Ambiguous` built with `⟨…⟩`; a `theorem` the reader skips |
| `working-time-leave.lean` | Working Time Regulations 1998, regulations 13, 13A and 14 | a `section` and `namespace`; a decimal bound (1.6 weeks as `⟨16, 1⟩`); `.not`; a closed condition; an override |

`<name>.panformal.json` beside each file pins the model the reader makes of it, and
`<name>.imports.json` what it could not carry: each `theorem` and `example`, which are
checks, not data (`pytest --update-fixtures -k lean_example` rewrites both). The tests
also compile each file against the kernel with Lean.

Only `tenancy-deposits.lean` quotes the law. Its quotes are copied from section 213 on
legislation.gov.uk (<http://www.legislation.gov.uk/ukpga/2004/34/section/213>, the
version valid from 22 June 2026, fetched on 11 December 2026), Crown copyright, used
under the Open Government Licence v3.0. The quotes avoid the words that amendment
markup on that page shows twice ("a shorthold an assured"). The other two files
paraphrase and quote nothing; their readings are illustrations, not legal advice.
