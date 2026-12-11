"""Loss reports built from coverage tables, and the exit codes of DECISIONS D4."""

import pytest
from helpers import load_reading

from panformal.constructs import CONSTRUCTS
from panformal.convert import loss_report
from panformal.formats import Format, Support, Written
from panformal.report import Entry, LossReport


def fake_format(**levels: Support) -> Format:
    coverage = {name: Support("full") for name in CONSTRUCTS}
    coverage.update({name.replace("__", "."): s for name, s in levels.items()})
    return Format(
        name="fake",
        description="test writer",
        extensions=(".fake",),
        writer=lambda doc: Written("", {}),
        output_version="1",
        coverage=coverage,
    )


def report(lost: int = 0, approximated: int = 0) -> LossReport:
    entry = Entry("x", "y", "z")
    return LossReport("model", "fake", "0", "1", [entry] * lost, [entry] * approximated)


@pytest.mark.parametrize(
    ("lost", "approx", "accept", "code"),
    [
        (0, 0, [], 0),
        (1, 0, [], 3),
        (0, 1, [], 4),
        (1, 1, [], 3),
        (0, 1, ["approx"], 0),
        (1, 1, ["approx"], 3),
        (1, 0, ["loss"], 0),
        (1, 1, ["loss"], 0),
        (0, 1, ["loss"], 0),
    ],
)
def test_exit_codes(lost, approx, accept, code):
    assert report(lost, approx).exit_code(accept) == code


def test_partial_support_is_an_approximation_with_its_note():
    fmt = fake_format(time__conforms_to=Support("partial", "emitted as a comment"))
    result = loss_report(load_reading("gdpr-art33-1"), fmt, "model")
    assert result.lost == []
    assert result.approximated == [
        Entry("time.conforms_to", "statements[0].times[1].conforms_to", "emitted as a comment")
    ]


def test_no_support_is_a_loss_at_every_occurrence():
    fmt = fake_format(time__standard=Support("none"))
    result = loss_report(load_reading("gdpr-art33-1"), fmt, "model")
    assert [e.where for e in result.lost] == ["statements[0].times[0]"]
    assert (
        result.lost[0].detail == "fake cannot carry a time word with no number, "
        "such as 'without undue delay'"
    )


def test_writer_without_alternatives_loses_them_and_walks_only_the_primary():
    fmt = fake_format(alternatives=Support("none"), judgement=Support("partial", "input"))
    result = loss_report(load_reading("gdpr-art34-3"), fmt, "model")
    # Each reading not carried, then the ambiguous statement itself: its question is
    # lost too (the ledger found that nothing named it, D25).
    assert [e.where for e in result.lost] == ["statements[1].alternatives[1]", "statements[1]"]
    judged = [e.where for e in result.approximated]
    assert not any(".alternatives[1]." in w for w in judged)
    assert any(".alternatives[0]." in w for w in judged)


def test_partly_carried_alternatives_are_approximated():
    fmt = fake_format(alternatives=Support("partial", "readings become comments"))
    result = loss_report(load_reading("gdpr-art34-3"), fmt, "model")
    assert result.lost == []
    assert result.approximated == [
        Entry("alternatives", "statements[1]", "readings become comments")
    ]


def test_a_writer_must_cover_every_construct():
    with pytest.raises(ValueError, match="missing"):
        Format(
            name="bad",
            description="",
            extensions=(),
            writer=lambda d: Written("", {}),
            output_version="1",
            coverage={"legal_source": Support("full")},
        )


def test_report_dict_matches_the_spec_shape():
    assert set(report(1).to_dict()) == {
        "from",
        "to",
        "panformal",
        "writer_version",
        "lost",
        "approximated",
    }


def test_text_summary_groups_entries_by_construct_and_detail():
    report = LossReport("model", "x", "0", "1")
    report.approximated = [
        Entry("jurisdiction", f"statements[{i}].jurisdiction", "a comment") for i in range(3)
    ]
    report.lost = [Entry("alternatives", "statements[0].alternatives[1]", "primary only")]
    assert report.to_text().splitlines() == [
        "model -> x: 1 lost, 3 approximated",
        "  lost 1x alternatives: primary only",
        "  approximated 3x jurisdiction: a comment",
    ]
