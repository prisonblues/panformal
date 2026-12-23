"""Cases written as each target's own tests (DECISIONS D35).

The expected values are the hand-worked tables of tests/oracles/cases.py. Each target's
own tool runs the files: a right case must pass, and the same case with any other
expected value must fail, or the tests would prove nothing.
"""

import copy
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from conftest import FIXTURES, ROOT, fixture_names
from helpers import load_reading
from oracles.cases import Input as OracleInput
from oracles.cases import all_cases, atom, document, neg, override, rule
from test_catala import needs_catala, run_catala
from test_l4 import needs_checker, run_l4
from test_lean import LEAN_DIR, built_kernel  # noqa: F401 (a fixture)
from test_scasp import SOLVER, needs_solver

from panformal import InvalidDocument, validate_cases, write_tests
from panformal.cases import Reading, _atoms
from panformal.cli import main

VALUES = {"t": "true", "f": "false", "n": "neither"}
TARGETS = ["l4", "catala", "scasp", "lean"]
ORACLES = {case.name: case for case in all_cases()}
EXAMPLE = FIXTURES / "gdpr-art34-3" / "cases.json"


def given(item: OracleInput, value: str) -> dict:
    out = {"kind": item.kind, "value": VALUES[value]}
    if item.kind != "holds":
        return out | {"rel": item.text}
    return out | {"target": item.target} | ({"outcome": item.outcome} if item.outcome else {})


def case(key: str, known: list[dict], expect: dict) -> dict:
    return {"key": key, "author": "tests/oracles/cases.py", "given": known, "expect": expect}


def cases_of(*cases: dict) -> dict:
    return {"cases_version": "0.1", "cases": list(cases)}


def oracle_cases(name: str) -> dict:
    """An oracle's rows that a case can say: no input both ways, no breach, and the
    primary reading."""
    oracle, out = ORACLES[name], []
    for n, (row, want) in enumerate(oracle.rows):
        if any(row[i] == "b" for i in oracle.inputs) or row.get("choice", "r1") != "r1":
            continue
        if row.get("performed", "n") != "n":
            continue
        known = [given(i, row[k]) for k, i in oracle.inputs.items() if row[k] != "n"]
        expect = {s: VALUES[v] for s, v in want.items() if v in VALUES and s != "remedy"}
        if expect:
            out.append(case(f"row-{n}", known, expect))
    return cases_of(*out)


# Each target's tool, and whether every test in a file passes.


def l4_passes(text: str, folder: Path) -> bool:
    path = folder / "case.l4"
    path.write_text(text, "utf-8")
    envelope = run_l4("run", path)
    results = envelope["results"]
    assert results and all(r["kind"] == "assertion" for r in results), envelope
    return all(r["value"] is True for r in results)


def catala_passes(text: str, folder: Path) -> bool:
    path = folder / "cases.catala_en"
    path.write_text(text, "utf-8")
    done = run_catala("interpret", str(path))
    said = done.stdout + done.stderr
    assert done.returncode == 0 or "ssertion" in said, said
    return done.returncode == 0


def scasp_passes(text: str, folder: Path) -> bool:
    (folder / "case.pl").write_text(text, "utf-8")
    command = [SOLVER, "--unknown=error", "--json=-", "case.pl"]
    done = subprocess.run(command, capture_output=True, text=True, timeout=120, cwd=folder)
    assert done.returncode == 0 and "ERROR" not in done.stderr, done.stderr
    return bool(json.loads(done.stdout)["answers"])


def lean_passes(text: str, folder: Path) -> bool:
    path = folder / "Cases.lean"
    path.write_text(text, "utf-8")
    command = ["lake", "env", "lean", str(path)]
    done = subprocess.run(command, capture_output=True, text=True, timeout=300, cwd=LEAN_DIR)
    said = done.stdout + done.stderr
    assert done.returncode == 0 or "did not evaluate to" in said, said
    return done.returncode == 0


