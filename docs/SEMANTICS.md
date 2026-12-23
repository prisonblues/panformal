# What a reading means, and what each executable target keeps

A reading says when each statement holds. Four writers produce code that can be run:
Lean, Catala, s(CASP) and L4. None of them can say everything the reading says, and
they lose different things. This page states the meaning once (section 1), says how it
is tested (section 2), and then says, for each target, which outcomes it keeps and how
each of Belnap's four values appears there (section 3).

The tests are in `tests/test_oracles.py`. Their cases, in `tests/oracles/cases.py`,
are tiny made-up documents whose answers were worked out by hand from section 1. They
are not taken from any writer's output. DECISIONS D24 records why they exist.

## 1. The reference semantics

This restates SPEC section 2.2 and the evaluation the writers agree on in DECISIONS
D10, D11 and D22. Where those differ, this section is the one the tests check against.

**Values.** Every condition and statement has one of Belnap's four values: `true`,
`false`, `neither` (nobody has said) and `both` (the evidence says yes and no). Write
each as a pair (told true, told false): true is (1, 0), false (0, 1), neither (0, 0)
and both (1, 1).

**Inputs.** A fact, a judgement and a reference (a `holds` atom) are all inputs. Each
takes the value it is given, and `neither` when nobody gives one. Nothing defaults an
input. A judgement is a person's to make: when nobody makes it, it is `neither`, and it
can never decide a statement by itself.

**Operators.** On the pairs:

- not (t, f) = (f, t);
- and: told true when both are told true, told false when either is told false;
- or: told true when either is told true, told false when both are told false;
- xor (exclusive disjunction, "exactly one holds"): told true when one limb is told true
  and every other limb is told false; told false when all limbs are told false or at
  least two limbs are told true. On the three Kleene values (`true`, `false`, `neither`)
  this agrees identically with `(⋁ c_i) ∧ ⋀_{i<j} ¬(c_i ∧ c_j)`.

So `both and neither` is `false`, and `both or neither` is `true`. These are the
truth-order meet and join of Belnap's lattice.

**A statement's own value.** Let s be its scope's value (true when it has none) and c
its conditions' value (true when it has none).

- *Closed* (`closed`): within(s, c) = (s told true and c told true, s told true and c
  told false). Within the scope it is c; outside the scope, or where the scope is
  unknown, it is `neither`.
- *Open*: only the evidence for is kept: `true` when within(s, c) is told true, and
  `neither` otherwise. An open statement is never `false`.

**Overrides.** An override is an exception. The *trigger* of an overriding statement
S is its scope and its conditions (s and c, not its own value: open conditions never
make that false), and for a reparation also the breach it repairs. S's exception is

    exception(S) = trigger(S) and not ab(S)

where ab(T) is the `or` of the exceptions of every statement that overrides T. A
statement T that is overridden is

    value(T) = own(T) and not ab(T).

So T is false once an exception to it is told true; true only when its own value is
true and every exception is told false; and neither while an exception is unknown. An
exception to an exception restores the rule once the second one is told true.

**Override cycles.** Where statements override each other in a cycle, none has
priority, so an override inside the cycle is a conflict, not an exception. Each member
keeps its own value and is also told false where a member that overrides it has its
trigger told true. Two members both told true are therefore both `both`.

**Reparations.** A statement that repairs a duty T is triggered by T's breach:
breached(T) = value(T) and not performed(T) (for a prohibition, and performed(T)). A
remedy with no conditions of its own is open, so it is `true` on a breach told true and
`neither` otherwise.

**Outcomes.** A `holds` atom may ask how the statement it names ended: performed, expired
or breached. Each is an input of its own, keyed by the target and the outcome, and none
is derived from another or from whether the target holds. So a step told performed is
`neither` for breached until someone says.

**Presumptions.** A presumption is evaluated as any other statement: it is `true` when its
conditions are. The mark says that `true` means presumed, not proved, so a consumer can
keep the two apart. No target gives the rebuttal an effect of its own. Where the text
makes it a condition ("unless the contrary is proved"), it is one.

**Requirements.** What a duty requires says how it is met, and changes no value here. For
a constitutive statement with requirements the targets differ: L4 and s(CASP) say it holds
only when they are met, Lean and Catala give them apart. Which is right depends on the
text, so a reading should say: what the status turns on is a condition, and what is asked
of somebody who has it is a duty of its own. `panformal lint` asks. No fixture has such a
statement, and cases do not test one (section 4).

**Readings.** An ambiguous statement says what the chosen reading says. At most one
reading can be chosen at a time. A choice of two is not a reading at all, and a
document read with no reading chosen says nothing about the statement.

