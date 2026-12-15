"""The Lean 4 writer: identifiers, string escaping, and every output compiling."""

import re
import shutil
import subprocess

import pytest
from conftest import ROOT, fixture_names
from helpers import load_reading

from panformal import convert, validate
from panformal.formats.lean import (
    KERNEL_NAMES,
    Names,
    comment_text,
    lean_string,
    namespace_for,
    sanitise,
)

LEAN_DIR = ROOT / "lean"
SOURCE = "http://www.legislation.gov.uk/ukpga/2099/1"


def _source(quote: str) -> dict:
    return {"system_source": SOURCE, "ref_id": "section 1", "quote": quote}


def _awkward_times() -> list[dict]:
    return [
        {"kind": kind, "paraphrase": f"{kind} text", "duration": None, "comment": "none stated"}
        for kind in ("standard", "period", "recurring")
    ] + [
        {
            "kind": "deadline",
            "paraphrase": "within 2.5 working days",
            "duration": {"numeric_duration": 2.5, "unit_type": "working_day"},
            "comparator": "<",
            "has_beginning": 'the "trigger" event',
            "conforms_to": "uk-interpretation-act-1978",
            "qualifier": "where practicable",
        },
        {
            "kind": "from_date",
            "paraphrase": "from 1 April",
            "duration": None,
            "comment": "a date",
            "date": "2099-04-01",
        },
        {
            "kind": "until",
            "paraphrase": "until 1e3 days",
            "duration": {"numeric_duration": 1000.0, "unit_type": "day"},
            "conforms_to": "eu-1182-71",
        },
    ]


def _awkward_statement() -> dict:
    return {
        "key": "a-b",
        "description": "Line one.\nLine two with -/ and /- inside.",
        "modality": "prohibition",
        "paraphrase": "must not",
        "bearer": "Statement",
        "auxiliary_party": "def",
        "action": {
            "text": 'say "hi" there \\ now\nplease',
            "source": _source("a -/ b /- c") | {"prefix": "before "},
        },
        "object": {"text": "the​object", "source": {"system_source": SOURCE}},
        "if": {
            "op": "neg",
            "formulas": [
                {
                    "op": "or",
                    "formulas": [
                        {"op": "atom", "kind": "fact", "rel": "x"},
                        {"op": "atom", "kind": "holds", "rel": "per a_b", "target": "a_b"},
                        {"op": "atom", "kind": "holds", "rel": "outside", "target": "urn:x:y"},
                    ],
                }
            ],
        },
        "closed": True,
        "requirements": {"op": "atom", "kind": "judgement", "rel": "reasonable"},
        "times": _awkward_times(),
        "relations": [
            {"type": "reparation", "target": "a_b", "inferred": True},
            {
                "type": "override",
                "target": "source",
                "inferred": False,
                "source": {"system_source": SOURCE, "quote": "despite"},
            },
        ],
        "source": _source("all of it"),
        "jurisdiction": "urn:x:territory -/ here",
    }


def _awkward() -> dict:
    """A valid document built to trip the writer: reserved and clashing ids, odd
    characters in strings and comments, and every time and relation field."""
    plain = {
        "key": "a_b",
        "modality": "right",
        "bearer": None,
        "action": {"text": "act"},
        "source": {"system_source": SOURCE},
    }
    ambiguous = {
        "key": "source",
        "source": {"system_source": SOURCE},
        "question": "q?",
        "alternatives": [
            {
                "primary": False,
                "answer": "no",
                "statement": dict(plain, key="source.r1", modality="obligation"),
            },
            {
                "primary": True,
                "answer": "yes",
                "statement": dict(plain, key="source.r2", modality=None),
            },
        ],
    }
    return {
        "profile_version": "0.1",
        "base": "https://example.org/reading/awkward",
        "primary_source": {"same_as": SOURCE, "title": "An Act with a -/ in its title"},
        "roles": [
            {
                "key": "Statement",
                "label": "child of def",
                "sub_class_of": "def",
                "source": {"system_source": SOURCE, "ref_id": "s. 1"},
            },
            {
                "key": "def",
                "label": "keyword",
                "sub_class_of": None,
                "source": {"system_source": "urn:other", "ref_id": "s. 2"},
            },
        ],
        "terms": [
            {
                "key": "def",
                "label": "same id as a party",
                "is_defined_by": {"system_source": "urn:other", "quote": "means"},
            }
        ],
        "statements": [_awkward_statement(), plain, ambiguous],
    }