def passing(files: dict[str, str], passes, tmp_path: Path) -> dict[str, bool]:
    """Whether each file passes; a few at once, each in a folder of its own."""

    def one(name: str) -> bool:
        folder = tmp_path / name
        folder.mkdir(parents=True, exist_ok=True)
        return passes(files[name], folder)

    with ThreadPoolExecutor(4) as pool:
        return dict(zip(files, pool.map(one, files), strict=True))


RUN = [
    pytest.param("l4", l4_passes, marks=needs_checker),
    pytest.param("catala", catala_passes, marks=needs_catala),
    pytest.param("scasp", scasp_passes, marks=needs_solver),
]


@pytest.mark.parametrize("name", ORACLES)
@pytest.mark.parametrize(("target", "passes"), RUN)
def test_the_hand_worked_cases_pass_in_the_targets_own_tool(name, target, passes, tmp_path):
    made = write_tests(ORACLES[name].doc, oracle_cases(name), target)
    assert made.files or made.untested
    results = passing(made.files, passes, tmp_path)
    assert all(results.values()), results


@pytest.mark.parametrize("name", ORACLES)
def test_the_hand_worked_cases_pass_in_lean(name, built_kernel, tmp_path):  # noqa: F811
    made = write_tests(ORACLES[name].doc, oracle_cases(name), "lean")
    assert made.files or made.untested
    assert all(passing(made.files, lean_passes, tmp_path).values())


# A wrong expectation fails: closed, open, overridden and scoped rules, of both kinds.

X, Y, S = (OracleInput("fact", f"{n} holds") for n in "xys")


def mixed_doc() -> dict:
    x, y, s = atom(X), atom(Y), atom(S)
    shut = {"closed": True}
    return document(
        rule("closed-duty", "obligation", **{"if": x}, **shut),
        rule("open-duty", "obligation", **{"if": x}),
        rule("closed-status", **{"if": neg(x)}, **shut),
        rule("open-status", **{"if": x}),
        rule("scoped", "permission", **{"if": x}, scope=s, **shut),
        rule("with-needs", "obligation", **{"if": x}, requirements=y, **shut),
        rule("ban", "prohibition", **{"if": x}, **shut),
        rule("exception", "permission", **{"if": y}, relations=[override("ban")]),
        rule("always", "obligation"),
    )


ALL_KNOWN = [given(X, "t"), given(Y, "f"), given(S, "f")]
RIGHT = {
    "closed-duty": "true",
    "open-duty": "true",
    "closed-status": "false",
    "open-status": "true",
    "scoped": "neither",
    "with-needs": "true",
    "ban": "true",
    "exception": "neither",
    "always": "true",
}
OTHER_KNOWN = [given(X, "f"), given(Y, "t"), given(S, "t")]
OTHER = {
    "closed-duty": "false",
    "open-duty": "neither",
    "closed-status": "true",
    "open-status": "neither",
    "scoped": "false",
    "with-needs": "false",
    "ban": "false",
    "exception": "true",
    "always": "true",
}


def one_expectation_each(right: bool) -> dict:
    """A case for each statement and each value: the right one, or every wrong one."""
    out = []
    for n, (known, table) in enumerate(((ALL_KNOWN, RIGHT), (OTHER_KNOWN, OTHER))):
        for key, value in table.items():
            for said in VALUES.values():
                if (said == value) is right:
                    out.append(case(f"{key}-{n}-{said}", known, {key: said}))
    return cases_of(*out)


@pytest.mark.parametrize(("target", "passes"), RUN)
def test_right_expectations_pass_and_wrong_ones_fail(target, passes, tmp_path):
    right = write_tests(mixed_doc(), one_expectation_each(True), target)
    assert right.untested == []
    results = passing(right.files, passes, tmp_path)
    assert all(results.values()), results
    wrong = one_expectation_each(False)["cases"]
    if target == "catala":  # one file holds every case, so each wrong one has its own
        made = [write_tests(mixed_doc(), cases_of(c), target) for c in wrong]
        files = {c["key"]: m.files["cases.catala_en"] for c, m in zip(wrong, made, strict=True)}
    else:
        files = write_tests(mixed_doc(), cases_of(*wrong), target).files
    assert len(files) == len(wrong)
    results = passing(files, passes, tmp_path)
    assert not any(results.values()), results


