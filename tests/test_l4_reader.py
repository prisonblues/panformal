"""The L4 reader: round trips of the writer's output, real L4 examples, and refusals.

The checker tests need the `l4` command (see tests/test_l4.py); they show that the L4 the
reader refuses is valid L4 outside the subset, and that its layout rules agree with L4's.
"""

import io
import itertools
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ROOT, fixture_names
from helpers import check_expected, load_reading, outcome_document, scope_document
from test_l4 import kitchen_sink, needs_checker, reading_doc, rule, run_l4, small_doc

from panformal import FORMATS, convert, model, read, validate
from panformal.cli import main
from panformal.constructs import occurrences
from panformal.formats import l4
from panformal.formats.l4_read import read as read_l4
from panformal.formats.l4_syntax import L4Error
from panformal.report import ImportLog, ImportRefused

EXAMPLES = ROOT / "tests" / "l4-examples"
COVERAGE = FORMATS["l4"].coverage
MADE_UP = {
    "kitchen-sink": kitchen_sink,
    "readings": reading_doc,
    "scope": scope_document,
    "outcomes": outcome_document,
}


def documents() -> list[tuple[str, dict]]:
    made_up = [(name, make()) for name, make in MADE_UP.items()]
    return [(name, load_reading(name)) for name in fixture_names()] + made_up


def ids(cases: list[tuple[str, dict]]) -> list[str]:
    return [name for name, _ in cases]


def _canonical(value):
    """Drop null values and empty lists: the model treats them as absent."""
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items() if v not in (None, [], {})}
    if isinstance(value, list):
        return [_canonical(v) for v in value]
    return value


def same_as(doc: dict) -> str:
    return doc["primary_source"]["same_as"]


def strip_comments(text: str) -> str:
    """The writer's L4 without any comment. Its names and strings never hold two spaces in
    a row, so a comment after code is the only place `  -- ` occurs."""
    lines = [re.sub(r"  -- .*$", "", line) for line in text.split("\n")]
    return "\n".join(line for line in lines if not line.lstrip().startswith("--"))


# --- panformal to panformal: exact --------------------------------------------------


def test_the_l4_format_reads_and_writes(capsys):
    assert FORMATS["l4"].reader is not None
    main(["--list-formats"])
    assert re.search(r"^l4\s+rw\s", capsys.readouterr().out, re.M)


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_panformal_reads_its_own_output_back_exactly(name, doc):
    """The panformal-model comments give back the whole model, every alternative included."""
    assert _canonical(read(convert(doc, "l4").text, "l4")) == _canonical(doc)


def test_code_edited_after_writing_is_refused():
    text = convert(load_reading("gdpr-art34-3"), "l4").text
    edited = text.replace("MUST `communicate", "MAY `communicate", 1)
    with pytest.raises(L4Error, match="edited after panformal wrote it"):
        read(edited, "l4")


def test_comment_edits_alone_do_not_matter():
    text = convert(load_reading("gdpr-art34-3"), "l4").text
    edited = text.replace("-- Article 34(1): “When", "-- A note.\n-- Article 34(1): “When", 1)
    assert _canonical(read(edited, "l4")) == _canonical(load_reading("gdpr-art34-3"))


def test_a_broken_panformal_comment_is_refused():
    text = convert(load_reading("gdpr-art34-3"), "l4").text
    broken = re.sub(r"(-- panformal-model: )\{", r"\1[", text, count=1)
    with pytest.raises(L4Error, match="panformal-model comments do not hold a model document"):
        read(broken, "l4")


def test_a_file_from_another_writer_version_is_refused_by_name():
    text = convert(load_reading("gdpr-art34-3"), "l4").text
    old = text.replace(f"(output version {l4.OUTPUT_VERSION})", "(output version 3)", 1)
    old = old.replace("MUST `communicate", "MAY `communicate", 1)
    with pytest.raises(L4Error, match="output version 3 of panformal's L4 writer wrote this"):
        read(old, "l4")


# --- the code alone: what the coverage table marks full -----------------------------


def _shape(node: dict | None) -> object:
    """A condition tree as L4 carries it: operators, with every atom alike, and a group
    of one child replaced by that child (the writer writes no brackets for it)."""
    if node is None:
        return None
    if node["op"] == "atom":
        return "atom"
    if node["op"] in ("and", "or") and len(node["formulas"]) == 1:
        return _shape(node["formulas"][0])
    return [node["op"], [_shape(c) for c in node["formulas"]]]


def _flat_and(*trees: dict | None) -> dict | None:
    formulas = []
    for tree in trees:
        if tree is not None:
            same = tree["op"] == "and" and len(tree["formulas"]) > 1
            formulas += tree["formulas"] if same else [tree]
    return {"op": "and", "formulas": formulas} if formulas else None


def _logic(statement: dict) -> tuple:
    """What L4 code carries of one statement: its modality and its condition layout.

    A right is written as MAY. A constitutive rule's requirements are ANDed into its
    DECIDE, and a regulative rule's PROVIDED holds its requirements and time standards.
    """
    modality = statement["modality"]
    kind = {"right": "permission"}.get(modality, modality)
    conditions, closed = statement.get("if"), statement.get("closed", False)
    if kind is None:
        merged = _flat_and(conditions, statement.get("requirements"))
        closed = closed if conditions else merged is not None
        return kind, _shape(merged), closed if merged else None
    guard = l4._guard(None, statement["key"], statement)  # noqa: SLF001
    return kind, _shape(conditions), closed if conditions else None, _shape(guard)


def _primary_view(doc: dict) -> list[tuple]:
    views = []
    for statement in doc["statements"]:
        body = statement
        if "alternatives" in statement:
            body = next(a["statement"] for a in statement["alternatives"] if a["primary"])
        views.append(_logic({**body, "key": statement["key"]}))
    return views


def _hierarchy(doc: dict, names: dict[str, str]) -> dict[str, str]:
    by_key = {r["key"]: r for r in doc.get("roles", [])}
    return {
        names[r["key"]]: names[r["sub_class_of"]]
        for r in by_key.values()
        if r.get("sub_class_of") in by_key
    }


FULL_CHECKED = {
    "obligation",
    "prohibition",
    "permission",
    "constitutive_statement",
    "neg",
    "rule.closed",
    "no_bearer",
}


def test_every_full_construct_has_a_round_trip_check():
    full = {name for name, support in COVERAGE.items() if support.level == "full"}
    assert full == FULL_CHECKED


