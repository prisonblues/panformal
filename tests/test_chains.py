"""Chains of conversions: model -> A -> model -> B -> model, for every fixture.

A and B range over every format that can both write and read, so a new reader joins
the chains as soon as it is registered (as test_fixtures.py does for writers). Each
chain checks two things:

- No silent loss, leg by leg (DECISIONS D20, D22). Every place where the model read
  back from A differs from the original must be accounted for by A's loss report, and
  every place where the model read back from B differs from the model B was given by
  B's report. A writer's coverage table says `full` only when a reader could get the
  construct back exactly, so a difference that no report accounts for is a writer that
  claims too much or a reader that drops something.
- Determinism. Running the chain again gives the same texts, fragments and models.

What accounts for a difference is strict (D22), and the comparison lives in
src/panformal/verify.py, which the check after every conversion uses too (D25). Each
leg reads with its import entries (D21), and an entry that names the model construct
and place it falls on counts as a report entry. The chains turn that run-time check
off, so the test stands on its own.
"""

import hashlib
import itertools
import json
import os
import subprocess
import sys

import pytest
from conftest import ROOT, fixture_names
from helpers import load_reading, outcome_document, scope_document

from panformal import convert, model, read_with_imports
from panformal.constructs import occurrences
from panformal.formats import load_plugins
from panformal.formats.l4 import code_only as l4_code
from panformal.verify import Reported, _whole, covered, differences, silent


def readable() -> list[str]:
    return sorted(n for n, f in load_plugins().items() if f.reader and f.writer)


PAIRS = list(itertools.product(readable(), repeat=2))


def entries(result, imports=None) -> Reported:
    """Every (construct, place) a leg's loss report names: the writer's entries, and the
    reader's import entries that say where in the model they fall."""
    found = [(e.construct, e.where) for e in (*result.report.lost, *result.report.approximated)]
    if imports is not None:
        logged = (*imports.lost, *imports.approximated)
        found += [e.model for e in logged if e.model is not None]
    return found


def chain(doc: dict, a: str, b: str) -> tuple[list, list[dict], list[Reported]]:
    """Run the chain; return what it produced, the three models and each leg's entries."""
    first = convert(doc, a, source_format="model", verify=False)
    middle = read_with_imports(first.text, a, verify=False)
    second = convert(middle.doc, b, source_format=a, verify=False)
    final = read_with_imports(second.text, b, verify=False)
    produced = [first.text, first.fragments, model.dump(middle.doc), second.text]
    produced.append(second.fragments)
    reported = [entries(first, middle.imports), entries(second, final.imports)]
    return produced, [doc, middle.doc, final.doc], reported


def test_every_format_that_reads_takes_part():
    assert {"json", "legalruleml", "l4"} <= set(readable())


MADE_UP = ("scope", "outcomes", "awkward")


def load(name: str) -> dict:
    """A fixture's reading, or one of the made-up documents: the scope and outcome
    documents, and the awkward one test_full_claims builds to break `full` claims."""
    if name == "scope":
        return scope_document()
    if name == "outcomes":
        return outcome_document()
    if name == "awkward":
        from test_full_claims import awkward

        return awkward()
    return load_reading(name)


@pytest.mark.parametrize(("a", "b"), PAIRS, ids=[f"{a}-{b}" for a, b in PAIRS])
@pytest.mark.parametrize("name", [*fixture_names(), *MADE_UP])
def test_chain_reports_every_difference_and_is_deterministic(name, a, b):
    produced, models, reported = chain(load(name), a, b)
    first, second = silent(models, reported)
    assert first == [], f"writing {a} and reading it back changed these places unreported"
    assert second == [], f"writing {b} and reading it back changed these places unreported"
    again, models_again, _ = chain(load(name), a, b)
    assert again == produced, "the chain's outputs are not deterministic"
    assert model.dump(models_again[2]) == model.dump(models[2])


def chain_digest(names: list[str]) -> str:
    """One digest of every chain's outputs over the given fixtures, in this process."""
    digest = hashlib.sha256()
    for name in names:
        for a, b in PAIRS:
            produced, models, _ = chain(load_reading(name), a, b)
            digest.update(json.dumps([produced, models[2]], sort_keys=True).encode("utf-8"))
    return digest.hexdigest()