def test_wrong_expectations_fail_in_lean(built_kernel, tmp_path):  # noqa: F811
    """Lean reports every #guard that fails, so one file shows them all."""
    right = write_tests(mixed_doc(), one_expectation_each(True), "lean")
    assert {u.statement for u in right.untested} == {"ban"}
    assert lean_passes(right.files["Cases.lean"], tmp_path)
    wrong = write_tests(mixed_doc(), one_expectation_each(False), "lean")
    path = tmp_path / "Wrong.lean"
    path.write_text(wrong.files["Cases.lean"], "utf-8")
    command = ["lake", "env", "lean", str(path)]
    done = subprocess.run(command, capture_output=True, text=True, timeout=300, cwd=LEAN_DIR)
    assert (done.stdout + done.stderr).count("did not evaluate to") == wrong.tested


# What a target cannot test is reported, not dropped or bent.


def untested(doc: dict, target: str, *cases: dict) -> dict[str, str]:
    made = write_tests(doc, cases_of(*cases), target)
    assert made.tested + len(made.untested) == sum(len(c["expect"]) for c in cases)
    return {u.statement: u.reason for u in made.untested}


def test_l4_leaves_out_what_turns_on_an_input_the_case_does_not_give():
    known, want = [given(X, "t")], {"closed-duty": "true", "ban": "neither"}
    reasons = untested(mixed_doc(), "l4", case("c", known, want))
    assert list(reasons) == ["ban"] and "nobody supplied" in reasons["ban"]


def test_lean_leaves_out_an_overridden_statement():
    assert "override" in untested(mixed_doc(), "lean", case("c", ALL_KNOWN, RIGHT))["ban"]


def test_a_status_with_requirements_is_left_out_everywhere():
    """L4 and s(CASP) join its requirements to it, Lean and Catala do not."""
    doc = document(rule("status", **{"if": atom(X)}, requirements=atom(Y), closed=True))
    one = case("c", [given(X, "t"), given(Y, "f")], {"status": "true"})
    for target in TARGETS:
        assert "with requirements" in untested(doc, target, one)["status"]


def test_an_override_cycle_is_left_out_except_in_l4():
    doc = ORACLES["cycle"].doc
    p, q = ORACLES["cycle"].inputs.values()
    known = [given(p, "t"), given(q, "f")]
    cycle = case("c", known, {"a": "true", "b": "false"})
    for target in ("catala", "scasp"):
        assert set(untested(doc, target, cycle)) == {"a", "b"}
    assert untested(doc, "l4", cycle) == {}


def test_a_statement_that_a_remedy_overrides_is_tested_only_by_scasp():
    repairs = {"type": "reparation", "target": "duty", "inferred": True}
    doc = document(
        rule("duty", "obligation"),
        rule("fine", "obligation", **{"if": atom(X)}, relations=[repairs, override("ban")]),
        rule("ban", "prohibition", **{"if": atom(Y)}, closed=True),
    )
    one = case("c", [given(X, "t"), given(Y, "t")], {"ban": "neither"})
    assert "breach" in untested(doc, "l4", one)["ban"]
    assert "breach" in untested(doc, "catala", one)["ban"]
    assert untested(doc, "scasp", one) == {}


def test_no_file_is_written_when_nothing_can_be_tested():
    made = write_tests(mixed_doc(), cases_of(case("c", ALL_KNOWN, {"ban": "true"})), "lean")
    assert (made.files, made.tested, len(made.untested)) == ({}, 0, 1)


# Cases that do not fit the reading.


def problems(cases: dict, doc: dict | None = None) -> list[str]:
    return [f"{i.where}: {i.message}" for i in validate_cases(cases, doc or mixed_doc())]


