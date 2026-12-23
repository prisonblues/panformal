"""L4 split over several files: a file read with the modules it imports (DECISIONS D34).

The oracle for the merge is the reader itself: a file cut in two must read as the file
did whole. L4's own checker is the oracle for which imports are refused.
"""

import json
import re
import shutil

import pytest
from conftest import ROOT, fixture_names
from helpers import check_expected, load_reading
from test_l4 import needs_checker, run_l4
from test_l4_reader import import_entries

from panformal import (
    MemoryCache,
    convert,
    convert_many,
    load_modules,
    model,
    read,
    read_with_imports,
    validate,
)
from panformal.cli import main
from panformal.formats.l4_read import read as read_l4
from panformal.formats.l4_syntax import L4Error
from panformal.report import ImportLog

EXAMPLES = ROOT / "tests" / "l4-examples"
LOANS = EXAMPLES / "modules" / "loans.l4"
# Files the reader reads, and their folders.
CUTS = {
    "delivery-obligation": EXAMPLES,
    "sale-contract": EXAMPLES,
    "wedding-vows-example": EXAMPLES,
    "encoding-legislation-example": EXAMPLES,
    "psa-1999-s39": EXAMPLES / "stress",
    "coa30-regulative": EXAMPLES / "stress",
    "snap5-s2025-duties": EXAMPLES / "stress",
}

RULE = "GIVETH A BOOLEAN\nDECIDE `{}` IF `{}`\n"
FACT = "ASSUME `{}` IS A BOOLEAN\n"


def reading(text: str, modules: dict[str, str] | None = None) -> tuple[dict, ImportLog]:
    log = ImportLog("l4")
    doc = read_l4(text, log, modules)
    assert validate(doc) == []
    return doc, log


def refusal(text: str, modules: dict[str, str]) -> str:
    with pytest.raises(L4Error) as caught:
        read_l4(text, ImportLog("l4"), modules)
    return str(caught.value)


def without_sources(doc: dict) -> dict:
    """The model without the IRI of its sources, which differ when each file has its own."""

    def strip(value):
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items() if k not in ("system_source", "same_as")}
        return [strip(v) for v in value] if isinstance(value, list) else value

    out = strip(doc)
    out["statements"] = sorted(out["statements"], key=lambda s: s["key"])
    out["roles"] = sorted(out.get("roles", []), key=lambda r: r["key"])
    return out


def cut(text: str) -> tuple[str, str]:
    """The declarations a text starts with (types and inputs), and its rules."""
    first_rule = re.search(r"^(GIVEN|GIVETH|DECIDE|`)", text, re.M)
    assert first_rule, "the example has no rule"
    head = text[: first_rule.start()]
    # Annotations just before a rule are the rule's.
    notes = re.search(r"(?:^(?:@|--|§).*\n|^\s*\n)*\Z", head, re.M)
    at = notes.start() if notes else len(head)
    return text[:at], text[at:]


# The example: three files, one of them imported twice.


def test_a_file_reads_with_its_modules(update):
    text = LOANS.read_text("utf-8")
    modules = load_modules(text, "l4", LOANS.parent)
    assert sorted(modules) == ["library-definitions", "library-people"]
    doc, log = reading(text, modules)
    folder = LOANS.parent
    check_expected(folder / "loans.model.json", model.dump(doc), update)
    check_expected(folder / "loans.imports.json", model.dump(import_entries(log)), update)


def test_each_statement_and_input_keeps_the_source_of_its_own_file():
    text = LOANS.read_text("utf-8")
    doc, _ = reading(text, load_modules(text, "l4", LOANS.parent))
    base = "https://example.org/library/"
    assert doc["primary_source"]["same_as"] == f"{base}loans"
    sources = {s["key"]: s["source"]["system_source"] for s in doc["statements"]}
    assert sources == {
        "rule_1": f"{base}loans",
        "rule_2": f"{base}loans",
        "the_book_is_overdue": f"{base}definitions",
    }
    assert f'"system_source": "{base}definitions",\n' in json.dumps(doc, indent=1)


def test_a_module_with_no_url_is_named_by_its_own_digest():
    fact, rule = FACT.format("a"), RULE.format("b", "a")
    doc, _ = reading("IMPORT m\n" + RULE.format("c", "b"), {"m": fact + rule})
    alone, _ = reading(fact + rule)
    by_key = {s["key"]: s["source"]["system_source"] for s in doc["statements"]}
    assert by_key["b"] == alone["primary_source"]["same_as"]
    assert by_key["c"] == doc["primary_source"]["same_as"] != by_key["b"]


