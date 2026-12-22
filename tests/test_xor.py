"""Exclusive disjunction (`xor`) across Panformal's IR, writers, readers and native renderer."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from panformal import convert, validate, vocab
from panformal.formats import catala, l4, lean, legalruleml, panjson, scasp
from panformal.formats.legalruleml._check import check as check_profile

SOURCE = "http://example.org/act/xor-test"
ALL_TARGETS = (
    "json",
    "legalruleml",
    "legalruleml-compact",
    "lean",
    "catala",
    "l4",
    "scasp",
)


def prov(quote: str, ref_id: str = "Section 1") -> dict:
    return {"system_source": SOURCE, "ref_id": ref_id, "quote": quote}


def atom(rel: str, kind: str = "fact", *, with_source: bool = True, **extra) -> dict:
    node = {"op": "atom", "kind": kind, "rel": rel, **extra}
    if with_source:
        node["source"] = prov(rel)
    return node


def xor_doc() -> dict:
    """A document exercising binary, ternary, singleton, nested, negated and requirements xor."""
    a = atom("the owner is liable")
    b = atom("the master is liable")
    c = atom("the charterer is liable")
    j = atom("the choice is reasonable", kind="judgement")
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE, "title": "Maritime Liability Example"},
        "roles": [{"key": "operator", "label": "ship operator"}],
        "statements": [
            {
                "key": "s-binary",
                "modality": "obligation",
                "bearer": "operator",
                "action": {"text": "answer for the discharge", "source": prov("answer")},
                "if": {"op": "xor", "formulas": [a, b]},
                "closed": True,
                "source": prov("Either the owner or the master, but not both, shall answer."),
            },
            {
                "key": "s-ternary",
                "modality": None,
                "bearer": None,
                "action": {"text": "single responsible party"},
                "if": {"op": "xor", "formulas": [a, b, c]},
                "closed": True,
                "source": prov("Exactly one of owner, master or charterer."),
            },
            {
                "key": "s-nested",
                "modality": None,
                "bearer": None,
                "action": {"text": "nested exclusive condition"},
                "if": {
                    "op": "and",
                    "formulas": [
                        {"op": "xor", "formulas": [a, {"op": "xor", "formulas": [b, c]}]},
                        {"op": "neg", "formulas": [{"op": "xor", "formulas": [a, j]}]},
                    ],
                },
                "closed": True,
                "source": prov("Nested xor."),
            },
            {
                "key": "s-open-neg-xor",
                "modality": None,
                "bearer": None,
                "action": {"text": "open negated xor"},
                "if": {"op": "neg", "formulas": [{"op": "xor", "formulas": [a, b]}]},
                "source": prov("Open negated xor."),
            },
            {
                "key": "s-singleton",
                "modality": None,
                "bearer": None,
                "action": {"text": "singleton xor"},
                "if": {"op": "xor", "formulas": [a]},
                "closed": True,
                "source": prov("Singleton xor."),
            },
            {
                "key": "s-const-req",
                "modality": None,
                "bearer": None,
                "action": {"text": "constitutive xor requirement"},
                "requirements": {"op": "xor", "formulas": [a, j]},
                "source": prov("Constitutive requirement with xor and judgement."),
            },
        ],
    }


def test_xor_schema_accepts_valid_and_rejects_empty():
    doc = xor_doc()
    assert [i for i in validate(doc) if i.level == "error"] == []

    bad = xor_doc()
    bad["statements"][0]["if"] = {"op": "xor", "formulas": []}
    errors = [i for i in validate(bad) if i.level == "error"]
    assert errors


@pytest.mark.parametrize("target", ALL_TARGETS)
def test_xor_round_trip_and_verification(target):
    doc = xor_doc()
    result = convert(doc, target, verify=True)
    assert result.report.critical == []
    assert result.report.stages["verify"] == {"done": True, "result": "ok", "read_back_entries": 0}
    if target != "l4":
        assert result.report.ledger["constructs"]["rule.if"] == {
            "carried": 5,
            "approximated": 0,
            "lost": 0,
        }
    assert result.text

    # Lossless formats must verify with exit code 0.
    if target in ("json", "legalruleml", "legalruleml-compact", "lean"):
        assert result.report.exit_code() == 0


def test_legalruleml_xor_encoding_and_conformance():
    doc = xor_doc()
    for fmt in ("legalruleml", "legalruleml-compact"):
        text = convert(doc, fmt).text
        assert f'style="{vocab.EXCLUSIVE_OR}"' in text
        # Must pass OASIS XSD (C1) and all profile rules (C2-C26).
        assert check_profile(text) == []

    # Check exact binary lowering shape: Or(a, b) + 1 Neg(And(a, b)), no duplicate associations.
    single_doc = {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE},
        "roles": [{"key": "operator", "label": "ship operator"}],
        "statements": [xor_doc()["statements"][0]],
    }
    normal = convert(single_doc, "legalruleml").text
    # stmt + action + atom a + atom b (no duplicate associations on exclusion pairs)
    assert normal.count("<lrml:Association>") == 4
    assert "cn-c.atleast-s-binary" in normal
    assert "cn-c.ex-0-1-s-binary" in normal
    assert "cn-c.pair-0-1-s-binary" in normal

    # Malformed pf:exclusiveOr must fail C14.
    broken = normal.replace("ruleml:Or", "ruleml:And", 2)
    issues = check_profile(broken)
    assert any("C14" in i.message for i in issues)


def test_catala_emits_one_of_only_when_xor_present():
    with_xor = convert(xor_doc(), "catala").text
    assert "declaration one_of content Answer" in with_xor
    assert "one_of of [" in with_xor

    plain = {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE},
        "statements": [
            {
                "key": "s1",
                "modality": None,
                "bearer": None,
                "action": {"text": "plain"},
                "if": {"op": "or", "formulas": [atom("x"), atom("y")]},
                "source": prov("x or y"),
            }
        ],
    }
    without_xor = convert(plain, "catala").text
    assert "declaration one_of" not in without_xor


def test_catala_reader_parses_native_boolean_xor():
    src = """\
