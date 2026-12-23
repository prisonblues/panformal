"""Hand-made oracle cases: tiny model documents, and what each statement should say.

Each case is a document and a table. A row gives each input a Belnap value (t, f, n or
b; n leaves the input unsupplied) and the value each statement should have, worked out
by hand from the semantics in docs/SEMANTICS.md, section 1 (SPEC section 2 and DECISIONS
D10, D11 and D22). Nothing here is taken from a writer's output.

A row's statement values are written as one string, one letter per statement, in the
order the case lists its statements. `t f n b` are Belnap's four values.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

SOURCE = "http://example.org/oracle"


@dataclass(frozen=True)
class Input:
    """A condition atom: its kind (fact, judgement or holds), its words and, for a
    `holds` atom, the statement it names and, if it asks, how that ended."""

    kind: str
    text: str
    target: str | None = None
    outcome: str | None = None


@dataclass
class Case:
    name: str
    doc: dict
    inputs: dict[str, Input]
    statements: list[str]
    rows: list[tuple[dict[str, str], dict[str, str]]]
    # Extra inputs a row may give: `performed` for a duty, `choice` for a reading.
    extra: dict[str, str] = field(default_factory=dict)
    # Each statement's own value, from its own scope and conditions alone, ignoring
    # overrides, breaches and the choice of reading. Some targets give this (the
    # mappings in docs/SEMANTICS.md, section 3). None where it is the reference.
    own: Callable[[dict[str, str]], dict[str, str]] | None = None


def table(names: list[str], statements: list[str], text: str) -> list[tuple[dict, dict]]:
    """Rows of `x j r | t f n ...`: the inputs, a bar, then one value per statement."""
    rows = []
    for line in text.strip().splitlines():
        given, _, want = line.partition("|")
        values = given.split()
        rows.append(
            (
                dict(zip(names, values, strict=True)),
                dict(zip(statements, want.split(), strict=True)),
            )
        )
    return rows


def sufficient(value: str) -> str:
    """An open statement keeps the evidence for and drops the evidence against."""
    return "t" if value in "tb" else "n"


def atom(item: Input) -> dict:
    node = {"op": "atom", "kind": item.kind, "rel": item.text}
    if item.target:
        node["target"] = item.target
    if item.outcome:
        node["outcome"] = item.outcome
    return node


def both(op: str, *nodes: dict) -> dict:
    return {"op": op, "formulas": list(nodes)}


def neg(node: dict) -> dict:
    return {"op": "neg", "formulas": [node]}


def rule(key: str, modality: str | None = None, **extra) -> dict:
    """A statement with no source quote: the words are invented."""
    body = {
        "key": key,
        "modality": modality,
        "bearer": "person" if modality else None,
        "action": {"text": f"{key} holds"},
        "source": {"system_source": SOURCE},
    }
    return body | extra


def override(target: str) -> dict:
    return {"type": "override", "target": target, "inferred": True}


def document(*statements: dict) -> dict:
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE, "title": "An invented act"},
        "roles": [{"key": "person", "label": "person"}],
        "statements": list(statements),
    }


# 1. Each kind of atom in each of the four values, through and, or and not.
#
# x is a fact, j a judgement and r a reference. Every statement but `open` is closed,
# so its value is its condition's value. `open` keeps only the evidence for (true
# where its condition is told true, else neither). r takes x's value in every row, so
# the rows cover all sixteen pairs of (x, j) and of (j, r).

X = Input("fact", "x holds")
J = Input("judgement", "j is fair")
R = Input("holds", "r applies", target="fact-only")


def atoms_case() -> Case:
    x, j, r = atom(X), atom(J), atom(R)
    closed = {"closed": True}
    doc = document(
        rule("fact-only", **{"if": x}, **closed),
        rule("judgement-only", **{"if": j}, **closed),
        rule("reference-only", **{"if": r}, **closed),
        rule("and", **{"if": both("and", x, j)}, **closed),
        rule("or", **{"if": both("or", j, r)}, **closed),
        rule("not", **{"if": neg(r)}, **closed),
        rule("open", **{"if": both("and", x, j)}),
    )
    statements = ["fact-only", "judgement-only", "reference-only", "and", "or", "not", "open"]
    # x j r | fact judgement reference and(x,j) or(j,r) not(r) open(x and j)
    rows = table(
        ["x", "j", "r"],
        statements,
        """
        t t t | t t t t t f t
        t f t | t f t f t f n
        t n t | t n t n t f n
        t b t | t b t b t f t
        f t f | f t f f t t n
        f f f | f f f f f t n
        f n f | f n f f n t n
        f b f | f b f f b t n
        n t n | n t n n t n n
        n f n | n f n f n n n
        n n n | n n n n n n n
        n b n | n b n f t n n
        b t b | b t b b t b t
        b f b | b f b f b b n
        b n b | b n b f t b n
        b b b | b b b b b b t
        """,
    )
    return Case("atoms", doc, {"x": X, "j": J, "r": R}, statements, rows)


# 2. Open against closed conditions, within a scope (D22).
#
# Both statements have scope s and condition c. Within the scope (s told true) the
# closed one is c's value; outside it, or where the scope is unknown, it is neither.
# s both is told true, so it is within the scope. The open one keeps only the evidence
# for: true where s and c are both told true.

S = Input("fact", "s holds")
C = Input("fact", "c holds")


def scope_case() -> Case:
    s, c = atom(S), atom(C)
    doc = document(
        rule("closed", scope=s, **{"if": c}, closed=True),
        rule("open", scope=s, **{"if": c}),
    )
    rows = table(
        ["s", "c"],
        ["closed", "open"],
        """
        t t | t t
        t f | f n
        t n | n n
        t b | b t
        f t | n n
        f f | n n
        f n | n n
        f b | n n
        n t | n n
        n f | n n
        n n | n n
        n b | n n
        b t | t t
        b f | f n
        b n | n n
        b b | b t
        """,
    )
    return Case("scope", doc, {"s": S, "c": C}, ["closed", "open"], rows)


# 3. An override, and an exception to an exception.
#
# t is closed on a; s is open on b and overrides t; e is open on c and overrides s.
# An override's trigger is the overrider's scope and conditions, not whether it
# applies (D10, D11): s's exception is b and not c; e's is c.
#   e = c told true ? t : n
#   s = (b told true ? t : n) and not c
#   t = a and not (b and not c)

A = Input("fact", "a holds")
B = Input("fact", "b holds")
CC = Input("fact", "c is so")


def override_case() -> Case:
    doc = document(
        rule("t", **{"if": atom(A)}, closed=True),
        rule("s", **{"if": atom(B)}, relations=[override("t")]),
        rule("e", **{"if": atom(CC)}, relations=[override("s")]),
    )
    rows = table(
        ["a", "b", "c"],
        ["t", "s", "e"],
        """
        t t t | t f t
        t t f | f t n
        t t n | n n n
        t f t | t f t
        t f f | t n n
        t f n | t n n
        t n t | t f t
        t n f | n n n
        t n n | n n n
        f t t | f f t
        f t f | f t n
        f t n | f n n
        f f t | f f t
        f f f | f n n
        f n n | f n n
        n f f | n n n
        n t f | f t n
        """,
    )
    inputs = {"a": A, "b": B, "c": CC}

    def own(g: dict) -> dict:
        return {"t": g["a"], "s": sufficient(g["b"]), "e": sufficient(g["c"])}

    return Case("override", doc, inputs, ["t", "s", "e"], rows, own=own)


# 3b. An overrider with a scope. Its trigger is its scope and its conditions (D22), so
# t is overridden only where both are told true, and stands where either is told false.
#   s = within(d, b) told true ? t : n
#   t = a and not (d and b)

D = Input("fact", "d is so")


def scoped_override_case() -> Case:
    doc = document(
        rule("t", **{"if": atom(A)}, closed=True),
        rule("s", scope=atom(D), **{"if": atom(B)}, relations=[override("t")]),
    )
    rows = table(
        ["a", "d", "b"],
        ["t", "s"],
        """
        t t t | f t
        t t f | t n
        t f t | t n
        t n t | n n
        t t n | n n
        t f n | t n
        f t t | f t
        n t f | n n
        b t f | b n
        t b t | b t
        """,
    )
    inputs = {"a": A, "d": D, "b": B}

    def own(g: dict) -> dict:
        return {"t": g["a"], "s": "t" if g["d"] in "tb" and g["b"] in "tb" else "n"}

    return Case("scoped-override", doc, inputs, ["t", "s"], rows, own=own)


# 4. An override cycle: a overrides b and b overrides a, both closed.
#
# Neither has priority, so an override in a cycle is a conflict, not an exception
# (D9 to D11). Each statement keeps its own value and is also told false when the
# other's conditions are told true. Both conditions told true give both statements
# `both`.

CX = Input("fact", "p holds")
CY = Input("fact", "q holds")


def cycle_case() -> Case:
    doc = document(
        rule("a", **{"if": atom(CX)}, closed=True, relations=[override("b")]),
        rule("b", **{"if": atom(CY)}, closed=True, relations=[override("a")]),
    )
    rows = table(
        ["p", "q"],
        ["a", "b"],
        """
        t t | b b
        t f | t f
        t n | t f
        f t | f t
        f f | f f
        f n | f n
        n t | f t
        n f | n f
        n n | n n
        """,
    )
    inputs = {"p": CX, "q": CY}

    def own(g: dict) -> dict:
        return {"a": g["p"], "b": g["q"]}

    return Case("cycle", doc, inputs, ["a", "b"], rows, own=own)


# 5. A reparation on breach.
#
# duty is an obligation, closed on x. remedy repairs it and has no conditions of its
# own, so it is triggered by the breach: the duty applies and was not performed. It is
# open, so it is true when the breach is told true and neither otherwise.
#   remedy = (x and not performed) told true ? t : n

RX = Input("fact", "the duty arises")


def reparation_case() -> Case:
    repairs = {"type": "reparation", "target": "duty", "inferred": True}
    doc = document(
        rule("duty", "obligation", **{"if": atom(RX)}, closed=True),
        rule("remedy", "obligation", relations=[repairs]),
    )
    rows = table(
        ["x", "performed"],
        ["duty", "remedy"],
        """
        t t | t n
        t f | t t
        t n | t n
        f t | f n
        f f | f n
        f n | f n
        n f | n n
        """,
    )

    def own(g: dict) -> dict:
        return {"duty": g["x"], "remedy": "t"}

    extra = {"performed": "duty"}
    return Case("reparation", doc, {"x": RX}, ["duty", "remedy"], rows, extra, own)


# 6. Exclusive alternatives.
#
# p has two readings: r1 (primary) closed on x, r2 closed on y. p says what the chosen
# reading says. `choice` names the reading chosen: r1, r2, none, or both (two at once,
# which is not a reading at all; `-` marks it).

AX = Input("fact", "x is the case")
AY = Input("fact", "y is the case")


def alternatives_case() -> Case:
    r1 = rule("p.r1", **{"if": atom(AX)}, closed=True)
    r2 = rule("p.r2", **{"if": atom(AY)}, closed=True)
    readings = [
        {"primary": True, "answer": "No", "statement": r1},
        {"primary": False, "answer": "Yes", "statement": r2},
    ]
    ambiguous = {
        "key": "p",
        "question": "Does p turn on y?",
        "alternatives": readings,
        "source": {"system_source": SOURCE},
    }
    rows = table(
        ["x", "y", "choice"],
        ["p"],
        """
        t f r1 | t
        t f r2 | f
        f t r1 | f
        f t r2 | t
        n t r1 | n
        n t r2 | t
        t t none | n
        t t both | -
        """,
    )
    inputs = {"x": AX, "y": AY}

    def own(g: dict) -> dict:
        return {"p": g["x"]}  # the primary reading

    return Case("alternatives", document(ambiguous), inputs, ["p"], rows, {"choice": "p"}, own)


# 7. A judgement nobody has supplied never decides anything.
#
# j is never supplied. Only, which rests on j alone, is always neither. Where x decides
# `or` (x true) or `and` (x false) the answer is x's, never j's.

UJ = Input("judgement", "the effort is reasonable")
UX = Input("fact", "the data is personal")


def unsupplied_case() -> Case:
    j, x = atom(UJ), atom(UX)
    doc = document(
        rule("only", **{"if": j}, closed=True),
        rule("or", **{"if": both("or", x, j)}, closed=True),
        rule("and", **{"if": both("and", x, j)}, closed=True),
        rule("open", **{"if": j}),
    )
    statements = ["only", "or", "and", "open"]
    rows = table(
        ["j", "x"],
        statements,
        """
        n t | n t n n
        n f | n n f n
        n n | n n n n
        """,
    )
    return Case("unsupplied", doc, {"j": UJ, "x": UX}, statements, rows)


# 8. Exclusive disjunction (xor): binary and ternary, closed and open.
#
# Exact Belnap/Kleene semantics: told true when one limb is told true and every other
# limb is told false; told false when all limbs are told false or at least two limbs are
# told true. Notably (b, n) has neither evidence for nor against -> n.

XA = Input("fact", "limb a holds")
XB = Input("fact", "limb b holds")
XC = Input("fact", "limb c holds")


def xor_case() -> Case:
    a, b, c = atom(XA), atom(XB), atom(XC)
    closed = {"closed": True}
    doc = document(
        rule("xor2", **{"if": both("xor", a, b)}, **closed),
        rule("xor3", **{"if": both("xor", a, b, c)}, **closed),
        rule("open-xor", **{"if": both("xor", a, b)}),
    )
    statements = ["xor2", "xor3", "open-xor"]
    # a b c | xor2(a,b) xor3(a,b,c) open-xor(a,b)
    rows = table(
        ["a", "b", "c"],
        statements,
        """
        t t f | f f n
        t f f | t t t
        f t f | t t t
        f f f | f f n
        f f t | f t n
        t t n | f f n
        t f n | t n t
        f f n | f n n
        t n f | n n n
        f n f | n n n
        n f f | n n n
        n t f | n n n
        n n f | n n n
        n n n | n n n
        b f f | b b t
        b t f | b b t
        b n f | n n n
        b b f | b b t
        """,
    )
    return Case("xor", doc, {"a": XA, "b": XB, "c": XC}, statements, rows)


# 9. How a step ended: each outcome of one step is an input of its own.
#
# h asks whether the step holds; p, e and b ask whether it was performed, expired or
# breached. The rows supply each alone, so an answer given to one that reached another
# (all four name the same statement) shows. An outcome nobody supplied is `n`: that a
# step was performed does not say that it was not breached.

STEP = [Input("holds", f"the step is {o or 'due'}", "step", o)
        for o in (None, "performed", "expired", "breached")]  # fmt: skip


def outcome_case() -> Case:
    closed = {"closed": True}
    names = ["h", "p", "e", "b"]
    statements = ["due", "performed-only", "expired-only", "breached-only", "not-performed"]
    conditions = [atom(i) for i in STEP] + [neg(atom(STEP[1]))]
    doc = document(
        rule("step", "obligation"),
        *(rule(s, **{"if": c}, **closed) for s, c in zip(statements, conditions, strict=True)),
    )
    # h p e b | step due performed-only expired-only breached-only not-performed
    rows = table(
        names,
        ["step", *statements],
        """
        t n n n | t t n n n n
        n t n n | t n t n n f
        n n t n | t n n t n n
        n n n t | t n n n t n
        t f f t | t t f f t t
        t t f f | t t t f f f
        f n t f | t f n t f n
        n n n n | t n n n n n
        n b n n | t n b n n b
        n n b t | t n n b t n
        """,
    )
    return Case("outcome", doc, dict(zip(names, STEP, strict=True)), ["step", *statements], rows)


def all_cases() -> list[Case]:
    return [
        atoms_case(),
        scope_case(),
        override_case(),
        scoped_override_case(),
        cycle_case(),
        reparation_case(),
        alternatives_case(),
        unsupplied_case(),
        xor_case(),
        outcome_case(),
    ]