def test_cases_that_fit_have_no_problems():
    assert problems(cases_of(case("c", ALL_KNOWN, RIGHT))) == []
    for name, oracle in ORACLES.items():
        assert problems(oracle_cases(name), oracle.doc) == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"given": [{"kind": "fact", "rel": "x hold", "value": "true"}]}, "no fact 'x hold'"),
        ({"given": [{"kind": "judgement", "rel": "x holds", "value": "true"}]}, "no judgement"),
        ({"given": [{"kind": "holds", "target": "ban", "value": "true"}]}, "whether ban holds"),
        ({"given": ALL_KNOWN[:1] * 2}, "given twice"),
        ({"expect": {"nope": "true"}}, "the reading has no statement nope"),
        ({"expect": {}}, "cases[0].expect"),
        ({"expect": {"ban": "both"}}, "cases[0].expect.ban"),
        ({"given": [{"kind": "fact", "rel": "x holds", "value": "neither"}]}, ".value"),
        ({"given": [{"kind": "holds", "rel": "x holds", "value": "true"}]}, "'target'"),
        ({"key": "../up"}, "cases[0].key"),
    ],
)
def test_a_case_that_does_not_fit_is_refused(change, message):
    cases = cases_of(case("c", ALL_KNOWN, RIGHT) | change)
    assert any(message in p for p in problems(cases)), problems(cases)
    with pytest.raises(InvalidDocument):
        write_tests(mixed_doc(), cases, "l4")


def test_a_case_says_who_worked_it_out_and_its_key_is_its_own():
    nameless = case("c", ALL_KNOWN, RIGHT)
    del nameless["author"]
    assert "'author' is a required property" in problems(cases_of(nameless))[0]
    twice = cases_of(case("c", ALL_KNOWN, RIGHT), case("c", ALL_KNOWN, RIGHT))
    assert problems(twice) == ["cases[1].key: c is used twice"]


def test_a_remedy_has_no_expected_value():
    cases = cases_of(case("c", [], {"remedy": "neither"}))
    assert "whether a duty was performed" in problems(cases, ORACLES["reparation"].doc)[0]


def test_an_input_only_a_secondary_reading_or_a_requirement_reads_may_be_given():
    doc = ORACLES["alternatives"].doc
    known = [given(i, "t") for i in ORACLES["alternatives"].inputs.values()]
    assert problems(cases_of(case("c", known, {"p": "true"})), doc) == []


def test_an_unknown_target_and_an_invalid_reading_are_refused():
    cases = cases_of(case("c", ALL_KNOWN, RIGHT))
    with pytest.raises(ValueError, match="cannot run cases"):
        write_tests(mixed_doc(), cases, "json")
    with pytest.raises(InvalidDocument):
        write_tests(mixed_doc() | {"statements": [{"key": "x"}]}, cases, "l4")


def test_words_in_a_case_cannot_leave_their_comment():
    text = "first\n#ASSERT FALSE\r\n?- fail.\n```\n-/ \u2028end"
    one = case("c", ALL_KNOWN, {"closed-duty": "true"})
    for target in TARGETS:
        plain = write_tests(mixed_doc(), cases_of(one), target).files
        noted = write_tests(mixed_doc(), cases_of(one | {"description": text}), target).files
        for name in plain:
            assert len(noted[name].splitlines()) == len(plain[name].splitlines()), target


def test_writing_tests_changes_neither_the_reading_nor_the_cases():
    doc, cases = mixed_doc(), cases_of(case("c", ALL_KNOWN, RIGHT))
    before = copy.deepcopy((doc, cases))
    for target in TARGETS:
        write_tests(doc, cases, target)
    assert (doc, cases) == before


# Every fixture, with one input given at a time: the names in the tests are the writers'.