def test_chains_do_not_depend_on_hash_randomisation():
    """Set and dict order can change between processes; the outputs must not."""
    names = fixture_names()[:3]
    code = (
        "import sys; sys.path.insert(0, 'tests'); "
        f"from test_chains import chain_digest; print(chain_digest({names!r}))"
    )
    digests = set()
    for seed in ("1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        out = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True
        )
        assert out.returncode == 0, out.stderr[-2000:]
        digests.add(out.stdout.strip())
    assert len(digests) == 1


def test_differences_name_the_place_that_changed():
    before = {"statements": [{"key": "s", "if": {"op": "atom", "rel": "x"}, "times": [1, 2]}]}
    after = {"statements": [{"key": "s", "if": {"op": "atom", "rel": "y"}, "times": [1]}]}
    assert differences(before, after) == ["statements[0].if.rel", "statements[0].times[1]"]
    assert differences({"terms": [{"key": "t"}]}, {}) == ["terms[0]"]
    assert differences({"a": 1}, {}) == ["a"]
    assert covered("statements[0].if.rel", ["statements[0].if"])
    assert not covered("statements[0].iffy", ["statements[0].if"])
    assert not covered("statements[0]", ["statements[0].if"])


def test_statements_are_compared_by_key():
    a, b, c = ({"key": k, "action": k} for k in "abc")
    assert differences({"statements": [a, b]}, {"statements": [c, a, b]}) == ["statements[+c]"]
    assert differences({"statements": [a, b]}, {"statements": [b]}) == ["statements[0]"]
    renamed = {"key": "z", "action": "a"}
    assert differences({"statements": [a, b]}, {"statements": [b, renamed]}) == [
        "statements[0].key"
    ]


def test_a_reading_given_back_as_a_statement_is_compared_with_the_reading():
    reading = {"key": "s.r1", "action": "x"}
    alternative = {"primary": True, "answer": "yes", "statement": reading}
    before = {"statements": [{"key": "s", "question": "q", "alternatives": [alternative]}]}
    after = {"statements": [{"key": "s", "action": "x"}, {"key": "s.r1", "action": "y"}]}
    assert differences(before, after) == [
        "statements[0].alternatives[0].statement.action",
        "statements[0].question",
        "statements[0].alternatives[0]",
        "statements[0].action",
    ]


def test_each_leg_answers_to_its_own_report():
    one, two, three = ({"base": x, "statements": []} for x in "abc")
    assert silent([one, two, three], [[("base", "base")], []]) == [[], ["base"]]
    assert silent([one, one, three], [[("base", "base")], []]) == [[], ["base"]]


def _roles(parent: str) -> dict:
    roles = [{"key": "parent", "label": "P"}, {"key": "child", "label": "C"}]
    roles[1]["sub_class_of"] = parent
    return {"roles": roles, "statements": []}


def test_a_broad_entry_does_not_account_for_a_construct_inside_it():
    """`role` at roles[1] does not account for a changed roles[1].sub_class_of: only
    `role.sub_class_of` there does (D22). The old rule took any entry around it."""
    before, after = _roles("parent"), _roles("Parent")
    assert differences(before, after) == ["roles[1].sub_class_of"]
    broad = [("role", "roles[1]")]
    assert covered("roles[1].sub_class_of", [w for _, w in broad])
    assert silent([before, after], [broad]) == [["roles[1].sub_class_of"]]
    assert silent([before, after], [[("role.sub_class_of", "roles[1].sub_class_of")]]) == [[]]


def _statement(key: str, **extra) -> dict:
    body = {"key": key, "modality": None, "bearer": None, "action": {"text": key}}
    return body | extra | {"source": {"system_source": "urn:x"}}


def test_an_entry_must_be_at_the_place_of_its_construct():
    before = {"statements": [_statement("s", **{"if": {"op": "atom", "kind": "fact", "rel": "x"}})]}
    after = {"statements": [_statement("s", **{"if": {"op": "atom", "kind": "fact", "rel": "y"}})]}
    elsewhere = [("fact", "statements[1].if")]
    assert silent([before, after], [elsewhere]) == [["statements[0].if.rel"]]
    assert silent([before, after], [[("fact", "statements[0].if")]]) == [[]]
    assert silent([before, after], [[("rule.if", "statements[0].if")]]) == [[]]