@needs_checker
def test_the_example_is_l4_that_l4_accepts():
    envelope = run_l4("check", LOANS)
    assert envelope["ok"] and envelope["problems"] == []


def test_the_example_converts_to_every_target_with_no_critical_failure():
    text = LOANS.read_text("utf-8")
    got = read_with_imports(text, "l4", modules=load_modules(text, "l4", LOANS.parent))
    for target in ("legalruleml", "legalruleml-compact", "json", "l4", "lean", "catala", "scasp"):
        result = convert(got.doc, target, imports=got.imports, source_format="l4")
        assert not result.report.critical, target


# A file cut in two reads as it did whole.


@pytest.mark.parametrize("name", CUTS)
def test_a_file_cut_in_two_reads_as_it_did_whole(name):
    text = (CUTS[name] / f"{name}.l4").read_text("utf-8")
    types, rules = cut(text)
    whole, whole_log = reading(text)
    split, split_log = reading("IMPORT types\n" + rules, {"types": types})
    assert whole["statements"]
    assert without_sources(split) == without_sources(whole)
    found = [sorted((e.construct, e.detail) for e in x.lost) for x in (whole_log, split_log)]
    assert found[0] == found[1]
    found = [
        sorted((e.construct, e.detail) for e in x.approximated) for x in (whole_log, split_log)
    ]
    assert found[0] == found[1]


@needs_checker
@pytest.mark.parametrize("name", CUTS)
def test_the_cut_files_are_l4_that_l4_accepts(name, tmp_path):
    types, rules = cut((CUTS[name] / f"{name}.l4").read_text("utf-8"))
    (tmp_path / "types.l4").write_text(types, "utf-8")
    path = tmp_path / "rules.l4"
    path.write_text("IMPORT types\n" + rules, "utf-8")
    envelope = run_l4("check", path)
    assert envelope["ok"], "\n".join(envelope["problems"])


# Where an entry or a refusal is.


def test_log_entries_name_the_line_in_their_own_file():
    fact = "\n\n" + FACT.format("never read")
    _, log = reading("IMPORT m\n" + FACT.format("nor this"), {"m": fact})
    assert [e.where for e in log.lost] == ["line 2", "line 3 of module `m`"]


def test_an_entry_still_names_its_place_in_the_model():
    text = LOANS.read_text("utf-8")
    _, log = reading(text, load_modules(text, "l4", LOANS.parent))
    (entry,) = log.approximated
    assert entry.where == "line 11" and entry.model[1].startswith("statements[0].if")


@pytest.mark.parametrize(
    ("module", "message"),
    [
        ("\nDECLARE T IS ONE OF\n  LIST\n", "L4 line 3 of module `m`: "),
        ("ASSUME x IS A BOOLEAN\nASSUME x IS A BOOLEAN\n", "L4 line 2 of module `m`: x is defined"),
        ("\n\nGIVETH A BOOLEAN", "L4 line 3 of module `m`: the file ends in the middle"),
        ("{- never closed", "L4 line 1 of module `m`: a {- comment is never closed"),
    ],
)
def test_a_refusal_in_a_module_names_the_module_and_its_line(module, message):
    assert refusal("IMPORT m\n", {"m": module}).startswith(message)


def test_a_missing_module_is_refused_by_name_where_it_is_imported():
    assert refusal("\nIMPORT `my rules`\n", {}) == (
        "L4 line 2: the file imports the module `my rules`, which is not here: put "
        "my rules.l4 beside the file, or give its text as one of the modules"
    )
    message = refusal("IMPORT m\n", {"m": "IMPORT n\n"})
    assert message.startswith("L4 line 1 of module `m`: the file imports the module `n`")


# What L4 refuses, the reader refuses: rings, clashes and names not imported.