## 2. How it is tested

Each case in `tests/oracles/cases.py` is a document and a table: a row per set of
inputs, and the value each statement should have. The tables are hand-made, and a test
checks each row against the same rules written as formulas (`FORMULAS` in
`test_oracles.py`), so a slip in either shows. The cases:

| Case | What it covers |
|---|---|
| `atoms` | each kind of atom (fact, judgement, reference) in all four values, through and, or and not; closed and open |
| `scope` | a closed and an open statement with a scope, in all sixteen pairs of scope and condition values |
| `override` | an override and an exception to it (a chained override) |
| `scoped-override` | an overriding statement with a scope: its trigger is scope and conditions |
| `cycle` | two statements that override each other |
| `reparation` | a remedy that applies on the breach of a duty |
| `alternatives` | an ambiguous statement with two readings: each chosen, none, and both at once |
| `unsupplied` | a judgement nobody supplies, alone and beside a fact that decides |
| `xor` | binary and ternary exclusive disjunction across all four values (and open vs closed) |
| `outcome` | the three ways one step ends and whether it holds, each supplied apart from the others |

Each case is run through every target: Lean (`#eval` of `Norm.applies` through the
kernel), Catala (the `Reading` scope, interpreted), s(CASP) (queries for `applies` and
`-applies`, `conflict/2` and `conflicting_input/1`) and L4 (`#EVAL`). Each answer is
compared with the table, or, where the target cannot say the answer, with the mapping
in section 3. A failure is either a writer bug or a mapping missing from this page.

## 3. What each target keeps

