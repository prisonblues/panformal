"""Independent oracles: hand-worked answers, checked against every executable target.

Pinned outputs only show that the code agrees with itself. These cases are tiny
documents whose answers were worked out by hand from the semantics in
docs/SEMANTICS.md (tests/oracles/cases.py), not taken from a writer. Each case is run
through Lean (#eval through the kernel), Catala (the scope, interpreted), s(CASP)
(queries) and L4 (#EVAL), and each answer is compared with the hand-worked one, or,
where a target cannot say it, with the mapping docs/SEMANTICS.md documents for it.
"""

import json
import re
import subprocess
from pathlib import Path

import pytest
from oracles.cases import Case, all_cases, sufficient
from test_catala import evaluate as run_catala_scope
from test_catala import needs_catala
from test_l4 import needs_checker, outcomes
from test_lean import LEAN_DIR, built_kernel  # noqa: F401 (a fixture)
from test_scasp import needs_solver, solve, term

from panformal import convert, validate
from panformal.formats import scasp

CASES = all_cases()
IDS = [case.name for case in CASES]
VALUES = "tfnb"

# Belnap's four values as (told true, told false), for checking the hand-made tables.
TOLD = {"t": (1, 0), "f": (0, 1), "n": (0, 0), "b": (1, 1)}
VALUE = {told: value for value, told in TOLD.items()}


def b_and(x: str, y: str) -> str:
    (xt, xf), (yt, yf) = TOLD[x], TOLD[y]
    return VALUE[xt & yt, xf | yf]


def b_or(x: str, y: str) -> str:
    (xt, xf), (yt, yf) = TOLD[x], TOLD[y]
    return VALUE[xt | yt, xf & yf]


def b_not(x: str) -> str:
    xt, xf = TOLD[x]
    return VALUE[xf, xt]


def b_xor(*xs: str) -> str:
    tolds = [TOLD[x] for x in xs]
    one_t = any(
        tolds[i][0] and all(tolds[j][1] for j in range(len(tolds)) if j != i)
        for i in range(len(tolds))
    )
    all_f = all(f for _, f in tolds)
    two_t = sum(1 for t, _ in tolds if t) >= 2
    return VALUE[int(one_t), int(all_f or two_t)]


def within(scope: str, x: str) -> str:
    st, _ = TOLD[scope]
    xt, xf = TOLD[x]
    return VALUE[st & xt, st & xf]


def conflict(own: str, overrider: str) -> str:
    """A statement in an override cycle: its own value, also told false where a
    statement that overrides it in the cycle is told true."""
    ot, of = TOLD[own]
    return VALUE[ot, of | TOLD[overrider][0]]


# The reference semantics again, as formulas, to check the hand-made tables. Each maps
# a row's inputs to each statement's value.
FORMULAS = {
    "atoms": lambda g: {
        "fact-only": g["x"],
        "judgement-only": g["j"],
        "reference-only": g["r"],
        "and": b_and(g["x"], g["j"]),
        "or": b_or(g["j"], g["r"]),
        "not": b_not(g["r"]),
        "open": sufficient(b_and(g["x"], g["j"])),
    },
    "scope": lambda g: {
        "closed": within(g["s"], g["c"]),
        "open": sufficient(within(g["s"], g["c"])),
    },
    "override": lambda g: {
        "t": b_and(g["a"], b_not(b_and(g["b"], b_not(g["c"])))),
        "s": b_and(sufficient(g["b"]), b_not(g["c"])),
        "e": sufficient(g["c"]),
    },
    "scoped-override": lambda g: {
        "t": b_and(g["a"], b_not(b_and(g["d"], g["b"]))),
        "s": sufficient(within(g["d"], g["b"])),
    },
    "cycle": lambda g: {"a": conflict(g["p"], g["q"]), "b": conflict(g["q"], g["p"])},
    "reparation": lambda g: {
        "duty": g["x"],
        "remedy": sufficient(b_and(g["x"], b_not(g["performed"]))),
    },
    "alternatives": lambda g: {
        "p": {"r1": g["x"], "r2": g["y"], "none": "n", "both": "-"}[g["choice"]]
    },
    "unsupplied": lambda g: {
        "only": g["j"],
        "or": b_or(g["x"], g["j"]),
        "and": b_and(g["x"], g["j"]),
        "open": sufficient(g["j"]),
    },
    "outcome": lambda g: {
        "step": "t",
        "due": g["h"],
        "performed-only": g["p"],
        "expired-only": g["e"],
        "breached-only": g["b"],
        "not-performed": b_not(g["p"]),
    },
    "xor": lambda g: {
        "xor2": b_xor(g["a"], g["b"]),
        "xor3": b_xor(g["a"], g["b"], g["c"]),
        "open-xor": sufficient(b_xor(g["a"], g["b"])),
    },
}