def test_a_tree_that_changes_shape_is_accounted_for_by_its_construct():
    """`and [a]` read back as `a`: the junction belongs to rule.if, and what lies below
    it is compared with a different tree, so rule.if accounts for all of it; `neg`,
    which did not change, accounts for none of it."""
    a = {"op": "atom", "kind": "fact", "rel": "a"}
    negated = {"op": "neg", "formulas": [a]}
    before = {"statements": [_statement("s", **{"if": {"op": "and", "formulas": [negated]}})]}
    after = {"statements": [_statement("s", **{"if": negated})]}
    assert "statements[0].if.op" in differences(before, after)
    assert silent([before, after], [[("rule.if", "statements[0].if")]]) == [[]]
    assert silent([before, after], [[("neg", "statements[0].if.formulas[0]")]])[0] != []


def test_a_field_only_the_result_has_is_owned_by_its_own_construct():
    """A description that a reader adds is the description's to account for, at the
    place of the statement as the starting model numbers it."""
    before = {"statements": [_statement("a"), _statement("b")]}
    after = {"statements": [_statement("b", description="new"), _statement("a")]}
    assert differences(before, after) == ["statements[1].description"]
    right = [("description", "statements[1].description")]
    assert silent([before, after], [right]) == [[]]
    assert silent([before, after], [[("description", "statements[0].description")]]) == [
        ["statements[1].description"]
    ]


def test_an_import_entry_accounts_only_with_its_model_place():
    from panformal.report import ImportLog

    log = ImportLog("x")
    log.approximate("x:Thing", "line 1", "read in part")
    log.approximate("x:Base", "line 2", "read in part", model=("base", "base"))

    class Result:
        class report:  # noqa: N801  the shape of a ConversionResult's report
            lost: list = []
            approximated: list = []

    assert entries(Result, log) == [("base", "base")]


def test_an_alternatives_entry_holds_everything_but_the_inside_of_a_reading():
    assert _whole("statements[0].question", "statements[0]")
    assert _whole("statements[0].alternatives[1]", "statements[0]")
    assert not _whole("statements[0].alternatives[1].statement.action", "statements[0]")
    assert _whole("statements[0].alternatives[1].statement.action", "statements[0].alternatives[1]")


def leaves(value: object, where: str = "") -> list[str]:
    """The path of every scalar in a document."""
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in leaves(v, f"{where}.{k}" if where else k)]
    if isinstance(value, list):
        return [p for i, v in enumerate(value) for p in leaves(v, f"{where}[{i}]")]
    return [where]


@pytest.mark.parametrize("name", fixture_names())
def test_every_field_lies_in_the_place_of_a_construct(name):
    """So a loss report can name any change: keys and the profile version aside, every
    field is inside a place `occurrences` gives (D20)."""
    doc = load_reading(name)
    named = [where for _, where in occurrences(doc)]
    unnamed = [
        p
        for p in leaves(doc)
        if not (p == "profile_version" or p.endswith(".key")) and not covered(p, named)
    ]
    assert unnamed == []


def code_cases() -> list[tuple[str, dict]]:
    from test_l4 import constitutive_requirements, kitchen_sink, reading_doc

    made_up = [("kitchen-sink", kitchen_sink()), ("readings", reading_doc())]
    made_up.append(("constitutive-requirements", constitutive_requirements()))
    return [(name, load_reading(name)) for name in fixture_names()] + made_up


@pytest.mark.parametrize(("name", "doc"), code_cases(), ids=[n for n, _ in code_cases()])
def test_the_l4_report_holds_for_the_code_alone(name, doc):
    """L4's coverage table describes what the L4 code carries (D20): with panformal's
    own comments deleted, every place that changes is still one the report names."""
    written = convert(doc, "l4")
    back = read_with_imports(l4_code(written.text), "l4")
    assert silent([model.canonical(doc), back.doc], [entries(written, back.imports)]) == [[]]
