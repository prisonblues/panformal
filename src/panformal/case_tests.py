"""Cases written as the tests of L4, Catala, s(CASP) and Lean (DECISIONS D35).

Each writer takes a canonical document and cases that fit it. It writes the document as
`convert` does and adds the cases in the target's own terms, under the names the format's
writer gave the inputs and statements. docs/SEMANTICS.md section 3 says what each target
keeps of a statement's value; an expectation that a target would answer differently is
left out and reported, never bent to pass.
"""

from collections.abc import Callable

from .cases import CaseTests, InputKey, Reading, Untested, atom_key
from .convert import convert
from .formats import catala, l4, lean, scasp

_LOOP = "it is in, or turns on, an override cycle, which this target answers differently"
_STATUS = (
    "it is a constitutive statement with requirements, and the targets differ on whether "
    "it holds when they are not met (docs/SEMANTICS.md)"
)
_REPAIR = "a remedy overrides it, and this target does not work out a breach"


def _text(doc: dict, to: str) -> str:
    return convert(doc, to, validate=False, verify=False, raise_critical=False).text


def _given(case: dict) -> dict[InputKey, bool]:
    return {atom_key(g): g["value"] == "true" for g in case["given"]}


def _about(case: dict, mark: str) -> list[str]:
    """What the case says of itself, as comment lines."""
    said = [f"Case {case['key']}: {case.get('description', 'no description')}"]
    said.append(f"Expected values by: {case['author']}")
    if "source" in case:
        said.append(f"Example from: {case['source']}")
    # One line each: a line break in the words must not leave the comment.
    return [f"{mark} {' '.join(line.split())}" for line in said]


class _Tally:
    """Which expectations a target tests, and why it leaves the others."""

    def __init__(self, reading: Reading, reason: Callable[[Reading, dict, str], str | None]):
        self.reading, self.reason = reading, reason
        self.tested = 0
        self.untested: list[Untested] = []

    def expected(self, case: dict) -> dict[str, str]:
        kept = {}
        for key, value in case["expect"].items():
            body = self.reading.body[key]
            status = body["modality"] is None and body.get("requirements")
            reason = _STATUS if status else self.reason(self.reading, case, key)
            if reason is None:
                kept[key] = value
            else:
                self.untested.append(Untested(case["key"], key, reason))
        self.tested += len(kept)
        return kept

    def result(self, files: dict[str, str]) -> CaseTests:
        return CaseTests(files, self.tested, self.untested)


# L4: a file for each case, since an input is a constant of the file.


def _l4_reason(reading: Reading, case: dict, key: str) -> str | None:
    if any(reading.repairs(k) for k in reading.deciders(key)):
        return _REPAIR
    if reading.needs(key) - _given(case).keys():
        return "L4 stops at an input nobody supplied, and the case does not give them all"
    return None


def write_l4(doc: dict, cases: list[dict]) -> CaseTests:
    tally = _Tally(Reading(doc), _l4_reason)
    text, ctx = l4.code_only(_text(doc, "l4")), l4.names(doc)
    binds = ctx.names.claim("a duty stands")
    files = {}
    for case in cases:
        expected = tally.expected(case)
        if not expected:
            continue
        lines = [*_about(case, "--"), *_l4_supplied(text, ctx, _given(case)), "", "§ `Case`", ""]
        asserts = [_l4_assert(tally.reading, ctx, binds, k, v) for k, v in expected.items()]
        if any(binds in line for line in asserts):
            lines += [
                "GIVEN `a rule` IS A DEONTIC Party Action",
                "GIVETH A BOOLEAN",
                f"{binds} `a rule` MEANS",
                "    CONSIDER `a rule`",
                "    WHEN FULFILLED THEN FALSE",
                "    OTHERWISE TRUE",
                "",
            ]
        files[f"{case['key']}.l4"] = "\n".join(lines + asserts) + "\n"
    return tally.result(files)


def _l4_supplied(text: str, ctx: "l4._Context", given: dict[InputKey, bool]) -> list[str]:
    """The document's lines, with each input the case gives defined instead of assumed."""
    known = {}
    for item in ctx.inputs.values():
        words = item.ref if item.kind == "holds" else item.text
        value = given.get((item.kind, words, item.outcome))
        if value is not None:
            known[f"ASSUME {item.name} IS A BOOLEAN"] = f"{item.name} MEANS {str(value).upper()}"
    return [known.get(line, line) for line in text.splitlines()]


def _l4_assert(reading: Reading, ctx: "l4._Context", binds: str, key: str, value: str) -> str:
    rule = ctx.rule[key]
    if value == "neither":
        return f"#ASSERT REFUSED {rule}"
    if reading.body[key]["modality"] is not None:
        return f"#ASSERT {binds} {rule}" if value == "true" else f"#ASSERT {rule} EQUALS FULFILLED"
    return f"#ASSERT {rule}" if value == "true" else f"#ASSERT NOT {rule}"


# Catala: one file, a #[test] scope for each case.

_CATALA = {"true": "Yes", "false": "No", "neither": "Unknown"}