@pytest.mark.parametrize(("name", "doc"), documents(), ids=ids(documents()))
def test_full_constructs_survive_without_the_comments(name, doc):
    """Model -> L4 -> delete every comment -> model: modalities, NOT, closed conditions and
    the role hierarchy come back from the code alone."""
    assert any(COVERAGE[c].level == "full" for c, _ in occurrences(doc))
    back = read(strip_comments(convert(doc, "l4").text), "l4")
    assert all(issue.level == "warning" for issue in validate(back))
    assert [_logic(s) for s in back["statements"]] == _primary_view(doc)
    unborne = {s["key"] for s in doc["statements"] if s.get("bearer", "") is None}
    assert unborne <= {s["key"] for s in back["statements"] if s["bearer"] is None}
    assert "no_stated_bearer" not in {r["key"] for r in back.get("roles", [])}
    ctx = l4._context(doc)  # noqa: SLF001
    names = {key: name[1:-1] for key, name in ctx.party.items()}
    back_names = {r["key"]: r["label"] for r in back.get("roles", [])}
    assert _hierarchy(back, back_names) == _hierarchy(doc, names)


# --- L4 from the L4 project's own documentation ------------------------------------


def l4_examples() -> list[str]:
    return sorted(p.stem for p in EXAMPLES.glob("*.l4"))


def import_entries(log: ImportLog) -> list[dict]:
    """A reading's import entries, by level, with their places in the input and the model."""
    levels = (("lost", log.lost), ("approximated", log.approximated))
    return [{"level": level, **e.to_dict()} for level, entries in levels for e in entries]


def pin_reading(folder: Path, stem: str, update: bool) -> dict | None:
    """Pin what the reader does with a file: its model and import entries
    (`<stem>.model.json`, `<stem>.imports.json`), or its exact refusal
    (`<stem>.refused.txt`). Returns the model, or None for a refusal."""
    text = (folder / f"{stem}.l4").read_text("utf-8")
    refused = folder / f"{stem}.refused.txt"
    pinned = [folder / f"{stem}.model.json", folder / f"{stem}.imports.json"]
    log = ImportLog("l4")
    try:
        doc = read_l4(text, log)
    except L4Error as error:
        check_expected(refused, f"{error}\n", update)
        for path in pinned if update else []:
            path.unlink(missing_ok=True)
        assert not any(path.exists() for path in pinned)
        return None
    assert validate(doc) == []
    check_expected(pinned[0], model.dump(doc), update)
    check_expected(pinned[1], model.dump(import_entries(log)), update)
    if update:
        refused.unlink(missing_ok=True)
    assert not refused.exists()
    return doc


@pytest.mark.parametrize("example", l4_examples())
def test_l4_example_reads_to_pinned_model_or_is_refused(example, update):
    pin_reading(EXAMPLES, example, update)


@needs_checker
@pytest.mark.parametrize("example", l4_examples())
def test_l4_example_passes_the_l4_checker(example):
    envelope = run_l4("check", EXAMPLES / f"{example}.l4")
    assert envelope["ok"], "\n".join(envelope["problems"])


def test_primary_source_is_an_ref_url_else_a_digest_of_the_text():
    rule = "ASSUME x IS A BOOLEAN\nGIVETH A BOOLEAN\nDECIDE `y` IF x\n"
    cited = "@ref url https://example.org/act\n§ `The Act`\n\n" + rule
    assert same_as(read_l4(cited)) == "https://example.org/act"
    digest = same_as(read(rule, "l4"))
    assert digest.startswith("ni:///sha-256;") and digest == same_as(read(rule, "l4"))


HAND_WRITTEN = """\
DECLARE Party IS ONE OF
    `the seller`
    `the buyer`

DECLARE Action IS ONE OF `deliver`, `pay`

@desc judgement: a person decides it
ASSUME `the goods are suitable` IS A BOOLEAN

@ref Section 2
ASSUME `the buyer accepted` IS A BOOLEAN
ASSUME `the order is cancelled` IS A BOOLEAN

@ref Section 1
GIVETH A BOOLEAN
DECIDE `a contract exists` IF
        `the buyer accepted`
    AND `is valid`
    UNLESS `the order is cancelled`
    WHERE
        `is valid` MEANS `the goods are suitable` OR `the buyer accepted`

@ref Section 3
@desc The seller's duty
GIVETH A DEONTIC Party Action
`delivery` MEANS
    IF `a contract exists`
    THEN PARTY `the seller`
         MUST `deliver`
         PROVIDED NOT `the order is cancelled`
         WITHIN 7
         LEST PARTY `the buyer`
              MAY `pay`
    ELSE REFUSE "the text says nothing then"
"""


def test_hand_written_l4_reads_as_documented():
    log = ImportLog("l4")
    doc = read_l4(HAND_WRITTEN, log)
    assert [(e.construct, e.where, e.model) for e in log.approximated] == [
        ("L4 WHERE", "line 18", ("rule.if", "statements[0].if"))
    ]
    assert [(e.construct, e.where) for e in log.lost] == [("L4 REFUSE", "line 34")]
    with pytest.raises(ImportRefused):
        read_l4(HAND_WRITTEN)
    assert validate(doc) == []
    source = same_as(doc)
    assert source.startswith("ni:///sha-256;")
    contract, delivery, repair = doc["statements"]
    atoms = {"accepted": "the buyer accepted", "cancelled": "the order is cancelled"}
    accepted = {"op": "atom", "kind": "fact", "rel": atoms["accepted"]}
    accepted["source"] = {"system_source": source, "ref_id": "Section 2"}
    suitable = {"op": "atom", "kind": "judgement", "rel": "the goods are suitable"}
    cancelled = {"op": "atom", "kind": "fact", "rel": atoms["cancelled"]}
    assert contract["if"] == {
        "op": "and",
        "formulas": [
            accepted,
            {"op": "or", "formulas": [suitable, accepted]},
            {"op": "neg", "formulas": [cancelled]},
        ],
    }
    assert contract["closed"] is True and contract["modality"] is None
    assert delivery["if"] == {
        "op": "atom",
        "kind": "holds",
        "rel": "a contract exists",
        "target": "a_contract_exists",
    }
    assert "closed" not in delivery  # ELSE REFUSE: an open list
    assert delivery["requirements"] == {"op": "neg", "formulas": [cancelled]}
    within = delivery["times"][0]
    assert within["duration"] is None and within["paraphrase"] == "WITHIN 7"
    assert delivery["source"] == {"system_source": source, "ref_id": "Section 3"}
    assert "labels" not in delivery  # @desc is read and dropped: the model has no labels
    assert repair["modality"] == "permission" and repair["bearer"] == "the_buyer"
    assert repair["relations"] == [{"type": "reparation", "target": "delivery", "inferred": True}]