def test_awkward_document_is_valid():
    assert [i for i in validate(_awkward()) if i.level == "error"] == []


def test_sanitise_replaces_punctuation_with_underscores():
    assert sanitise("art33-1") == "art33_1"
    assert sanitise("art34-3.r1") == "art34_3_r1"
    assert sanitise("Already_fine9") == "Already_fine9"


def test_names_avoid_keywords_kernel_names_and_clashes():
    names = Names()
    assert names.add("statement", "a-b") == "a_b"
    assert names.add("statement", "a_b") == "a_b_2"
    assert names.add("statement", "a_b_2") == "a_b_2_2"
    assert names.add("party", "def") == "def_"
    assert names.add("term", "def") == "def__2"
    assert names.add("party", "Statement") == "Statement_"
    assert names.add("party", "some") == "some_"
    assert names.by_id["party", "def"] == "def_"
    assert names.by_id["term", "def"] == "def__2"


def test_every_kernel_name_is_reserved():
    """A generated definition must never shadow a name of the kernel's."""
    kernel = (LEAN_DIR / "Panformal" / "Kernel.lean").read_text("utf-8")
    top_level = re.sub(r"^namespace Belnap$.*?^end Belnap$", "", kernel, flags=re.M | re.S)
    declared = re.findall(r"^(?:inductive|structure|abbrev|def) (\w+)", top_level, re.M)
    assert set(declared) <= KERNEL_NAMES


def test_lean_string_escapes_quotes_backslashes_and_controls():
    assert lean_string('say "hi"') == '"say \\"hi\\""'
    assert lean_string("a\\b") == '"a\\\\b"'
    assert lean_string("one\ntwo\tthree") == '"one\\ntwo\\tthree"'


def test_lean_string_makes_invisible_characters_visible():
    assert lean_string("Article 33") == '"Article\\u00a033"'
    assert lean_string("zero​width") == '"zero\\u200bwidth"'
    assert lean_string("plain space") == '"plain space"'


def test_lean_string_keeps_printable_unicode():
    assert lean_string("‘information society service’ — €5") == (
        '"‘information society service’ — €5"'
    )


def test_comment_text_cannot_open_or_close_a_comment():
    assert "-/" not in comment_text("a -/ b")
    assert "/-" not in comment_text("a /- b")


def test_namespace_comes_from_the_source_path():
    assert (
        namespace_for("http://data.europa.eu/eli/reg/2016/679/oj")
        == "Panformal.Reading.Eli_reg_2016_679_oj"
    )
    assert (
        namespace_for("http://www.legislation.gov.uk/ukpga/2010/15")
        == "Panformal.Reading.Ukpga_2010_15"
    )
    assert namespace_for("urn:lex:eu:2016") == "Panformal.Reading.Urn_lex_eu_2016"
    assert namespace_for("2016/679") == "Panformal.Reading.Doc_2016_679"
    assert namespace_for("panformal") == "Panformal.Reading.Panformal_"


def test_parent_party_is_defined_before_its_child():
    text = convert(_awkward(), "lean").text
    assert text.index("def def_ : Party") < text.index("def Statement_ : Party")


def test_every_reading_is_a_definition():
    result = convert(_awkward(), "lean")
    fragment = result.fragments["source"]
    assert "def source_r1 : Statement" in fragment
    assert "def source_r2 : Statement" in fragment
    assert "def source_ : Ambiguous" in fragment
    assert result.report.to_dict()["lost"] == []


def test_judgements_are_inputs_never_values():
    text = convert(load_reading("gdpr-art33-1"), "lean").text
    assert '.judgement "the breach is unlikely' in text


def _lake() -> str:
    lake = shutil.which("lake")
    if lake is None:
        pytest.skip("[needs:lean] lake is not on PATH; see lean/README.md to install Lean")
    return lake