def _exact_but_loops(reading: Reading, case: dict, key: str) -> str | None:
    deciders = reading.deciders(key)
    if deciders & reading.looped:
        return _LOOP
    return _REPAIR if any(reading.repairs(k) for k in deciders) else None


def write_catala(doc: dict, cases: list[dict]) -> CaseTests:
    tally, ctx = _Tally(Reading(doc), _exact_but_loops), catala.names(doc)
    parts = [_text(doc, "catala").rstrip("\n"), "", "## Cases", ""]
    for case in cases:
        expected = tally.expected(case)
        if not expected:
            continue
        name = ctx.constructors.claim("Case" + catala.camel(case["key"]))
        given = _given(case)
        fields = [
            f"    -- {item.name}: {_catala_answer(given.get(key))}"
            for item in ctx.inputs.values()
            for key in [
                (item.kind, item.target if item.kind == "holds" else item.rel, item.outcome)
            ]
        ]
        call = ["output of Reading with {", *fields, "  }"] if fields else ["output of Reading"]
        parts += [
            "```catala",
            *_about(case, "#"),
            "#[test]",
            f"declaration scope {name}:",
            "  output result content Reading",
            "",
            f"scope {name}:",
            f"  definition result equals {call[0]}",
            *call[1:],
            *(f"  assertion result.{ctx.var[k].name} = {_CATALA[v]}" for k, v in expected.items()),
            "```",
            "",
        ]
    return tally.result({"cases.catala_en": "\n".join(parts)} if tally.tested else {})


def _catala_answer(value: bool | None) -> str:
    return "Unknown" if value is None else "Yes" if value else "No"


# s(CASP): a file for each case, whose one query has an answer when the case passes.


def _scasp_reason(reading: Reading, case: dict, key: str) -> str | None:
    return _LOOP if reading.deciders(key) & reading.looped else None


def write_scasp(doc: dict, cases: list[dict]) -> CaseTests:
    tally, ctx = _Tally(Reading(doc), _scasp_reason), scasp.names(doc)
    text = _text(doc, "scasp").rstrip("\n")
    ambiguous = any("alternatives" in s for s in doc["statements"])
    files = {}
    for case in cases:
        expected = tally.expected(case)
        if not expected:
            continue
        given = _given(case)
        facts = ["choose(primary_readings)."] if ambiguous else []
        for item in ctx.inputs.values():
            holds = item.kind == "reference"
            key = ("holds" if holds else item.kind, item.target if holds else item.text)
            value = given.get((*key, item.outcome))
            if value is not None:
                facts.append(f"finding({'' if value else '-'}{item.kind}({item.name})).")
        goals = [g for k, v in expected.items() for g in _scasp_goals(ctx, k, v)]
        about = _about(case, "%") + ["% The case passes when this query has an answer."]
        query = "?- " + ",\n   ".join(goals) + "."
        files[f"{case['key']}.pl"] = "\n".join([text, "", *about, *facts, "", query]) + "\n"
    return tally.result(files)


def _scasp_goals(ctx: "scasp._Context", key: str, value: str) -> list[str]:
    name = ctx.atom(key)
    if value == "neither":
        return [f"not applies({name})", f"not -applies({name})"]
    return [f"applies({name})" if value == "true" else f"-applies({name})"]


# Lean: one file, whose #guard commands fail the build when a case does.


def _lean_reason(reading: Reading, case: dict, key: str) -> str | None:
    if reading.overriders.get(key):
        return "the Lean kernel keeps an override as data and gives the statement's own value"
    return None


def write_lean(doc: dict, cases: list[dict]) -> CaseTests:
    tally = _Tally(Reading(doc), _lean_reason)
    text = _text(doc, "lean").rstrip("\n")
    body, _, end = text.rpartition("\nend ")
    place = {s["key"]: n for n, s in enumerate(doc["statements"])}
    parts = [body.rstrip("\n"), "", "/-! ## Cases -/"]
    for case in cases:
        expected = tally.expected(case)
        if not expected:
            continue
        parts += ["", *_about(case, "--")]
        inputs = "({} : Inputs)"
        for key, value in _given(case).items():
            inputs = f"({inputs}{_lean_input(key)} .{str(value).lower()})"
        parts += [
            f"#guard document.norms[{place[k]}]?.map (·.applies {inputs}) == some .{v}  -- {k}"
            for k, v in expected.items()
        ]
    text = "\n".join([*parts, "", f"end {end}"]) + "\n"
    return tally.result({"Cases.lean": text} if tally.tested else {})


_LEAN_SETTER = {"fact": "fact", "judgement": "judge", "holds": "reference"}


def _lean_input(key: InputKey) -> str:
    kind, words, outcome = key
    text = lean.lean_string(words)
    if outcome:
        return f".outcome {text} .{outcome}"
    return f".{_LEAN_SETTER[kind]} {text}"


WRITERS: dict[str, Callable[[dict, list[dict]], CaseTests]] = {
    "l4": write_l4,
    "catala": write_catala,
    "scasp": write_scasp,
    "lean": write_lean,
}