def cli_to_l4(source: str, out: str) -> dict:
    """Run the CLI from L4 to L4, then read its output back in-process. L4 carries much of
    the model only in comments, and a hand-written REFUSE reason is lost, so the CLI is
    told to accept losses."""
    assert main(["-f", "l4", source, "-t", "l4", "-o", out, "--accept", "loss"]) == 0
    return read(Path(out).read_text("utf-8"), "l4")


def test_cli_reads_l4(tmp_path):
    source = tmp_path / "rules.l4"
    source.write_text(convert(load_reading("gdpr-art34-3"), "l4").text, "utf-8")
    back = cli_to_l4(str(source), str(tmp_path / "out.l4"))
    assert _canonical(back) == _canonical(load_reading("gdpr-art34-3"))


def test_the_source_depends_on_the_text_not_the_file_name(tmp_path, monkeypatch):
    """No local path or file name leaks into the reading: the same text read from two
    files, or from stdin, has one source, the digest of the text."""
    monkeypatch.chdir(tmp_path)
    Path("sale.l4").write_text(HAND_WRITTEN, "utf-8")
    back = cli_to_l4("sale.l4", "out.l4")
    digest = same_as(read_l4(HAND_WRITTEN, ImportLog("l4")))
    assert same_as(back) == digest
    assert back["statements"][0]["source"]["system_source"] == digest
    Path("sub").mkdir()
    Path("sub/other.l4").write_text(HAND_WRITTEN, "utf-8")
    assert same_as(cli_to_l4(str(tmp_path / "sub/other.l4"), "abs.l4")) == digest
    monkeypatch.setattr(sys, "stdin", io.StringIO(HAND_WRITTEN))
    assert same_as(cli_to_l4("-", "stdin.l4")) == digest


def test_importing_panformal_does_not_load_the_reader():
    code = (
        "import sys, panformal; "
        "print([m for m in sys.modules if m.startswith('panformal.formats.l4_')])"
    )
    out = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True)
    assert out.stdout.strip() == "[]"


# --- refusals: valid L4 outside the subset -----------------------------------------

PARTIES = (
    "DECLARE Party IS ONE OF `the seller`\nDECLARE Action IS ONE OF `pay` HAS amount IS A NUMBER\n"
)
SIMPLE_ACTIONS = "DECLARE Party IS ONE OF `the seller`\nDECLARE Action IS ONE OF `pay`, `deliver`\n"