@pytest.fixture(scope="session")
def built_kernel() -> str:
    lake = _lake()
    done = subprocess.run([lake, "build"], cwd=LEAN_DIR, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    return lake


def _compile(lake: str, text: str, path) -> None:
    assert "sorry" not in text
    path.write_text(text, "utf-8")
    done = subprocess.run(
        [lake, "env", "lean", str(path)], cwd=LEAN_DIR, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip() == "", done.stdout


def test_kernel_has_no_sorry():
    assert "sorry" not in (LEAN_DIR / "Panformal" / "Kernel.lean").read_text("utf-8")


@pytest.mark.parametrize("name", fixture_names())
def test_lean_output_compiles(name, built_kernel, tmp_path):
    _compile(built_kernel, convert(load_reading(name), "lean").text, tmp_path / "Model.lean")


def test_lean_output_of_awkward_document_compiles(built_kernel, tmp_path):
    _compile(built_kernel, convert(_awkward(), "lean").text, tmp_path / "Model.lean")


UNLIKELY = (
    "the breach is unlikely to result in a risk to the rights and freedoms of natural persons"
)

ART33_CHECKS = f"""
open Panformal.Reading.Eli_reg_2016_679_oj in
example : art33_1.applies {{}} = .neither := by decide

open Panformal.Reading.Eli_reg_2016_679_oj in
example :
    art33_1.applies (({{}} : Inputs).fact "there is a personal data breach" .true
      |>.judge "{UNLIKELY}" .false)
      = .true := by decide

open Panformal.Reading.Eli_reg_2016_679_oj in
example : art33_1.applies (({{}} : Inputs).fact "there is a personal data breach" .false)
    = .neither := by decide
"""

AWKWARD_CHECKS = """
open Panformal.Reading.Ukpga_2099_1 in
example : a_b.applies {} = .neither := by decide

open Panformal.Reading.Ukpga_2099_1 in
example : a_b.applies (({} : Inputs).fact "x" .true) = .false := by decide

open Panformal.Reading.Ukpga_2099_1 in
example : Statement_.isA def_ = true := by decide

open Panformal.Reading.Ukpga_2099_1 in
example : Statement_.isA Statement_ = true := by decide

open Panformal.Reading.Ukpga_2099_1 in
example : Statement_.source = some { ref := some "s. 1" } := rfl

open Panformal.Reading.Ukpga_2099_1 in
example : document.base = some "https://example.org/reading/awkward" := rfl

open Panformal.Reading.Ukpga_2099_1 in
example : document.norms.length = 3 := by decide
"""


def test_open_conditions_give_neither_and_judgements_wait_for_a_person(built_kernel, tmp_path):
    """Unset inputs give neither; failed open conditions give neither, not false."""
    text = convert(load_reading("gdpr-art33-1"), "lean").text
    _compile(built_kernel, text + ART33_CHECKS, tmp_path / "Model.lean")


def test_closed_conditions_give_false_and_parties_keep_their_hierarchy(built_kernel, tmp_path):
    text = convert(_awkward(), "lean").text
    _compile(built_kernel, text + AWKWARD_CHECKS, tmp_path / "Model.lean")


@pytest.mark.parametrize(
    ("source_iri", "term_key"),
    [
        ("https://example.org/prod", "mk"),
        ("https://example.org/int", "ofNat"),
        ("https://example.org/array", "size"),
        ("https://example.org/lean", "Name"),
    ],
)
def test_generated_namespaces_do_not_collide_with_lean_stdlib(
    source_iri, term_key, built_kernel, tmp_path
):
    doc = {
        "profile_version": "0.1",
        "primary_source": {"same_as": source_iri},
        "terms": [{"key": term_key, "label": "a term"}],
        "statements": [
            {
                "key": "s1",
                "modality": "obligation",
                "bearer": None,
                "action": {"text": "act"},
                "source": {"system_source": source_iri},
            }
        ],
    }
    assert validate(doc) == []
    _compile(built_kernel, convert(doc, "lean").text, tmp_path / "Collide.lean")
