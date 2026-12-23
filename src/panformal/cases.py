"""Cases: worked examples of a reading, checked against it and written as each target's
own tests (DECISIONS D35).

A case says what is known and what each statement should then say. panformal evaluates
nothing. `check_cases` says whether a case fits the reading, and `write_tests` writes
files that L4, Catala, s(CASP) or Lean runs. An expectation that a target cannot test is
left out of its files and listed, with the reason.
"""

import json
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files

from .model import InvalidDocument, Issue, canonical, check, cycles

CASES_VERSION = "0.1"

# What makes an input one input: a fact or a judgement by its words, a `holds` atom by
# what it names and how it asks that ended.
InputKey = tuple[str, str, str | None]


@dataclass(frozen=True)
class Untested:
    """An expectation that a target's tests leave out."""

    case: str
    statement: str
    reason: str

    def __str__(self) -> str:
        return f"{self.case}: {self.statement} is not tested: {self.reason}"


@dataclass(frozen=True)
class CaseTests:
    """The test files, by name, how many expectations they test, and those they do not."""

    files: dict[str, str]
    tested: int
    untested: list[Untested]


def atom_key(atom: dict) -> InputKey:
    if atom["kind"] == "holds":
        return "holds", atom["target"], atom.get("outcome")
    return atom["kind"], atom["rel"], None


def primary(statement: dict) -> dict:
    """The statement, or an ambiguous one's primary reading."""
    if "alternatives" not in statement:
        return statement
    return next(a["statement"] for a in statement["alternatives"] if a["primary"])


def _atoms(node: dict | None) -> set[InputKey]:
    if not node:
        return set()
    if node["op"] == "atom":
        return {atom_key(node)}
    return set().union(*(_atoms(child) for child in node["formulas"]))


@dataclass
class Reading:
    """What decides each statement of a document: its own inputs, and its overriders."""

    doc: dict
    inputs: set[InputKey] = field(default_factory=set)  # every input the document reads
    body: dict[str, dict] = field(default_factory=dict)
    own: dict[str, set[InputKey]] = field(default_factory=dict)
    overriders: dict[str, list[str]] = field(default_factory=dict)
    looped: set[str] = field(default_factory=set)  # the members of override cycles

    def __post_init__(self) -> None:
        outer = {}
        for statement in self.doc["statements"]:
            key, body = statement["key"], primary(statement)
            self.body[key] = body
            self.own[key] = _atoms(body.get("scope")) | _atoms(body.get("if"))
            outer |= {key: key, body["key"]: key}
            for part in [statement, *(a["statement"] for a in statement.get("alternatives", []))]:
                for name in ("scope", "if", "requirements"):
                    self.inputs |= _atoms(part.get(name))
        for key, body in self.body.items():
            for relation in body.get("relations", []):
                target = outer.get(relation["target"])
                if relation["type"] == "override" and target is not None:
                    self.overriders.setdefault(target, []).append(key)
        self.looped = {k for group in cycles(self._edges()) for k in group}

    def _edges(self) -> dict[str, list[str]]:
        return {key: self.overriders.get(key, []) for key in self.body}

    def deciders(self, key: str) -> set[str]:
        """The statement and every statement that overrides it, directly or not."""
        seen, todo = set(), [key]
        while todo:
            current = todo.pop()
            if current not in seen:
                seen.add(current)
                todo += self.overriders.get(current, [])
        return seen

    def needs(self, key: str) -> set[InputKey]:
        return set().union(*(self.own[k] for k in self.deciders(key)))

    def repairs(self, key: str) -> bool:
        return any(r["type"] == "reparation" for r in self.body[key].get("relations", []))


@cache
def _validator():
    from jsonschema import Draft202012Validator

    text = files("panformal.model").joinpath("cases.schema.json").read_text("utf-8")
    return Draft202012Validator(json.loads(text))


def validate_cases(cases: object, doc: dict) -> list[Issue]:
    """Every problem with `cases` as cases of the reading `doc`; none means they fit it.
    Whether an expected value is right is for a target's tests to say."""
    from .model._validate import format_path

    found = sorted(_validator().iter_errors(cases), key=lambda e: list(map(str, e.path)))
    if found:
        return [Issue("error", format_path(e.absolute_path), e.message) for e in found]
    assert isinstance(cases, dict)
    reading, issues, seen = Reading(canonical(doc)), [], set()
    for n, case in enumerate(cases["cases"]):
        where = f"cases[{n}]"
        if case["key"] in seen:
            issues.append(Issue("error", f"{where}.key", f"{case['key']} is used twice"))
        seen.add(case["key"])
        issues += _given_issues(case, where, reading) + _expect_issues(case, where, reading)
    return issues


def _given_issues(case: dict, where: str, reading: Reading) -> list[Issue]:
    issues, seen = [], set()
    for n, given in enumerate(case["given"]):
        key, place = atom_key(given), f"{where}.given[{n}]"
        if key not in reading.inputs:
            message = f"the reading has no {_said(key)}"
            issues.append(Issue("error", place, message))
        if key in seen:
            issues.append(Issue("error", place, f"the {_said(key)} is given twice"))
        seen.add(key)
    return issues


def _said(key: InputKey) -> str:
    kind, words, outcome = key
    if kind != "holds":
        return f"{kind} {words!r}"
    return f"input for whether {words} " + (f"was {outcome}" if outcome else "holds")


def _expect_issues(case: dict, where: str, reading: Reading) -> list[Issue]:
    issues = []
    for key in case["expect"]:
        place = f"{where}.expect.{key}"
        if key not in reading.body:
            issues.append(Issue("error", place, f"the reading has no statement {key}"))
        elif reading.repairs(key):
            message = (
                f"{key} repairs a breach, so it turns on whether a duty was performed, which "
                "a case cannot say yet"
            )
            issues.append(Issue("error", place, message))
    return issues


def write_tests(doc: dict, cases: dict, to: str) -> CaseTests:
    """The cases as files that the tools of format `to` run (l4, catala, scasp or lean).

    Raises InvalidDocument when the reading or the cases have errors.
    """
    from . import case_tests

    writer = case_tests.WRITERS.get(to)
    if writer is None:
        known = ", ".join(sorted(case_tests.WRITERS))
        raise ValueError(f"format {to!r} cannot run cases (known: {known})")
    check(doc)
    issues = validate_cases(cases, doc)
    if any(i.level == "error" for i in issues):
        raise InvalidDocument(issues)
    return writer(canonical(doc), cases["cases"])