def has_both(given: dict, case: Case) -> bool:
    return any(given[name] == "b" for name in case.inputs)


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_each_case_is_a_valid_document(case):
    assert [i for i in validate(case.doc) if i.level == "error"] == []


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_the_hand_made_table_agrees_with_belnaps_tables(case):
    """Two derivations of the same answers, so a slip in either shows."""
    for given, want in case.rows:
        assert FORMULAS[case.name](given) == want, given


def test_the_atom_case_covers_every_value_of_every_kind():
    case = CASES[IDS.index("atoms")]
    for name in case.inputs:
        assert {given[name] for given, _ in case.rows} == set(VALUES)
    pairs = {(given["x"], given["j"]) for given, _ in case.rows}
    assert len(pairs) == len(VALUES) ** 2


def test_an_unsupplied_judgement_never_decides():
    """Changing only the unsupplied judgement's absence to either answer must be able to
    change any statement the table calls definite only through x."""
    case = CASES[IDS.index("unsupplied")]
    for given, want in case.rows:
        assert given["j"] == "n"
        assert want["only"] == "n" and want["open"] == "n"
        for value in "tf":
            decided = FORMULAS["unsupplied"](given | {"j": value})
            for statement, told in want.items():
                if told != "n":
                    assert decided[statement] == told


# What each target should say: the reference, or the documented mapping.


def own_or_reference(case: Case, given: dict, want: dict, mode: str) -> dict:
    return case.own(given) if mode == "own" and case.own else want


# Lean: the kernel evaluates conditions in Belnap's four values and keeps overrides,
# reparations and readings as data (D8). So a statement's value is its own value, and
# an ambiguous statement is its primary reading's.
LEAN_MODE = {
    "override": "own",
    "scoped-override": "own",
    "cycle": "own",
    "reparation": "own",
    "alternatives": "own",
}
BELNAP = {"true": "t", "false": "f", "neither": "n", "both": "b"}
LEAN_VALUE = {"t": ".true", "f": ".false", "n": ".neither", "b": ".both"}
LEAN_SETTER = {"fact": "fact", "judgement": "judge"}


def lean_inputs(case: Case, given: dict) -> str:
    inputs = "({} : Inputs)"
    for name, item in case.inputs.items():
        if given[name] == "n":
            continue
        setter = LEAN_SETTER.get(item.kind, "reference")
        key = item.target if item.kind == "holds" else item.text
        ended = f" .{item.outcome}" if item.outcome else ""
        setter = "outcome" if item.outcome else setter
        inputs = f"({inputs}.{setter} {json.dumps(key)}{ended} {LEAN_VALUE[given[name]]})"
    return inputs


