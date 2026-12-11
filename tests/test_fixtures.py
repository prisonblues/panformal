"""Every fixture through every writer, against pinned output and loss reports."""

import json

import pytest
from conftest import FIXTURES, fixture_names
from helpers import check_expected, load_reading, normalise, parse_source, provision_text

from panformal import FORMATS, check_profile, convert, model, validate
from panformal.constructs import occurrences

WRITERS = sorted(name for name, fmt in FORMATS.items() if fmt.writer)
# The normalized LegalRuleML output is the fixture's own reading.lrml, so it is not
# pinned twice: test_canonical_file_round_trips_byte_for_byte checks it instead.
PINNED = [w for w in WRITERS if w != "legalruleml"]
REQUIRED_SOURCE_FIELDS = {"Identifier", "Text", "Publisher", "Retrieved", "Licence", "Reading"}


def test_there_are_fixtures():
    assert len(fixture_names()) >= 3


@pytest.mark.parametrize("name", fixture_names())
def test_fixture_reading_is_valid(name):
    assert validate(load_reading(name)) == []


@pytest.mark.parametrize("name", fixture_names())
def test_source_records_where_the_text_came_from(name):
    fields, text = parse_source(name)
    assert set(fields) >= REQUIRED_SOURCE_FIELDS, f"missing {REQUIRED_SOURCE_FIELDS - set(fields)}"
    assert "written fresh for panformal" in fields["Reading"]
    assert text.strip()


@pytest.mark.parametrize("name", fixture_names())
def test_every_quote_is_in_the_source_text(name):
    doc = load_reading(name)
    _, text = parse_source(name)
    source_text = normalise(text)
    for quote, where in _quotes(doc, doc["primary_source"]["same_as"]):
        assert normalise(quote) in source_text, f"{where}: quote not found in source.md"


@pytest.mark.parametrize("name", fixture_names())
def test_every_quote_occurs_once_or_says_which_occurrence(name):
    """Offsets are not stored: they follow from the quote, so the quote must place itself.

    A quote that occurs once in its provision is placed. One that occurs more than once
    carries the words just before it (`prefix`), and prefix and quote together occur
    once. A prefix that is not needed is an error too.
    """
    doc = load_reading(name)
    for link, where in _links(doc):
        if link["system_source"] != doc["primary_source"]["same_as"] or "quote" not in link:
            continue
        text = provision_text(name, link.get("ref_id"))
        quote, prefix = normalise(link["quote"]), normalise(link.get("prefix", ""))
        if "prefix" not in link:
            assert text.count(quote) == 1, f"{where}: quote occurs {text.count(quote)} times"
            continue
        assert text.count(quote) > 1, f"{where}: a prefix on a quote that occurs once"
        assert text.count(f"{prefix} {quote}") == 1, f"{where}: prefix does not place it"
        start, end = model.locate({"quote": quote, "prefix": f"{prefix} "}, text)
        assert text[start:end] == quote, f"{where}: offsets found on demand miss"


@pytest.mark.parametrize("name", fixture_names())
def test_canonical_file_conforms_to_the_profile(name):
    assert check_profile((FIXTURES / name / "reading.lrml").read_text("utf-8")) == []


@pytest.mark.parametrize("name", fixture_names())
def test_canonical_file_round_trips_byte_for_byte(name):
    """reading.lrml is exactly what the writer makes of what the reader makes of it."""
    text = (FIXTURES / name / "reading.lrml").read_text("utf-8")
    result = convert(load_reading(name), "legalruleml")
    assert result.text == text
    assert result.report.lossless


@pytest.mark.parametrize("writer", PINNED)
@pytest.mark.parametrize("name", fixture_names())
def test_writer_output_and_report_are_pinned(name, writer, update):
    result = convert(load_reading(name), writer)
    expected = FIXTURES / name / "expected" / writer
    extension = FORMATS[writer].extensions[0]
    check_expected(expected / f"output{extension}", result.text, update)
    report = json.dumps(result.report.to_dict(), indent=2, ensure_ascii=False) + "\n"
    check_expected(expected / "report.json", report, update)


@pytest.mark.parametrize("writer", WRITERS)
@pytest.mark.parametrize("name", fixture_names())
def test_conversion_is_deterministic(name, writer):
    first = convert(load_reading(name), writer)
    second = convert(load_reading(name), writer)
    assert first.text == second.text
    assert first.fragments == second.fragments
    assert first.report.to_dict() == second.report.to_dict()


@pytest.mark.parametrize("writer", WRITERS)
@pytest.mark.parametrize("name", fixture_names())
def test_every_statement_has_a_fragment(name, writer):
    doc = load_reading(name)
    result = convert(doc, writer)
    assert list(result.fragments) == [s["key"] for s in doc["statements"]]


def test_fixture_coverage_table_is_current(update):
    path = FIXTURES / "README.md"
    content = path.read_text("utf-8")
    start, end = "<!-- coverage:start -->\n", "<!-- coverage:end -->"
    before, rest = content.split(start)
    _, after = rest.split(end)
    table = _coverage_table()
    if update:
        path.write_text(before + start + table + end + after, "utf-8")
        return
    assert rest.split(end)[0] == table, "fixtures/README.md is stale; run --update-fixtures"


def _coverage_table() -> str:
    from panformal.constructs import CONSTRUCTS

    names = fixture_names()
    seen = {n: {c for c, _ in occurrences(load_reading(n))} for n in names}
    lines = ["| Construct | Fixtures | Count |", "|---|---|---|"]
    for construct in CONSTRUCTS:
        users = [n for n in names if construct in seen[n]]
        marker = "" if len(users) >= 2 else " ⚠"
        lines.append(f"| `{construct}` | {', '.join(users) or '—'} | {len(users)}{marker} |")
    return "\n".join(lines) + "\n"


def _quotes(value, source_id, where=""):
    if isinstance(value, dict):
        if value.get("system_source") == source_id and "quote" in value:
            yield value["quote"], where
        for key, child in value.items():
            yield from _quotes(child, source_id, f"{where}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from _quotes(child, source_id, f"{where}[{i}]")


def _links(value, where=""):
    if isinstance(value, dict):
        if "system_source" in value:
            yield value, where
            return
        for key, child in value.items():
            yield from _links(child, f"{where}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from _links(child, f"{where}[{i}]")