REFUSED = {
    "ring of two": (
        "IMPORT m\n",
        {"m": "IMPORT n\n", "n": "\nIMPORT m\n"},
        "L4 line 2 of module `n`: these files import each other in a ring: `m` -> `n` -> `m`",
    ),
    "ring of one": (
        "IMPORT m\n",
        {"m": "IMPORT m\n"},
        "L4 line 1 of module `m`: these files import each other in a ring: `m` -> `m`",
    ),
    "rule defined in two files": (
        "IMPORT m\nIMPORT n\n" + RULE.format("top", "r"),
        {"m": FACT.format("a") + RULE.format("r", "a"), "n": FACT.format("r")},
        "L4 line 1 of module `n`: r is defined twice: also at line 2 of module `m`",
    ),
    "type declared in two files": (
        "IMPORT m\nDECLARE Person IS ONE OF\n  a\n\nDECLARE Act IS ONE OF\n  go\n\n"
        "GIVETH A DEONTIC Person Act\nr MEANS PARTY a MUST go\n",
        {"m": "DECLARE Person IS ONE OF\n  a\n"},
        "L4 line 1 of module `m`: Person is defined twice: also at line 2",
    ),
    "input of a file not imported": (
        "IMPORT m\nIMPORT n\n",
        {"m": RULE.format("r", "a"), "n": FACT.format("a")},
        "L4 line 2 of module `m`: a is declared at line 1 of module `n`, which is not "
        "imported here",
    ),
    "rule of the file that imports it": (
        "IMPORT m\n" + FACT.format("a") + RULE.format("r", "a"),
        {"m": RULE.format("s", "r")},
        "L4 line 2 of module `m`: r is declared at line 3, which is not imported here",
    ),
    "party of a file not imported": (
        "IMPORT m\nIMPORT n\n",
        {
            "m": "DECLARE Act IS ONE OF\n  go\n\nGIVETH A DEONTIC Person Act\n"
            "r MEANS PARTY a MUST go\n",
            "n": "DECLARE Person IS ONE OF\n  a\n",
        },
        "L4 line 5 of module `m`: a is declared at line 1 of module `n`, which is not "
        "imported here",
    ),
    "record of a file not imported": (
        "IMPORT m\nIMPORT n\n",
        {
            "m": "GIVEN p IS A Person\nGIVETH A BOOLEAN\nDECIDE r p IF p's ok\n",
            "n": "DECLARE Person HAS\n  ok IS A BOOLEAN\n",
        },
        "L4 line 3 of module `m`: the record type Person is declared at line 1 of module `n`, "
        "which is not imported here",
    ),
    "HENCE to a rule not imported": (
        "IMPORT m\nIMPORT n\n",
        {
            "t": "DECLARE Person IS ONE OF\n  a\n\nDECLARE Act IS ONE OF\n  go\n",
            "m": "IMPORT t\nGIVETH A DEONTIC Person Act\nr MEANS PARTY a MUST go HENCE s\n",
            "n": "IMPORT t\nGIVETH A DEONTIC Person Act\ns MEANS PARTY a MUST go\n",
        },
        "L4 line 3 of module `m`: s is declared at line 2 of module `n`, which is not "
        "imported here",
    ),
    "LEST to a rule not imported": (
        "IMPORT m\nIMPORT n\n",
        {
            "t": "DECLARE Person IS ONE OF\n  a\n\nDECLARE Act IS ONE OF\n  go\n",
            "m": "IMPORT t\nGIVETH A DEONTIC Person Act\nr MEANS PARTY a MUST go WITHIN 3 LEST s\n",
            "n": "IMPORT t\nGIVETH A DEONTIC Person Act\ns MEANS PARTY a MUST go\n",
        },
        "L4 line 3 of module `m`: s is declared at line 2 of module `n`, which is not "
        "imported here",
    ),
}


@pytest.mark.parametrize("name", REFUSED)
def test_what_the_files_may_not_say_to_each_other_is_refused(name):
    text, modules, message = REFUSED[name]
    assert refusal(text, modules) == message


@needs_checker
@pytest.mark.parametrize("name", REFUSED)
def test_l4_refuses_it_too(name, tmp_path):
    """Each refused set of files has a file that L4 rejects as well, so these are not
    limits of the subset."""
    text, modules, _ = REFUSED[name]
    files = {"main": text, **modules}
    for module, body in files.items():
        (tmp_path / f"{module}.l4").write_text(body, "utf-8")
    assert not all(run_l4("check", tmp_path / f"{module}.l4")["ok"] for module in files)


def test_a_name_reached_through_another_module_is_seen():
    """As in L4, checked by the next test: an import brings in what it imports too."""
    modules = {"m": "IMPORT n\n" + RULE.format("r", "a"), "n": FACT.format("a")}
    doc, _ = reading("IMPORT m\nGIVETH A BOOLEAN\nDECIDE top IF r AND a\n", modules)
    top = next(s for s in doc["statements"] if s["key"] == "top")
    assert [f["rel"] for f in top["if"]["formulas"]] == ["r", "a"]