REFUSED = {
    "a computed value": (
        "GIVEN age IS A NUMBER\nGIVETH A NUMBER\nDECIDE `twice` age IS age TIMES 2\n",
        "twice gives a NUMBER, a computed value",
    ),
    "a comparison of a computed value": (
        "GIVEN age IS A NUMBER\nGIVETH A BOOLEAN\nDECIDE `adult` age IF `twice` AT LEAST 36\n"
        "    WHERE `twice` MEANS age TIMES 2\n",
        "twice is computed by the file",
    ),
    "the ditto mark": (
        "ASSUME a IS A BOOLEAN\n\n`f` MEANS a\n`g` ^     ^\n",
        "the ditto mark ^",
    ),
    "function application": (
        "GIVEN x IS A BOOLEAN\nGIVETH A BOOLEAN\n`g` x MEANS x\n\n"
        "ASSUME y IS A BOOLEAN\nGIVETH A BOOLEAN\nDECIDE `h` IF `g` y\n",
        "applied to arguments",
    ),
    "constructor with fields": (PARTIES, "has fields"),
    "ROR": (
        SIMPLE_ACTIONS
        + "\nGIVETH A DEONTIC Party Action\n`r` MEANS\n"
        + "    (PARTY `the seller` MUST `pay`) ROR (PARTY `the seller` MUST `deliver`)\n",
        "ROR",
    ),
    "a boolean constant as a condition": (
        "GIVETH A BOOLEAN\nDECIDE `always` IF TRUE AND TRUE\n",
        "no model form",
    ),
    "an `applies` rule tested where the writer does not test it": (
        "ASSUME a IS A BOOLEAN\n\nGIVETH A BOOLEAN\nDECIDE `r applies` IF a\n\n"
        "GIVETH A BOOLEAN\nDECIDE r IF `r applies`\n\n"
        "GIVETH A BOOLEAN\nDECIDE s IF NOT `r applies`\n",
        "only where panformal's writer tests it",
    ),
    "a string escape the model cannot hold": (
        SIMPLE_ACTIONS
        + "ASSUME a IS A BOOLEAN\n\nGIVETH A DEONTIC Party Action\n`r` MEANS\n"
        + '    IF a THEN PARTY `the seller` MUST `pay` ELSE REFUSE "one\\ntwo"\n',
        "only the string escapes",
    ),
    "two IF outcomes and REFUSE": (
        SIMPLE_ACTIONS
        + "ASSUME a IS A BOOLEAN\nASSUME b IS A BOOLEAN\n\nGIVETH A DEONTIC Party Action\n"
        + "`r` MEANS\n    IF a THEN PARTY `the seller` MUST `pay`\n"
        + "    ELSE IF b\n         THEN PARTY `the seller` MUST `deliver`\n"
        + '         ELSE REFUSE "the text says nothing then"\n',
        "more than one IF outcome and REFUSE",
    ),
    "DO with a LEST BREACH": (
        SIMPLE_ACTIONS
        + "\nGIVETH A DEONTIC Party Action\n`r` MEANS PARTY `the seller` DO `pay` WITHIN 5\n",
        "works as MUST",
    ),
    "DO with no WITHIN before a LEST rule": (
        SIMPLE_ACTIONS
        + "\nGIVETH A DEONTIC Party Action\n`r` MEANS\n    PARTY `the seller`\n    DO `pay`\n"
        + "    LEST (PARTY `the seller` MUST `deliver`)\n",
        "never reaches its LEST",
    ),
    "a rule that starts itself through HENCE": (
        SIMPLE_ACTIONS
        + "\nGIVETH A DEONTIC Party Action\n`r` MEANS PARTY `the seller` MUST `pay` HENCE `r`\n",
        "starts itself through HENCE",
    ),
    "a rule named after HENCE and after LEST": (
        SIMPLE_ACTIONS
        + "\nGIVETH A DEONTIC Party Action\n`r1` MEANS PARTY `the seller` MUST `pay` HENCE `r3`\n"
        + "\nGIVETH A DEONTIC Party Action\n`r2` MEANS PARTY `the seller` MUST `pay` LEST `r3`\n"
        + "\nGIVETH A DEONTIC Party Action\n`r3` MEANS PARTY `the seller` MUST `deliver`\n",
        "named after HENCE and after LEST",
    ),
    "`kind of` in a file with no parties": (
        "DECLARE Person IS ONE OF Alice, Bob\n\nGIVEN p IS A Person\nGIVETH A MAYBE Person\n"
        "`kind of` p MEANS\n    CONSIDER p\n    WHEN Alice THEN JUST Bob\n"
        "    OTHERWISE NOTHING\n",
        "which is not a party",
    ),
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_reader_refuses_what_it_does_not_read(case):
    text, message = REFUSED[case]
    with pytest.raises(L4Error, match=re.escape(message)) as info:
        read(text, "l4")
    assert re.match(r"L4 line \d+: ", str(info.value))


@needs_checker
@pytest.mark.parametrize("case", sorted(REFUSED))
def test_what_the_reader_refuses_is_valid_l4(case, tmp_path):
    path = tmp_path / "refused.l4"
    path.write_text(REFUSED[case][0], "utf-8")
    envelope = run_l4("check", path)
    assert envelope["ok"], "\n".join(envelope["problems"])


def test_not_reaching_over_a_connective_on_one_line_is_refused():
    """L4 refuses this spelling too (check/negation-reaches-over-connective)."""
    text = (
        "ASSUME a IS A BOOLEAN\nASSUME b IS A BOOLEAN\n"
        "GIVETH A BOOLEAN\nDECIDE `f` IF NOT a AND b\n"
    )
    with pytest.raises(L4Error, match="NOT reaches to the end of the line"):
        read(text, "l4")


def test_a_clause_left_of_its_party_is_refused():
    text = SIMPLE_ACTIONS + (
        "\nGIVETH A DEONTIC Party Action\n`r` MEANS\n    PARTY `the seller`\n"
        "    MUST `pay`\n    HENCE\n        PARTY `the seller`\n        MUST `deliver`\n"
        "    LEST BREACH\n"
    )
    with pytest.raises(L4Error, match="LEST is left of its PARTY"):
        read(text, "l4")


L4_REJECTS = {
    "an import of a module of the encoding's own": (
        "IMPORT `coa-core`\n",
        "imports the module `coa-core`, which this reader cannot resolve",
    ),
    "a number input as a condition": (
        "ASSUME age IS A NUMBER\nGIVETH A BOOLEAN\nDECIDE `adult` IF age\n",
        "age is a NUMBER, not a BOOLEAN, so it is no condition",
    ),
    "arithmetic as a condition": (
        "GIVEN age IS A NUMBER\nGIVETH A BOOLEAN\nDECIDE `adult` age IF age PLUS 1\n",
        "uses the value 'age PLUS 1' where a condition must be",
    ),
    "a number field as a condition": (
        "DECLARE P HAS\n    age IS A NUMBER\n"
        "GIVEN p IS A P\nGIVETH A BOOLEAN\nDECIDE `f` p IF p's age\n",
        "p's age is a NUMBER, not a BOOLEAN",
    ),
    "a field the record does not have": (
        "DECLARE P HAS\n    age IS A NUMBER\n"
        "GIVEN p IS A P\nGIVETH A BOOLEAN\nDECIDE `f` p IF p's height EQUALS 2\n",
        "the record type P has no field height",
    ),
    "an ASSUME twice": (
        "ASSUME a IS A BOOLEAN\nASSUME a IS A BOOLEAN\nGIVETH A BOOLEAN\nDECIDE r IF a\n",
        "a is defined twice",
    ),
    "a DEONTIC rule that gives a boolean": (
        SIMPLE_ACTIONS + "ASSUME a IS A BOOLEAN\n\nGIVETH A DEONTIC Party Action\n`r` MEANS a\n",
        "r gives a DEONTIC Party Action but is no PARTY rule",
    ),
}


@pytest.mark.parametrize("case", sorted(L4_REJECTS))
def test_reader_refuses_what_l4_rejects(case):
    text, message = L4_REJECTS[case]
    with pytest.raises(L4Error, match=re.escape(message)):
        read(text, "l4")


@needs_checker
@pytest.mark.parametrize("case", sorted(L4_REJECTS))
def test_l4_rejects_it_too(case, tmp_path):
    path = tmp_path / "rejected.l4"
    path.write_text(L4_REJECTS[case][0], "utf-8")
    assert not run_l4("check", path)["ok"]


def test_a_rule_named_like_a_helper_is_an_ordinary_rule():
    """`r applies` is panformal's helper only when r tests it where the writer does. Here
    r does not, so it is a rule of its own, and s refers to it, not to r."""
    text = (
        "ASSUME a IS A BOOLEAN\n\nGIVETH A BOOLEAN\nDECIDE r IF a\n\n"
        "GIVETH A BOOLEAN\nDECIDE `r applies` IF NOT a\n\n"
        "GIVETH A BOOLEAN\nDECIDE s IF `r applies`\n"
    )
    r, applies, s = read(text, "l4")["statements"]
    assert (r["key"], applies["key"], s["key"]) == ("r", "r_applies", "s")
    assert applies["if"]["op"] == "neg"
    assert s["if"]["target"] == "r_applies"


RAND_RULE = SIMPLE_ACTIONS + (
    "\n"
    "GIVETH A DEONTIC Party Action\n`r` MEANS\n"
    "    (PARTY `the seller` MUST `deliver`) RAND (PARTY `the seller` MUST `pay`)\n"
)


def test_relations_to_and_from_a_rand_rule_reach_each_of_its_statements():
    lest = RAND_RULE + (
        "\nGIVETH A DEONTIC Party Action\n`s` MEANS\n    PARTY `the seller` MUST `pay`\n"
        "    LEST `r`\n"
    )
    r1, r2, s = read(lest, "l4")["statements"]
    reparation = [{"type": "reparation", "target": "s", "inferred": True}]
    assert (r1["key"], r2["key"]) == ("r.1", "r.2")
    assert r1["relations"] == reparation and r2["relations"] == reparation
    override = SIMPLE_ACTIONS + (
        "ASSUME b IS A BOOLEAN\n\nGIVETH A BOOLEAN\nDECIDE `o applies` IF b\n\n"
        "GIVETH A DEONTIC Party Action\n`o` MEANS\n"
        "    IF `o applies` THEN PARTY `the seller` MAY `pay` ELSE FULFILLED\n\n"
        "GIVETH A DEONTIC Party Action\n`r` MEANS\n"
        "    IF `o applies` THEN FULFILLED\n"
        "    ELSE (PARTY `the seller` MUST `deliver`) RAND (PARTY `the seller` MUST `pay`)\n"
    )
    doc = read(override, "l4")
    o = doc["statements"][0]
    assert [r["target"] for r in o["relations"]] == ["r.1", "r.2"]


def test_a_reference_to_a_rand_rule_is_refused():
    text = RAND_RULE + (
        "\n@desc reference: decided by `r`\nASSUME x IS A BOOLEAN\n\n"
        "GIVETH A BOOLEAN\nDECIDE `y` IF x\n"
    )
    with pytest.raises(L4Error, match="the reference to r names no statement"):
        read_l4(text)


def test_reader_refuses_text_that_is_not_l4():
    with pytest.raises(L4Error):
        read("<lrml:LegalRuleML/>", "l4")


# --- forms read since D19, each checked against `l4 run` ---------------------------

ACTIONS3 = (
    "DECLARE Party IS ONE OF `the seller`\nDECLARE Action IS ONE OF `pay`, `deliver`, `cancel`\n"
)
OUTCOMES = ACTIONS3 + (
    "\nGIVEN a IS A BOOLEAN\n      b IS A BOOLEAN\nGIVETH A DEONTIC Party Action\n`r` a b MEANS\n"
    "    IF a THEN PARTY `the seller` MUST `pay`\n"
    "    ELSE IF b\n         THEN PARTY `the seller` MUST `deliver`\n"
    "         ELSE PARTY `the seller` MAY `cancel`\n"
)
BOOLEAN_OUTCOMES = (
    "GIVEN a IS A BOOLEAN\n      b IS A BOOLEAN\nGIVETH A BOOLEAN\nDECIDE `f` a b IS\n"
    "    IF a THEN b\n    ELSE IF b\n         THEN FALSE\n         ELSE TRUE\n"
)
HENCE_NAMED = ACTIONS3 + (
    "\nGIVETH A DEONTIC Party Action\n`r1` MEANS PARTY `the seller` MUST `pay` HENCE `r2`\n"
    "\nGIVETH A DEONTIC Party Action\n`r2` MEANS PARTY `the seller` MUST `deliver`\n"
)
DO_RULE = ACTIONS3 + (
    "\nGIVETH A DEONTIC Party Action\n`d` MEANS\n    PARTY `the seller`\n    DO `pay`\n"
    "    WITHIN 5\n    HENCE (PARTY `the seller` MUST `deliver`)\n"
    "    LEST (PARTY `the seller` MAY `cancel`)\n"
)
INPUTS = list(itertools.product([True, False], repeat=2))


def holds(node: dict, values: dict[str, bool]) -> bool:
    """A condition tree, two-valued, with each atom's value given by its words."""
    if node["op"] == "atom":
        return values[node["rel"]]
    found = [holds(child, values) for child in node["formulas"]]
    return {"and": all, "or": any}.get(node["op"], lambda f: not f[0])(found)


def duties(doc: dict, values: dict[str, bool]) -> set[str]:
    """The actions of the statements whose conditions hold."""
    return {
        s["action"]["text"]
        for s in doc["statements"]
        if holds(s.get("if") or {"op": "and", "formulas": []}, values)
    }


def evaluated_actions(value: str) -> set[str]:
    """The actions in a deontic value that `l4 run` printed (FULFILLED has none)."""
    return set(re.findall(r"^(?:MUST NOT|MUST|MAY|SHANT) (.+)$", value, re.M))


def results(text: str, tmp_path: Path) -> list[str]:
    path = tmp_path / "wider.l4"
    path.write_text(text, "utf-8")
    envelope = run_l4("run", path)
    assert envelope["ok"] and envelope["problems"] == [], envelope["problems"]
    return [r["value"] for r in envelope["results"]]


def test_an_if_chain_with_several_outcomes_reads_as_one_statement_each():
    doc = read_l4(OUTCOMES)
    assert [s["key"] for s in doc["statements"]] == ["r.1", "r.2", "r.3"]
    assert all(s["closed"] for s in doc["statements"])
    assert doc["statements"][2]["if"] == {
        "op": "and",
        "formulas": [
            {"op": "neg", "formulas": [{"op": "atom", "kind": "fact", "rel": "a"}]},
            {"op": "neg", "formulas": [{"op": "atom", "kind": "fact", "rel": "b"}]},
        ],
    }


@needs_checker
def test_several_outcomes_mean_what_l4_means(tmp_path):
    doc = read_l4(OUTCOMES)
    evals = "".join(f"#EVAL `r` {str(a).upper()} {str(b).upper()}\n" for a, b in INPUTS)
    found = results(OUTCOMES + "\n" + evals, tmp_path)
    for (a, b), value in zip(INPUTS, found, strict=True):
        assert evaluated_actions(value) == duties(doc, {"a": a, "b": b}), (a, b)


@needs_checker
def test_a_boolean_rule_with_several_outcomes_means_what_l4_means(tmp_path):
    (statement,) = read_l4(BOOLEAN_OUTCOMES)["statements"]
    assert statement["closed"] is True
    evals = "".join(f"#EVAL `f` {str(a).upper()} {str(b).upper()}\n" for a, b in INPUTS)
    found = results(BOOLEAN_OUTCOMES + "\n" + evals, tmp_path)
    for (a, b), value in zip(INPUTS, found, strict=True):
        assert value == str(holds(statement["if"], {"a": a, "b": b})).upper(), (a, b)


def test_a_later_fulfilled_test_does_not_undo_an_earlier_outcome():
    """L4 takes the first test that holds, so a test after the duty's own adds nothing to
    it. (Before D19 the reader refused this; reading it as an override drops the duty.)"""
    text = SIMPLE_ACTIONS + (
        "ASSUME a IS A BOOLEAN\nASSUME b IS A BOOLEAN\n\n"
        "GIVETH A BOOLEAN\nDECIDE `o applies` IF b\n\n"
        "GIVETH A DEONTIC Party Action\n`o` MEANS\n"
        "    IF `o applies` THEN PARTY `the seller` MAY `pay` ELSE FULFILLED\n\n"
        "GIVETH A DEONTIC Party Action\n`r` MEANS\n"
        "    IF a\n    THEN PARTY `the seller` MUST `deliver`\n"
        "    ELSE IF `o applies`\n         THEN FULFILLED\n         ELSE FULFILLED\n"
    )
    r = read_l4(text)["statements"][1]
    assert r["key"] == "r.1" and "relations" not in r
    assert r["if"] == {"op": "atom", "kind": "fact", "rel": "a"}


def test_hence_naming_a_rule_starts_it_when_the_first_is_fulfilled():
    r1, r2 = read_l4(HENCE_NAMED)["statements"]
    assert "if" not in r1
    assert r2["if"] == {"op": "atom", "kind": "holds", "rel": "r1 is fulfilled"} | {
        "target": "r1",
        "outcome": "performed",
    }


@needs_checker
def test_hence_naming_a_rule_means_what_l4_means(tmp_path):
    trace = "#TRACE `r1` AT 0 WITH\n    PARTY `the seller` DOES `pay` AT 1\n"
    (value,) = results(HENCE_NAMED + "\n" + trace, tmp_path)
    r2 = read_l4(HENCE_NAMED)["statements"][1]
    assert evaluated_actions(value) == {r2["action"]["text"]}


def test_do_reads_as_the_rules_it_starts():
    hence, lest = read_l4(DO_RULE)["statements"]
    done = {"op": "atom", "kind": "fact", "rel": "the seller does pay WITHIN 5"}
    assert (hence["modality"], hence["if"]) == ("obligation", done)
    assert (lest["modality"], lest["if"]) == ("permission", {"op": "neg", "formulas": [done]})
    assert "relations" not in lest  # not doing a bare action is no breach


@needs_checker
def test_do_means_what_l4_means(tmp_path):
    traces = (
        "#TRACE `d` AT 0 WITH\n    PARTY `the seller` DOES `pay` AT 1\n"
        "#TRACE `d` AT 0 WITH\n    WAITUNTIL 6\n"
    )
    done, undone = results(DO_RULE + "\n" + traces, tmp_path)
    doc = read_l4(DO_RULE)
    atom = "the seller does pay WITHIN 5"
    assert evaluated_actions(done) == duties(doc, {atom: True})
    assert evaluated_actions(undone) == duties(doc, {atom: False})


def test_desc_and_breach_by_because_are_the_description():
    """D20: a rule's @desc lines, and a breach's party and reason, are words for people,
    so they are the statement's description and nothing else changes."""
    text = SIMPLE_ACTIONS + (
        "\n@desc The seller pays.\nGIVETH A DEONTIC Party Action\n`r` MEANS\n"
        "    PARTY `the seller`\n    MUST `pay`\n    WITHIN 3\n"
        '    LEST BREACH BY `the seller` BECAUSE "did not pay"\n'
    )
    plain = SIMPLE_ACTIONS + (
        "\nGIVETH A DEONTIC Party Action\n`r` MEANS\n"
        "    PARTY `the seller`\n    MUST `pay`\n    WITHIN 3\n"
    )
    statement = read_l4(text)["statements"][0]
    assert statement["description"] == "The seller pays.\nBreach by the seller because did not pay"
    strip = lambda doc: [{**st, "source": None, "description": None} for st in doc["statements"]]  # noqa: E731
    assert strip(read_l4(text)) == strip(read_l4(plain))


def test_breach_by_the_rules_own_party_with_no_reason_adds_nothing():
    text = SIMPLE_ACTIONS + (
        "\nGIVETH A DEONTIC Party Action\n`r` MEANS\n"
        "    PARTY `the seller`\n    MUST `pay`\n    LEST BREACH BY `the seller`\n"
    )
    assert "description" not in read_l4(text)["statements"][0]


def test_a_description_written_as_desc_reads_back_from_the_code():
    doc = small_doc(rule("s1"), rule("s2", "constitutive"))
    doc["statements"][0]["description"] = "Two lines,\nthe second one."
    doc["statements"][1]["description"] = "A constitutive rule."
    code = "\n".join(
        line for line in convert(doc, "l4").text.splitlines() if not line.startswith("-- ")
    )
    back = read_l4(code)
    assert [s.get("description") for s in back["statements"]] == [
        "Two lines,\nthe second one.",
        "A constitutive rule.",
    ]


# --- layout: the reader groups operators as L4 does ---------------------------------

LAYOUTS = [
    "a AND b OR c",
    "a OR b AND c",
    "a UNLESS b OR c",
    "\n        a\n    AND b\n    OR  c",
    "\n        a\n    AND b\n        OR c",
    "\n        a\n        AND b\n    OR c",
    "\n        NOT a\n    AND b",
    "\n    NOT a\n        AND b",
    "\n        (NOT a) AND b\n    OR c",
    "a AND (b OR c)",
    # A tab moves to the next multiple of 8, as in L4's lexer.
    "\n\t  a\n      AND b\n\tOR c",
    "\n     a\n\tAND b\n      OR c",
    "\n\tNOT a\n      AND b",
]


def _evaluate(node: dict, values: dict) -> bool:
    if node["op"] == "atom":
        return values[node["rel"]]
    results = [_evaluate(child, values) for child in node["formulas"]]
    return {"and": all, "or": any}.get(node["op"], lambda r: not r[0])(results)


def _layout_rule(layout: str) -> str:
    return (
        "GIVEN a IS A BOOLEAN, b IS A BOOLEAN, c IS A BOOLEAN\n"
        f"GIVETH A BOOLEAN\nDECIDE `f` a b c IF {layout}\n"
    )


@needs_checker
@pytest.mark.parametrize("layout", LAYOUTS)
def test_layout_is_grouped_as_l4_groups_it(layout, tmp_path):
    """The reader's tree, evaluated in Python, agrees with L4 on every input."""
    text = _layout_rule(layout)
    tree = read(text, "l4")["statements"][0]["if"]
    lines = [text]
    for a, b, c in itertools.product([True, False], repeat=3):
        args = " ".join("TRUE" if v else "FALSE" for v in (a, b, c))
        want = _evaluate(tree, {"a": a, "b": b, "c": c})
        lines.append(f"#ASSERT `f` {args} EQUALS {'TRUE' if want else 'FALSE'}")
    path = tmp_path / "layout.l4"
    path.write_text("\n".join(lines) + "\n", "utf-8")
    envelope = run_l4("run", path)
    assert envelope["ok"], "\n".join(envelope["problems"])


def test_layout_trees():
    def tree(layout: str) -> object:
        return _shape_with_names(read(_layout_rule(layout), "l4")["statements"][0]["if"])

    assert tree("a AND b OR c") == ["or", [["and", ["a", "b"]], "c"]]
    assert tree("\n        a\n    AND b\n        OR c") == ["and", ["a", ["or", ["b", "c"]]]]
    assert tree("\n    NOT a\n        AND b") == ["neg", [["and", ["a", "b"]]]]
    # The tab puts OR in column 9, right of AND in column 7, so OR binds tighter.
    assert tree("\n\t  a\n      AND b\n\tOR c") == ["and", ["a", ["or", ["b", "c"]]]]


def _shape_with_names(node: dict) -> object:
    if node["op"] == "atom":
        return node["rel"]
    return [node["op"], [_shape_with_names(c) for c in node["formulas"]]]


# --- forms read since D23, each checked against `l4 run` ---------------------------

COMPARED = """\
IMPORT prelude

DECLARE Person HAS
    age IS A NUMBER
    `is resident` IS A BOOLEAN

DECLARE Status IS ONE OF active, lapsed

GIVEN p IS A Person
      income IS A NUMBER
      status IS A Status
GIVETH A BOOLEAN
DECIDE `eligible` p income status IF
        p's `is resident`
    AND p's age AT LEAST 18
    AND income TIMES 2% LESS THAN 1000
    AND status EQUALS active
"""
COMPARED_CASES = [
    (age, resident, income, status)
    for age, resident, income, status in itertools.product(
        (17, 18), (True, False), (40000, 50000), ("active", "lapsed")
    )
]


def test_comparisons_and_fields_read_as_fact_atoms_with_their_words():
    log = ImportLog("l4")
    (statement,) = read_l4(COMPARED, log)["statements"]
    words = [atom["rel"] for atom in statement["if"]["formulas"]]
    assert words == [
        "p's `is resident`",
        "p's age AT LEAST 18",
        "income TIMES 2% LESS THAN 1000",
        "status EQUALS active",
    ]
    assert {atom["kind"] for atom in statement["if"]["formulas"]} == {"fact"}
    compared = [(e.construct, e.where, e.model) for e in log.approximated]
    assert compared == [
        ("L4 comparison", f"line {n}", ("fact", f"statements[0].if.formulas[{k}]"))
        for k, n in ((1, 15), (2, 16), (3, 17))
    ]
    assert [(e.construct, e.where) for e in log.lost] == [
        ("L4 DECLARE … HAS", "line 3"),
        ("L4 DECLARE", "line 7"),
    ]


@needs_checker
def test_comparisons_and_fields_mean_what_l4_means(tmp_path):
    (statement,) = read_l4(COMPARED, ImportLog("l4"))["statements"]
    evals = "".join(
        f"#EVAL `eligible` (Person WITH age IS {age}, `is resident` IS {str(resident).upper()})"
        f" {income} {status}\n"
        for age, resident, income, status in COMPARED_CASES
    )
    found = results(COMPARED + "\n" + evals, tmp_path)
    words = [atom["rel"] for atom in statement["if"]["formulas"]]
    for (age, resident, income, status), value in zip(COMPARED_CASES, found, strict=True):
        facts = [resident, age >= 18, income * 0.02 < 1000, status == "active"]
        want = holds(statement["if"], dict(zip(words, facts, strict=True)))
        assert value == str(want).upper(), (age, resident, income, status)


def sourceless(value: dict) -> object:
    """A statement, or a document's statements, without sources: two texts that differ
    have different digests, so their sources differ."""
    if "statements" in value:
        return [sourceless(s) for s in value["statements"]]
    return {k: v for k, v in value.items() if k != "source"}


WIDER = {
    "asyndetic AND": "a ... b .. c",
    "asyndetic layout": "\n        a\n    ... b\n    ..  c",
    "symbol AND and OR": "a && b || c",
}
LAYOUTS += list(WIDER.values())


def test_asyndetic_and_symbol_connectives_are_and_and_or():
    for layout in WIDER.values():
        tree = _shape_with_names(read(_layout_rule(layout), "l4")["statements"][0]["if"])
        assert tree == ["or", [["and", ["a", "b"]], "c"]], layout


UNICODE = """\
@lang pt
GIVEN ação IS A BOOLEAN
      prazo IS A BOOLEAN
GIVETH A BOOLEAN
DECIDE vigência ação prazo IF ação AND NOT prazo
"""


def test_names_with_letters_outside_ascii_are_read_and_lang_is_reported():
    log = ImportLog("l4")
    (statement,) = read_l4(UNICODE, log)["statements"]
    assert statement["action"]["text"] == "vigência"
    assert _shape_with_names(statement["if"]) == ["and", ["ação", ["neg", ["prazo"]]]]
    assert [(e.construct, e.where) for e in log.lost] == [("L4 @lang", "line 1")]
    english = read_l4(UNICODE.replace("@lang pt", "@lang en"))
    assert sourceless(english) == [sourceless(statement)]


@needs_checker
def test_names_with_letters_outside_ascii_mean_what_l4_means(tmp_path):
    (statement,) = read_l4(UNICODE, ImportLog("l4"))["statements"]
    evals = "".join(f"#EVAL vigência {str(a).upper()} {str(b).upper()}\n" for a, b in INPUTS)
    found = results(UNICODE + "\n" + evals, tmp_path)
    for (a, b), value in zip(INPUTS, found, strict=True):
        assert value == str(holds(statement["if"], {"ação": a, "prazo": b})).upper()


@needs_checker
def test_the_built_in_modules_change_nothing(tmp_path):
    text = "IMPORT prelude\nIMPORT daydate\n\n" + BOOLEAN_OUTCOMES
    assert sourceless(read_l4(text)) == sourceless(read_l4(BOOLEAN_OUTCOMES))
    evals = "".join(f"#EVAL `f` {str(a).upper()} {str(b).upper()}\n" for a, b in INPUTS)
    assert results(text + "\n" + evals, tmp_path) == results(
        BOOLEAN_OUTCOMES + "\n" + evals, tmp_path
    )


NESTED = ACTIONS3 + (
    "\nGIVETH A DEONTIC Party Action\n`r` MEANS\n    PARTY `the seller`\n    MUST `pay`\n"
    "    WITHIN 100\n    HENCE (PARTY `the seller`\n        MUST `deliver`\n        WITHIN 5)\n"
)


def test_a_clause_left_of_a_bracketed_party_belongs_to_it():
    """L4 gives a clause to the innermost PARTY still open; inside `HENCE (PARTY …` that
    is the bracketed one, whatever the clause's column."""
    right = NESTED.replace(
        "        MUST `deliver`\n        WITHIN 5)",
        ("                  MUST `deliver`\n                  WITHIN 5)"),
    )
    pay, deliver = read_l4(NESTED)["statements"]
    assert sourceless(read_l4(right)) == [sourceless(pay), sourceless(deliver)]
    assert pay["times"][0]["paraphrase"] == "WITHIN 100"
    assert deliver["times"][0]["paraphrase"] == "WITHIN 5"


@needs_checker
def test_a_clause_left_of_a_bracketed_party_means_what_l4_means(tmp_path):
    """The deadline that passes is deliver's: 5 after pay, not 100 after the start."""
    trace = "#TRACE `r` AT 0 WITH\n    PARTY `the seller` DOES `pay` AT 1\n    WAITUNTIL 20\n"
    (value,) = results(NESTED + "\n" + trace, tmp_path)
    assert "BREACHED" in value and "MUST deliver" in value
    assert re.search(r"which was at\s+6\b", value)


PERMISSION = ACTIONS3 + (
    "\nGIVEN `days` IS A NUMBER\nGIVETH A DEONTIC Party Action\n`m` `days` MEANS\n"
    "    PARTY `the seller`\n    MAY `cancel`\n    WITHIN `days`\n    LEST FULFILLED\n"
)


def test_lest_fulfilled_on_a_permission_is_l4s_default_and_within_may_be_an_input():
    (statement,) = read_l4(PERMISSION)["statements"]
    assert statement["modality"] == "permission" and "relations" not in statement
    assert statement["times"][0]["paraphrase"] == "WITHIN `days`"
    plain = PERMISSION.replace("    LEST FULFILLED\n", "")
    assert sourceless(read_l4(plain)) == [sourceless(statement)]
    duty = PERMISSION.replace("MAY `cancel`", "MUST `cancel`")
    with pytest.raises(L4Error, match="a duty whose breach is fulfilment"):
        read_l4(duty)


@needs_checker
def test_lest_fulfilled_on_a_permission_means_what_l4_means(tmp_path):
    traces = "#TRACE `m` 5 AT 0 WITH\n    WAITUNTIL 20\n"
    plain = PERMISSION.replace("    LEST FULFILLED\n", "")
    assert results(PERMISSION + "\n" + traces, tmp_path) == ["FULFILLED"]
    assert results(plain + "\n" + traces, tmp_path) == ["FULFILLED"]


# --- what the parser skips, and the first problem ---------------------------------


def test_test_blocks_are_skipped_whatever_their_syntax():
    text = (
        "ASSUME a IS A BOOLEAN\nGIVETH A BOOLEAN\nDECIDE `f` IF a\n\n"
        "#EVAL [1, 2] ^ x's `y` %\n#ASSERT `f`\n"
    )
    log = ImportLog("l4")
    assert len(read_l4(text, log)["statements"]) == 1
    assert [(e.construct, e.where) for e in log.lost] == [
        ("L4 #EVAL", "line 5"),
        ("L4 #ASSERT", "line 6"),
    ]


def test_the_first_problem_in_the_file_is_reported():
    text = "IMPORT `coa-core`\n\nASSUME a IS A BOOLEAN\n`f` MEANS a\n`g` ^     ^\n"
    with pytest.raises(L4Error, match=r"^L4 line 1: the file imports the module `coa-core`"):
        read_l4(text)


def test_in_strict_mode_a_refusal_comes_before_a_loss():
    text = "#EVAL TRUE\nASSUME a IS A NUMBER\nGIVETH A BOOLEAN\nDECIDE `f` IF a\n"
    with pytest.raises(L4Error, match="a is a NUMBER"):
        read_l4(text)


L4_REJECTS["#ASSERT REFUSED with a BREACH BECAUSE outside brackets"] = (
    '#ASSERT REFUSED IF TRUE THEN REFUSE "wrong" ELSE BREACH BECAUSE "right"\n',
    "a BECAUSE after BREACH and outside brackets",
)


# --- what the reader cannot carry is logged (DECISIONS D21, D23) -------------------

LOGGED = (
    SIMPLE_ACTIONS
    + """\
DECLARE Colour IS ONE OF red, green

@ref url https://example.org/act
@ref Section 9
@desc judgement
ASSUME a IS A BOOLEAN
@nlg the a
ASSUME `unused` IS A BOOLEAN

@ref url https://example.org/other
@ref Section 1
@ref Section 2
@export
GIVETH A BOOLEAN
DECIDE `f` @nlg first wording
           @nlg:en second wording
  IF a

@nlg a wording a duty has no use for
GIVETH A DEONTIC Party Action
`r` MEANS
    IF `f` THEN PARTY `the seller` MUST `pay` ELSE REFUSE "nothing is said then"

GIVEN b IS A BOOLEAN @ref Section 7
GIVETH A BOOLEAN
DECIDE `g` b IF b
"""
)


def test_what_the_code_holds_and_the_model_cannot_is_logged_with_its_place():
    log = ImportLog("l4")
    doc = read_l4(LOGGED, log)
    f, r, g = doc["statements"]
    assert f["action"]["text"] == "second wording" and f["source"]["ref_id"] == "Section 2"
    assert doc["primary_source"]["same_as"] == "https://example.org/act"
    assert log.approximated == []
    found = [(e.construct, e.where, e.model) for e in log.lost]
    assert found == [
        ("L4 DECLARE", "line 3", None),
        ("L4 @nlg", "line 9", None),
        ("L4 ASSUME", "line 10", None),
        ("L4 @ref url", "line 12", None),
        ("L4 @ref", "line 13", ("association", "statements[0].source")),
        ("L4 @export", "line 15", None),
        ("L4 @nlg", "line 17", ("action", "statements[0].action.text")),
        ("L4 @nlg", "line 21", None),
        ("L4 REFUSE", "line 24", None),
        ("L4 @ref", "line 26", None),
    ]
    assert g["if"]["rel"] == "b"


WORDED_PARTY = (
    SIMPLE_ACTIONS.replace("`the seller`\n", "`the seller`\n    @nlg:pt o vendedor\n", 1)
    + "\nGIVETH A DEONTIC Party Action\n`r` MEANS PARTY `the seller` MUST `pay`\n"
)


@needs_checker
def test_what_the_reader_logs_is_valid_l4(tmp_path):
    for text in (LOGGED, COMPARED, UNICODE, NESTED, PERMISSION, WORDED_PARTY):
        path = tmp_path / "logged.l4"
        path.write_text(text, "utf-8")
        envelope = run_l4("check", path)
        assert envelope["ok"], "\n".join(envelope["problems"])


def test_a_wording_on_a_party_is_logged():
    log = ImportLog("l4")
    read_l4(WORDED_PARTY, log)
    assert [(e.construct, e.where) for e in log.lost] == [("L4 @nlg", "line 2")]
