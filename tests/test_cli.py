"""The command line, called in-process."""

import json
from pathlib import Path

import pytest
from conftest import FIXTURES
from test_report import fake_format

from panformal import convert, formats, read
from panformal.cli import main
from panformal.formats import Support

ART33 = str(FIXTURES / "gdpr-art33-1" / "reading.lrml")


def test_list_formats(capsys):
    assert main(["--list-formats"]) == 0
    names = [line.split()[0] for line in capsys.readouterr().out.splitlines()]
    assert names[0] == "l4"
    assert "ir" not in names


def test_the_model_is_not_a_format(capsys):
    assert main([ART33, "-t", "ir"]) == 1
    assert "unknown format 'ir'" in capsys.readouterr().err


def test_convert_legalruleml_to_itself_gives_the_same_text(tmp_path):
    out, rep = tmp_path / "out.lrml", tmp_path / "report.json"
    args = [ART33, "-t", "legalruleml", "-o", str(out), "--report", str(rep)]
    assert main([*args, "--accept", "approx"]) == 0
    assert out.read_text() == Path(ART33).read_text()
    assert json.loads(rep.read_text())["lost"] == []


def test_format_is_inferred_from_the_extension_or_refused(tmp_path, capsys):
    other = tmp_path / "doc.xml"
    other.write_text(Path(ART33).read_text())
    assert main([str(other), "-t", "l4"]) == 1
    assert "pass -f FORMAT" in capsys.readouterr().err
    assert main([str(other), "-f", "legalruleml", "-t", "l4", "--accept", "loss"]) == 0


def test_validate_reports_errors_and_exits_1(tmp_path, capsys):
    doc = read(Path(ART33).read_text(), "legalruleml")
    doc["roles"][0]["sub_class_of"] = "supervisory_authority"
    doc["roles"][1]["sub_class_of"] = "controller"
    bad = tmp_path / "bad.lrml"
    bad.write_text(convert(doc, "legalruleml", validate=False).text)
    assert main(["validate", str(bad)]) == 1
    assert "roles[0].sub_class_of: role hierarchy has a cycle" in capsys.readouterr().err
    assert main(["validate", ART33]) == 0


def test_check_exits_0_for_a_conformant_file_and_1_otherwise(tmp_path, capsys):
    assert main(["check", ART33]) == 0
    bad = tmp_path / "bad.lrml"
    bad.write_text(Path(ART33).read_text().replace("profile#Judgement", "profile#Guess"))
    assert main(["check", str(bad)]) == 1
    assert "C6: https://w3id.org/panformal/ns/profile#Guess" in capsys.readouterr().err


def test_coverage_prints_every_construct(capsys):
    assert main(["coverage", "-t", "l4"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == [*formats.FORMATS["l4"].coverage, "ruleml"]
    assert lines[-1].split()[1] == "refused"
    assert main(["coverage", "-t", "json"]) == 0
    assert capsys.readouterr().out.splitlines()[-1].split()[:2] == ["ruleml", "structural"]


def test_unknown_format_is_an_error(capsys):
    assert main([ART33, "-t", "nope"]) == 1
    assert "unknown format 'nope'" in capsys.readouterr().err


def test_usage_error_exits_2():
    with pytest.raises(SystemExit) as exc:
        main([ART33])
    assert exc.value.code == 2


@pytest.fixture
def lossy(monkeypatch):
    fmt = fake_format(
        time__standard=Support("none"), time__conforms_to=Support("partial", "comment")
    )
    monkeypatch.setitem(formats.FORMATS, "fake", fmt)


@pytest.mark.parametrize(
    ("accept", "code"), [([], 3), (["--accept", "approx"], 3), (["--accept", "loss"], 0)]
)
def test_lossy_conversion_exit_codes(lossy, capsys, accept, code):
    assert main([ART33, "-t", "fake", *accept]) == code
    assert "1 lost, 1 approximated" in capsys.readouterr().err