# Native xor test

```catala
declaration scope S:
  input a condition
  input b condition
  output r condition

scope S:
  rule r under condition a xor b consequence fulfilled
```
"""
    from panformal.report import ImportLog

    doc = catala.read(src, ImportLog("catala", strict=False))
    assert doc["statements"][0]["if"]["op"] == "xor"
    assert len(doc["statements"][0]["if"]["formulas"]) == 2


def test_l4_xor_lowering_syntax():
    single = {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE},
        "roles": [{"key": "operator", "label": "ship operator"}],
        "statements": [xor_doc()["statements"][0]],
    }
    text = convert(single, "l4").text
    expected = (
        "((`the owner is liable` OR `the master is liable`) "
        "AND (NOT (`the owner is liable` AND `the master is liable`)))"
    )
    assert expected in text


def test_scasp_xor_clauses_and_readback():
    doc = xor_doc()
    text = convert(doc, "scasp").text
    assert "one_member(met('s-singleton'), xor)." in text
    assert "fact(the_owner_is_liable), -fact(the_master_is_liable)" in text
    assert "-fact(the_owner_is_liable), fact(the_master_is_liable)" in text
    assert "-fact(the_owner_is_liable), -fact(the_master_is_liable)" in text
    assert "fact(the_owner_is_liable), fact(the_master_is_liable)" in text

    from panformal.report import ImportLog

    read_back = scasp.read(text, ImportLog("scasp", strict=False))
    by_key = {s["key"]: s for s in read_back["statements"]}
    assert by_key["s-binary"]["if"]["op"] == "xor"
    assert by_key["s-ternary"]["if"]["op"] == "xor"
    assert len(by_key["s-ternary"]["if"]["formulas"]) == 3
    assert by_key["s-open-neg-xor"]["if"]["op"] == "neg"
    assert by_key["s-open-neg-xor"]["if"]["formulas"][0]["op"] == "xor"
    assert by_key["s-singleton"]["if"]["op"] == "xor"
    assert len(by_key["s-singleton"]["if"]["formulas"]) == 1


def test_lean_xor_syntax_and_readback():
    doc = xor_doc()
    text = convert(doc, "lean").text
    assert ".xor [" in text

    from panformal.report import ImportLog

    read_back = lean.read(text, ImportLog("lean", strict=False))
    by_key = {s["key"]: s for s in read_back["statements"]}
    assert by_key["s-binary"]["if"]["op"] == "xor"
    assert by_key["s-ternary"]["if"]["op"] == "xor"


def test_rust_and_python_writers_are_byte_identical_for_xor():
    lib = Path(__file__).resolve().parents[1] / "target" / "release" / "libpanformal.so"
    if not lib.exists():
        pytest.skip("release libpanformal.so not built")
    doc = xor_doc()
    writers = {
        "json": panjson.write,
        "legalruleml": legalruleml.write_normalized,
        "legalruleml-compact": legalruleml.write_compact,
        "lean": lean.write,
        "catala": catala.write,
        "l4": l4.write,
        "scasp": scasp.write,
    }
    py_env = dict(os.environ, PANFORMAL_NATIVE="0")
    rs_env = dict(os.environ, PANFORMAL_NATIVE=str(lib))

    script = (
        "import json, sys\n"
        "from panformal import convert\n"
        "doc = json.loads(sys.stdin.read())\n"
        "out = {}\n"
        f"for t in {list(writers)!r}:\n"
        "    r = convert(doc, t, verify=True)\n"
        "    out[t] = {'text': r.text, 'fragments': r.fragments, 'critical': r.report.critical}\n"
        "print(json.dumps(out))\n"
    )

    import json as _json

    payload = _json.dumps(doc)
    py_out = _json.loads(
        subprocess.check_output(
            ["uv", "run", "python", "-c", script], input=payload, text=True, env=py_env
        )
    )
    rs_out = _json.loads(
        subprocess.check_output(
            ["uv", "run", "python", "-c", script], input=payload, text=True, env=rs_env
        )
    )
    for target in writers:
        assert rs_out[target]["critical"] == [], target
        assert py_out[target]["critical"] == [], target
        assert rs_out[target]["text"] == py_out[target]["text"], f"text mismatch for {target}"
        assert rs_out[target]["fragments"] == py_out[target]["fragments"], (
            f"fragment mismatch for {target}"
        )