def lean_values(case: Case, lake: str, tmp_path: Path) -> list[dict[str, str]]:
    text = convert(case.doc, "lean").text
    namespace = re.search(r"^namespace (\S+)", text, re.M).group(1)
    checks = [
        f"open {namespace} in\n#eval document.norms.map (·.applies {lean_inputs(case, g)})"
        for g, _ in case.rows
    ]
    path = tmp_path / "Oracle.lean"
    path.write_text(text + "\n" + "\n".join(checks) + "\n", "utf-8")
    done = subprocess.run(
        [lake, "env", "lean", str(path)], cwd=LEAN_DIR, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stdout + done.stderr
    lines = re.findall(r"^\[[^\]]*\]", done.stdout, re.M)
    out = []
    for line in lines:
        values = [BELNAP[v] for v in re.findall(r"Belnap\.(\w+)", line)]
        out.append(dict(zip(case.statements, values, strict=True)))
    return out


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_lean(case, built_kernel, tmp_path):  # noqa: F811
    got = lean_values(case, built_kernel, tmp_path)
    assert len(got) == len(case.rows)
    wrong = []
    for (given, want), value in zip(case.rows, got, strict=True):
        expected = own_or_reference(case, given, want, LEAN_MODE.get(case.name, ""))
        if value != expected:
            wrong.append((given, value, expected))
    assert wrong == []


# Catala: three values (Yes, No, Unknown), so an input cannot be both; a conflict
# between overrides in a cycle stops the scope with an error (D10). Reparation has no
# form, and the ambiguous statement is its primary reading.
CATALA_MODE = {"reparation": "own", "alternatives": "own"}
CATALA_ANSWER = {"t": "Yes", "f": "No"}
CATALA_VALUE = {"Yes": "t", "No": "f", "Unknown": "n"}
# In a cycle, Catala looks one step round and gives Unknown to both members where
# whether the conflict arises turns on an Unknown (D10): weaker than the reference,
# which knows the one that surely applies is told true and the other told false.
CATALA_CYCLE = {("t", "n"): {"a": "n", "b": "n"}, ("n", "t"): {"a": "n", "b": "n"}}


def catala_outputs(text: str, case: Case) -> dict[str, str]:
    """Each top-level statement's output variable: the Answer outputs are written in
    document order, each ambiguous statement followed by its readings."""
    keys = []
    for statement in case.doc["statements"]:
        keys.append(statement["key"])
        keys += [r["statement"]["key"] for r in statement.get("alternatives", [])]
    names = re.findall(r"^  output (\w+) content Answer$", text, re.M)
    names = [n for n in names if not n.endswith("_requirements")]
    return dict(zip(keys, names, strict=True))


@needs_catala
@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_catala(case, tmp_path):
    text = convert(case.doc, "catala").text
    outputs = catala_outputs(text, case)
    wrong = []
    for given, want in case.rows:
        if has_both(given, case):
            continue  # Catala has no `both` input
        answers = {
            item.text.replace(" ", "_"): CATALA_ANSWER[given[name]]
            for name, item in case.inputs.items()
            if given[name] != "n"
        }
        result = run_catala_scope(text, answers, tmp_path)
        expected = own_or_reference(case, given, want, CATALA_MODE.get(case.name, ""))
        if case.name == "cycle":
            expected = CATALA_CYCLE.get((given["p"], given["q"]), expected)
        if "b" in expected.values():
            if "conflict" not in result.get("error", "").lower():
                wrong.append((given, result, "a conflict error"))
            continue
        if "error" in result:
            wrong.append((given, result, expected))
            continue
        got = {s: CATALA_VALUE[result[outputs[s]]] for s in case.statements}
        if got != expected:
            wrong.append((given, got, expected))
    assert wrong == []


# s(CASP): findings in, applies and -applies out. A finding both ways is reported by
# conflicting_input/1 and leaves the input unknown, so the answer is the row's with b
# read as n. In a cycle each statement keeps its own value and conflict/2 reports the
# clash (D11). Readings are used only when chosen (D24).
SCASP_MODE = {"cycle": "own"}
OBSERVER = """
observed(nothing).
observed(told(S, yes)) :- applies(S).
observed(told(S, no)) :- -applies(S).
observed(conflicting(I)) :- conflicting_input(I).
"""
INPUT_KIND = {"holds": "reference"}


def scasp_facts(case: Case, given: dict, program: str) -> list[str]:
    facts = []
    for name, item in case.inputs.items():
        found = f"{INPUT_KIND.get(item.kind, item.kind)}({scasp.slug(item.text)})"
        facts += {
            "t": [f"finding({found})."],
            "f": [f"finding(-{found})."],
            "n": [],
            "b": [f"finding({found}).", f"finding(-{found})."],
        }[given[name]]
    if "performed" in given and given["performed"] != "n":
        sign = "" if given["performed"] == "t" else "-"
        facts.append(f"finding({sign}performed({case.extra['performed']})).")
    if "choice" in given:
        p = case.extra["choice"]
        chosen = {"r1": ["r1"], "r2": ["r2"], "none": [], "both": ["r1", "r2"]}[given["choice"]]
        facts += [f"choose(reading({p}, '{p}.{r}'))." for r in chosen]
    return facts


def scasp_observe(case: Case, program: str, facts: list[str], tmp_path: Path) -> dict:
    observer = OBSERVER
    if re.search(r"^conflict\(", program, re.M):
        observer += "observed(conflict(A, B)) :- conflict(A, B).\n"
    result = solve(program + observer, facts, "observed(X)", tmp_path)
    seen = {term(a["bindings"]["X"]["value"]) for a in result["answers"]}
    if not result["answers"]:
        return {"model": False}
    values = {}
    for statement in case.statements:
        a = scasp.atom_for_id(statement)
        told = (f"told({a},yes)" in seen, f"told({a},no)" in seen)
        values[statement] = {(1, 0): "t", (0, 1): "f", (0, 0): "n"}[told]
    conflicts = {s for s in seen if s.startswith("conflict(")}
    inputs = {s for s in seen if s.startswith("conflicting(")}
    return {"model": True, "values": values, "conflicts": conflicts, "inputs": inputs}


def scasp_expected(case: Case, given: dict, want: dict) -> dict:
    if has_both(given, case):
        unknown = {k: ("n" if v == "b" else v) for k, v in given.items()}
        want = next(w for g, w in case.rows if g == unknown)
    return own_or_reference(case, given, want, SCASP_MODE.get(case.name, ""))


@needs_solver
@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_scasp(case, tmp_path):
    program = convert(case.doc, "scasp").text
    wrong = []
    for given, want in case.rows:
        facts = scasp_facts(case, given, program)
        seen = scasp_observe(case, program, facts, tmp_path)
        if "-" in want.values():
            expected = {"model": False}  # two readings at once
        else:
            clash = "b" in want.values() and case.name == "cycle"
            expected = {
                "model": True,
                "values": scasp_expected(case, given, want),
                "conflicts": clash,
                "inputs": has_both(given, case),
            }
            seen = seen | {k: bool(seen[k]) for k in ("conflicts", "inputs")}
        if seen != expected:
            wrong.append((given, seen, expected))
    assert wrong == []


# L4: two values, read from the left. An input is TRUE or FALSE, or left as an ASSUME
# with no value; nothing can be both. A rule gives TRUE (or, for a duty, PARTY …),
# FALSE (FULFILLED), REFUSE where the reading gives no answer (open conditions not met,
# outside the scope, or a conflict in a cycle), and stops where it reaches an input
# nobody supplied, even where a later one would decide (D9). Reparation is a LEST,
# which #EVAL of the remedy alone does not apply, and the ambiguous statement is its
# primary reading.
L4_MODE = {"reparation": "own", "alternatives": "own"}
L4_VALUE = {"TRUE": "t", "FALSE": "f", "FULFILLED": "f", "REFUSE": "refuse", "STUCK": "stuck"}


def l4_value(short: str) -> str:
    """A rule's outcome. #EVAL of a bare condition that needs an unsupplied input
    shows that input's name instead of stopping: that is stuck too."""
    if short.startswith("PARTY "):
        return "t"
    return "stuck" if short.startswith("`") else L4_VALUE[short]


def l4_allowed(value: str, unsupplied: bool) -> set[str]:
    allowed = {"t": {"t"}, "f": {"f"}, "n": {"refuse"}, "b": {"refuse"}}[value]
    if value == "n" or unsupplied:
        allowed.add("stuck")
    return allowed


@needs_checker
@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_l4(case, tmp_path):
    text = convert(case.doc, "l4").text
    names = [f"`{s}`" for s in case.statements]
    wrong = []
    for given, want in case.rows:
        if has_both(given, case):
            continue  # L4 has no `both`
        values = {
            item.text: {"t": True, "f": False, "n": None}[given[name]]
            for name, item in case.inputs.items()
        }
        got = [l4_value(v) for v in outcomes(text, values, names, tmp_path)]
        expected = own_or_reference(case, given, want, L4_MODE.get(case.name, ""))
        unsupplied = None in values.values()
        for statement, value in zip(case.statements, got, strict=True):
            if value not in l4_allowed(expected[statement], unsupplied):
                wrong.append((given, statement, value, expected[statement]))
    assert wrong == []