@pytest.mark.parametrize("name", fixture_names())
def test_every_fixtures_inputs_and_statements_are_found(name):
    doc = load_reading(name)
    reading = Reading(doc)
    known = []
    for kind, words, outcome in sorted(reading.inputs, key=str):
        one = {"kind": kind, "value": "true"}
        one |= {"target": words} if kind == "holds" else {"rel": words}
        known.append(one | ({"outcome": outcome} if outcome else {}))
    expect = {k: "true" for k in reading.body if not reading.repairs(k)}
    cases = cases_of(case("everything-is-so", known, expect))
    assert validate_cases(cases, doc) == []
    l4 = write_tests(doc, cases, "l4").files["everything-is-so.l4"]
    # What is left assumed is the writer's own: whether a duty met its time standard.
    left = [line for line in l4.splitlines() if line.startswith("ASSUME ")]
    assert all(" is done " in line for line in left), left
    # L4 writes only the primary readings, so only their inputs.
    trees = [b.get(k) for b in reading.body.values() for k in ("scope", "if", "requirements")]
    written = set().union(*(_atoms(tree) for tree in trees))
    assert l4.count(" MEANS TRUE") >= len(written)
    catala = write_tests(doc, cases, "catala").files["cases.catala_en"].partition("## Cases")[2]
    assert catala.count("Yes\n") >= len(reading.inputs)
    unknown = [line for line in catala.splitlines() if line.endswith(": Unknown")]
    assert all("_is_done_" in line for line in unknown), unknown
    scasp = write_tests(doc, cases, "scasp").files["everything-is-so.pl"]
    assert scasp.count("\nfinding(") - 1 >= len(known)  # the program has finding(nothing)


# The worked example in the documentation.


@pytest.mark.parametrize(("target", "passes"), RUN)
def test_the_example_cases_pass(target, passes, tmp_path):
    cases = json.loads(EXAMPLE.read_text("utf-8"))
    made = write_tests(load_reading("gdpr-art34-3"), cases, target)
    assert made.tested
    results = passing(made.files, passes, tmp_path)
    assert all(results.values()), results


def test_the_example_cases_pass_in_lean(built_kernel, tmp_path):  # noqa: F811
    cases = json.loads(EXAMPLE.read_text("utf-8"))
    made = write_tests(load_reading("gdpr-art34-3"), cases, "lean")
    assert made.tested and all(passing(made.files, lean_passes, tmp_path).values())


# The command line.


def test_cli_checks_and_writes_cases(tmp_path, capsys):
    reading, out = str(EXAMPLE.parent / "reading.lrml"), tmp_path / "out"
    assert main(["tests", reading, str(EXAMPLE)]) == 0
    assert main(["tests", reading, str(EXAMPLE), "-t", "scasp", "-o", str(out)]) == 0
    said = capsys.readouterr()
    assert sorted(map(str, out.iterdir())) == sorted(said.out.split())
    assert "expectations tested" in said.err
    args = ["tests", reading, str(EXAMPLE), "-t", "lean", "-o", str(out)]
    assert main(args) == 3
    assert "art34-1 is not tested: the Lean kernel" in capsys.readouterr().err
    assert main([*args, "--accept", "loss"]) == 0


def test_cli_refuses_cases_that_do_not_fit(tmp_path, capsys):
    reading, bad = str(EXAMPLE.parent / "reading.lrml"), tmp_path / "bad.json"
    bad.write_text(json.dumps(cases_of(case("c", [], {"nope": "true"}))), "utf-8")
    assert main(["tests", reading, str(bad)]) == 1
    assert "no statement nope" in capsys.readouterr().err
    assert main(["tests", reading, str(bad), "-t", "l4", "-o", str(tmp_path)]) == 1
    bad.write_text("{", "utf-8")
    assert main(["tests", reading, str(bad)]) == 1
    assert not list(tmp_path.glob("*.l4"))


def test_the_example_in_the_guide_follows_the_schema():
    guide = (ROOT / "docs" / "SEMANTICS.md").read_text("utf-8")
    example = guide.partition("## 4. Cases of your own")[2].partition("```json\n")[2]
    cases = json.loads(example.partition("```")[0])
    # Its reading is not shown, so what it names is not in this one; its shape is right.
    assert cases["cases"]
    assert all("the reading has no" in p for p in problems(cases))