@needs_checker
def test_l4_sees_a_name_reached_through_another_module(tmp_path):
    (tmp_path / "n.l4").write_text(FACT.format("a"), "utf-8")
    (tmp_path / "m.l4").write_text("IMPORT n\n" + RULE.format("r", "a"), "utf-8")
    top = tmp_path / "main.l4"
    top.write_text("IMPORT m\nGIVETH A BOOLEAN\nDECIDE top IF r AND a\n", "utf-8")
    assert run_l4("check", top)["ok"]


def test_a_module_reached_twice_is_read_once():
    shared = FACT.format("a") + RULE.format("r", "a")
    modules = {"m": "IMPORT s\n", "n": "IMPORT s\n", "s": shared}
    doc, _ = reading("IMPORT m\nIMPORT n\n" + RULE.format("top", "r"), modules)
    assert [s["key"] for s in doc["statements"]] == ["top", "r"]


def test_a_local_name_may_be_the_same_as_one_in_a_file_not_imported():
    modules = {
        "m": "GIVEN a IS A BOOLEAN\nGIVETH A BOOLEAN\nDECIDE r a IF a\n",
        "n": "DECLARE T IS ONE OF\n  a\n",
    }
    doc, _ = reading("IMPORT m\nIMPORT n\n", modules)
    assert [s["key"] for s in doc["statements"]] == ["r"]


def test_a_long_chain_of_imports_is_read():
    modules = {f"m{n}": f"IMPORT m{n + 1}\n" for n in range(3000)}
    modules["m3000"] = FACT.format("a")
    doc, _ = reading("IMPORT m0\n" + RULE.format("r", "a"), modules)
    assert len(doc["statements"]) == 1


# The built-in modules.


def test_the_built_in_modules_need_no_file():
    doc, _ = reading("IMPORT prelude\nIMPORT daydate\n" + FACT.format("a") + RULE.format("r", "a"))
    assert len(doc["statements"]) == 1


def test_a_file_named_after_a_built_in_module_takes_its_place(tmp_path):
    (tmp_path / "prelude.l4").write_text(FACT.format("a"), "utf-8")
    text = "IMPORT prelude\n" + RULE.format("r", "a")
    doc, _ = reading(text, load_modules(text, "l4", tmp_path))
    assert doc["statements"][0]["if"]["rel"] == "a"
    assert "a is not a BOOLEAN input" in refusal(text, {})


@needs_checker
def test_l4_lets_a_file_take_the_place_of_a_built_in_module(tmp_path):
    (tmp_path / "prelude.l4").write_text(FACT.format("a"), "utf-8")
    path = tmp_path / "main.l4"
    path.write_text("IMPORT prelude\n" + RULE.format("r", "a"), "utf-8")
    assert run_l4("check", path)["ok"]


# A module that panformal wrote.


def test_a_module_that_carries_its_model_in_comments_is_refused_not_half_read():
    written = convert(load_reading(fixture_names()[0]), "l4").text
    message = refusal("IMPORT m\n", {"m": written})
    assert "of module `m`: panformal wrote this module" in message
    code = "".join(
        line for line in written.splitlines(True) if not line.startswith("-- panformal-model:")
    )
    doc, _ = reading("IMPORT m\n", {"m": code})
    assert doc["statements"]


def test_a_file_that_carries_its_own_model_still_reads_back_exactly():
    doc = load_reading(fixture_names()[0])
    written = convert(doc, "l4").text
    back, _ = reading(written, {"unused": FACT.format("a")})
    assert model.canonical(back) == model.canonical(doc)


# Finding the files.


def test_modules_are_found_beside_the_file_and_nowhere_else(tmp_path):
    inner = tmp_path / "inner"
    inner.mkdir()
    (tmp_path / "outside.l4").write_text(FACT.format("a"), "utf-8")
    (inner / "beside.l4").write_text(FACT.format("b"), "utf-8")
    (inner / "folder.l4").mkdir()
    outside = str(tmp_path / "outside")
    names = ["beside", "../outside", outside, "folder", "absent", "..", "", "a\0b"]
    text = "".join(f"IMPORT `{n}`\n" for n in names if n)
    assert load_modules(text, "l4", inner) == {"beside": FACT.format("b")}


def test_a_host_can_give_modules_from_anywhere():
    asked = []

    def load(name: str) -> str | None:
        asked.append(name)
        return {"m": "IMPORT n\nIMPORT m\n", "n": "IMPORT gone\n"}.get(name)

    assert sorted(load_modules("IMPORT m\nIMPORT n\n", "l4", load)) == ["m", "n"]
    assert sorted(asked) == ["gone", "m", "n"], "each module is asked for once"