| | Lean | Catala | s(CASP) | L4 |
|---|---|---|---|---|
| values | all four | three: Yes, No, Unknown | applies, -applies, or neither; a conflict is reported, never a value | TRUE (or PARTY … for a duty), FALSE (or FULFILLED), REFUSE, or a stop |
| an input both ways | `.both` | cannot be given | reported by `conflicting_input/1`; the input is then unknown | cannot be given |
| and, or, not | exact | exact (Kleene's strong operators) | exact | from the left: stops at the first input nobody supplied |
| scope, open and closed | exact | exact | exact | exact when every input is supplied |
| overrides | kept as data: the value is the statement's own | exact | exact | exact when every input is supplied; the override is read first |
| override cycles | kept as data | `both` is a conflict error; one step round, so an Unknown can make both members Unknown | each member keeps its own value; `conflict/2` reports `both` | REFUSE "conflict" for `both` |
| reparation | kept as data: the remedy's own value | no form: the remedy's own value | exact, with `performed/1` as an input | a `LEST`; `#EVAL` of the remedy alone gives its own value |
| readings | every reading is written; `Norm.applies` uses the primary | the primary | only the chosen one; two at once is no model | the primary |
| an unsupplied judgement | `neither` | `Unknown` | unproved both ways | a stop, or REFUSE |

### Lean

The kernel (`lean/Panformal/Kernel.lean`, D8) evaluates conditions, scopes and closure
in all four values, exactly as section 1 says: every row of `atoms`, `scope` and
`unsupplied` matches, including the rows with `both`. Overrides, reparations and the
choice of reading are kept as data and not evaluated, so `Norm.applies` gives a
statement's own value, and an ambiguous statement's is its primary reading's. To get
another reading's value, evaluate that reading's own definition.

### Catala

`Answer` has three values (D10). `Unknown` is `neither`. An input cannot be `both`, so
the rows that give one are not run. Overrides are Catala exceptions and match section
1 in every row, including the chained and scoped overrides. In a cycle, two members
told true stop the scope with Catala's conflict error, which is how `both` appears, and
the error aborts the whole scope. The writer looks one step round a cycle, so where one
member is told true and the other's conditions are `Unknown` it gives `Unknown` to
both, where section 1 says the first is `true` and the second `false`. That answer is
weaker, never wrong. Reparation has no form, and the ambiguous statement is its primary
reading.

### s(CASP)

A statement is `true` when `applies(s)` is proved, `false` when `-applies(s)` is
proved, and `neither` when neither is (D11). s(CASP) cannot prove both `p` and `-p`:
the program would have no model. So `both` is never a statement's value. It appears in
two other ways, both of which a query can see:

- *Conflicting findings.* Inputs are given as findings, `finding(fact(x)).` or
  `finding(-fact(x)).`. Two findings that contradict each other are not used: the input
  stays unknown, and `?- conflicting_input(I).` names it. So s(CASP)'s answer for a row
  with a `both` input is section 1's answer for the same row with that input unknown,
  and the conflict is reported beside it. (A bare fact, `fact(x).` with `-fact(x).`,
  still leaves no model; findings are the form that can be told apart.)
- *Override cycles.* Each member keeps its own value, and `conflict(t, s)` is proved
  when both apply. Section 1 also tells a member false where another member that
  overrides it is surely triggered; s(CASP) does not, since that would make two members
  told true contradict and leave no model.

Everything else matches section 1 exactly, including reparations (with
`performed/1` as an input) and chained and scoped overrides. A reading is used only
when chosen, by `choose(reading(p, r))` or, for every statement with no other choice,
`choose(primary_readings)`. With no choice the ambiguous statement is `neither`; two
readings of one statement violate a constraint, and the run has no model.

With `choose(abduction).` s(CASP) may assume inputs nobody found. Such an answer is
hypothetical, not a value of the statement: its model holds `hypothetical` and each
`assume_true(...)` or `assume_false(...)`, and its justification says the input was
assumed (not found). `?- applies(s), findings_only.` asks for answers that rest on
findings alone. The oracle tests run without abduction.

### L4

L4 is two-valued (D9). An input is TRUE, FALSE or an `ASSUME` with no value, so `both`
cannot be given, and those rows are not run. A rule gives TRUE (for a duty,
`PARTY …`), FALSE (for a duty, `FULFILLED`), or REFUSE where the reading gives no
answer: open conditions not met, outside the scope, or a conflict in a cycle. L4
evaluates from the left and stops at the first input nobody supplied, even where a
later one would decide. So where an input is unsupplied, L4 may stop where section 1
gives `true` or `false`. In the cases, it does so for:

- `j or r` with j unsupplied and r true: j is read first (`atoms`);
- `x and j` with x unsupplied and j false (`atoms`);
- an overridden statement whose overrider's own exception is unknown: the override is
  read first, so the rule stops before its own conditions decide it (`override`, with
  c unsupplied);
- a cycle with one member's conditions unsupplied (`cycle`).

Where every input is supplied, L4 matches section 1 in every case. Reparation is a
`LEST` on the duty, which L4 applies when a contract is run with events; `#EVAL` of the
remedy rule gives its own value. The ambiguous statement is its primary reading.

## 4. Cases of your own

A case is a worked example of one reading: what is known, and what each statement should
then say. Cases are JSON in a file beside the reading, following
`src/panformal/model/cases.schema.json` (DECISIONS D35):

```json
{
  "cases_version": "0.1",
  "cases": [
    {
      "key": "no-notice",
      "description": "The breach is serious and nobody has said whether it was contained.",
      "author": "A. Lawyer",
      "given": [
        {"kind": "fact", "rel": "there is a personal data breach", "value": "true"},
        {"kind": "holds", "target": "art33-1", "outcome": "performed", "value": "false"}
      ],
      "expect": {"art34-1": "neither"}
    }
  ]
}
```

- `given` lists the inputs that are known: a fact or a judgement by its exact words, a
  `holds` input by the statement it names and, if the reading asks, how that ended. An
  input that is not listed is `neither`. A `holds` input is not worked out from the
  statement it names, so give it when it matters.
- `expect` gives a statement the value section 1 gives it: `true`, `false` or `neither`.
  An ambiguous statement's value is its primary reading's.
- `author` says who worked the values out. It is required, so that an answer a program made
  is not taken for a lawyer's.

`panformal tests READING CASES` checks that the cases fit the reading: every input and
statement they name is there. With `-t FORMAT -o DIR` it writes them as that format's own
tests, and the format's own tool runs them:

| Format | Files | How to run them | How a wrong answer shows |
|---|---|---|---|
| `l4` | one for each case, with `#ASSERT` | `l4 run CASE.l4` | the assertion fails |
| `catala` | `cases.catala_en`, a `#[test]` scope for each case | `catala interpret cases.catala_en --no-stdlib` | the assertion fails |
| `scasp` | one for each case, with one query | `scasp CASE.pl` | `No models` |
| `lean` | `Cases.lean`, with `#guard` | `lake env lean Cases.lean`, in a project with the kernel | the build fails |

What a target would answer differently, by section 3, is left out of its files and listed
with the reason, and the command exits 3:

- L4: a statement that turns on an input the case does not give, since L4 stops there;
- Lean: an overridden statement, since the kernel gives its own value;
- Catala and s(CASP): a statement in an override cycle, or overridden by one;
- L4 and Catala: a statement that a remedy overrides;
- every target: a constitutive statement with requirements (section 1).

A remedy's own value turns on whether a duty was performed, which a case cannot say yet, so
no case may expect one.