def test_an_import_in_a_comment_or_a_string_is_no_import():
    text = '-- IMPORT a\n{- \nIMPORT b\n-}\n#EVAL "IMPORT c"\n  IMPORT d\n'
    assert load_modules(text, "l4", lambda name: "") == {}


def test_a_module_that_is_not_utf8_says_which_file(tmp_path):
    (tmp_path / "m.l4").write_bytes(b"-- \xff\n")
    with pytest.raises(ValueError, match=r"the module .*m\.l4 is not UTF-8 text"):
        load_modules("IMPORT m\n", "l4", tmp_path)


def test_a_format_without_modules_gives_none_and_takes_none():
    assert load_modules("IMPORT m\n", "json", lambda name: "x") == {}
    with pytest.raises(ValueError, match="has no modules"):
        read_with_imports("{}", "json", modules={"m": "x"})


# The library, the cache, the batch and the command line.


def test_read_takes_modules_and_stays_strict():
    fact, rule = FACT.format("a"), "IMPORT m\n" + RULE.format("r", "a")
    assert read(rule, "l4", modules={"m": fact})["statements"][0]["key"] == "r"
    with pytest.raises(ValueError, match="strict mode") as caught:
        read(rule, "l4", modules={"m": fact + FACT.format("unused")})
    assert "line 2 of module `m`" in str(caught.value.issues[0])


def test_a_cached_reading_is_keyed_on_its_modules():
    store = MemoryCache()
    text = "IMPORT m\n" + RULE.format("r", "a")

    def got(modules):
        return read_with_imports(text, "l4", modules=modules, cache=store)

    plain, judged = {"m": FACT.format("a")}, {"m": "@desc judgement\n" + FACT.format("a")}
    assert got(plain).cached is False
    assert got(plain).cached is True
    changed = got(judged)
    assert changed.cached is False
    assert changed.doc["statements"][0]["if"]["kind"] == "judgement"
    assert got(judged).cached is True
    assert got(plain).doc["statements"][0]["if"]["kind"] == "fact"
    with pytest.raises(L4Error):
        got({})


@pytest.mark.parametrize("workers", [1, 2])
def test_a_batch_reads_each_item_with_its_own_modules(workers):
    text = "IMPORT m\n" + RULE.format("r", "a")
    judged = "@desc judgement\n" + FACT.format("a")
    items = [(text, "l4", {"m": FACT.format("a")}), (text, "l4", {"m": judged}), (text, "l4")]
    fact, judgement, missing = convert_many(items, ["json"], workers=workers).items
    assert '"kind": "fact"' in fact.conversions["json"].text
    assert '"kind": "judgement"' in judgement.conversions["json"].text
    assert "imports the module `m`" in missing.error


def test_cli_reads_modules_from_the_files_own_folder(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)  # not the folder of the file
    out = tmp_path / "out.json"
    assert main([str(LOANS), "-t", "json", "-o", str(out)]) == 3  # its #ASSERT is lost
    assert "the_book_is_overdue" in out.read_text("utf-8")
    assert main(["validate", str(LOANS)]) == 0
    assert "of module `library-definitions`" in capsys.readouterr().err


def test_cli_refuses_a_missing_module_and_standard_input(tmp_path, capsys, monkeypatch):
    alone = tmp_path / "loans.l4"
    shutil.copy(LOANS, alone)
    assert main([str(alone), "-t", "json"]) == 1
    assert "`library-people`, which is not here" in capsys.readouterr().err
    monkeypatch.chdir(LOANS.parent)
    with LOANS.open(encoding="utf-8") as text:
        monkeypatch.setattr("sys.stdin", text)
        assert main(["-", "-f", "l4", "-t", "json"]) == 1
    assert "which is not here" in capsys.readouterr().err


def test_cli_batch_reads_a_folder_of_modules(tmp_path):
    report = tmp_path / "report.jsonl"
    pattern = str(tmp_path / "{name}{ext}")
    args = ["batch", str(LOANS.parent), "-t", "json", "-o", pattern, "--report", str(report)]
    main([*args, "--workers", "1"])
    lines = [json.loads(line) for line in report.read_text("utf-8").splitlines()]
    done = {line["input"].rsplit("/", 1)[-1]: line for line in lines[:-1]}
    assert "error" not in done["loans.l4"] and "error" not in done["library-definitions.l4"]


def test_the_check_at_reading_covers_a_reading_made_from_several_files():
    text = LOANS.read_text("utf-8")
    got = read_with_imports(text, "l4", modules=load_modules(text, "l4", LOANS.parent))
    assert got.imports.check == {"done": True, "result": "not exact"}
    assert got.imports.critical == []
