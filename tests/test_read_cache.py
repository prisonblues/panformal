"""The cache of readings (DECISIONS D27): a hit gives exactly what a fresh read gives, and
only a reading that passed every check asked for is ever stored."""

import dataclasses
import importlib
import json
import multiprocessing
from pathlib import Path

import pytest
from conftest import FIXTURES, ROOT
from test_cache import _retarget
from test_steel_thread import BROKEN_WRITER

from panformal import (
    FORMATS,
    DirectoryCache,
    ImportRefused,
    InvalidDocument,
    MemoryCache,
    __version__,
    cache,
    convert,
    convert_many,
    formats,
    read_with_imports,
    vocab,
)
from panformal.cli import main
from panformal.model import dump
from panformal.report import ImportLog

ART33 = FIXTURES / "gdpr-art33-1" / "reading.lrml"
# A foreign document: its reading logs entries, and strict mode refuses it.
OASIS_EX3 = ROOT / "tests/schemas/legalruleml/examples/ex3-deontic-normal.lrml"
# The module, not the function `panformal.convert` that the package exports.
CONVERT = importlib.import_module("panformal.convert")
# The options read_with_imports keys a reading on, at their defaults.
CONVERT_OPTIONS = {"strict": False, "validate": True, "verify": True}
MODES = {
    "lenient": {},
    "strict": {"strict": True},
    "no-verify": {"verify": False},
    "no-validate": {"validate": False},
}


def _inputs(folder: Path) -> list[tuple[str, str]]:
    """Every file under `folder` that a reader claims, with that format; a model's JSON
    (*.json) is read as `json`."""
    out = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        fmt = formats.for_path(path.name)
        if fmt is not None and fmt.reader is not None:
            out.append((str(path.relative_to(ROOT)), fmt.name))
        elif path.suffix == ".json":
            out.append((str(path.relative_to(ROOT)), "json"))
    return out


INPUTS = _inputs(FIXTURES) + _inputs(ROOT / "tests")


def _outcome(text: str, source: str, how: dict, store=None) -> tuple[str, bool | None]:
    """Everything a read gives, as one JSON text: the model, the import entries, the
    check and the loss report they make; or the refusal. And whether it was cached."""
    try:
        got = read_with_imports(text, source, raise_critical=False, cache=store, **how)
    except (ValueError, KeyError, TypeError) as exc:
        refused = [type(exc).__name__, str(exc), [str(i) for i in getattr(exc, "issues", [])]]
        return json.dumps(refused), None
    log = got.imports
    value = {
        "model": dump(got.doc),
        "entries": [e.to_dict() for e in (*log.lost, *log.approximated)],
        "levels": [len(log.lost), len(log.approximated)],
        "models": [e.model for e in (*log.lost, *log.approximated)],
        "check": log.check,
        "critical": [c.to_dict() for c in log.critical],
        "strict": log.strict,
        "source": log.source_format,
    }
    if how.get("validate", True):
        report = convert(got.doc, "json", source_format=source, imports=log, verify=False)
        value["report"] = report.report.to_dict()
    return json.dumps(value), got.cached


# Every input, every mode


@pytest.mark.parametrize(("path", "source"), INPUTS, ids=[p for p, _ in INPUTS])
def test_a_hit_gives_exactly_what_a_fresh_read_gives(path, source):
    """Over every fixture's files and every tests/ example a reader claims, in every
    format with a reader and every mode: a miss and a hit give what a read without a
    cache gives, model (key order included), import entries, check and report; what is
    refused is refused every time and never stored."""
    text = (ROOT / path).read_text("utf-8")
    for mode, how in MODES.items():
        store = MemoryCache()
        plain, _ = _outcome(text, source, how)
        miss, miss_cached = _outcome(text, source, how, store)
        hit, hit_cached = _outcome(text, source, how, store)
        assert miss == plain and hit == plain, mode
        if miss_cached is None:
            assert len(store) == 0, f"{mode}: a refusal is never stored"
        elif path.startswith("fixtures/") and not path.endswith("report.json"):
            assert (miss_cached, hit_cached) == (False, True), f"{mode}: a fixture hits"
        else:
            assert (miss_cached, hit_cached) == (False, True) or len(store) == 0, mode


def test_every_format_with_a_reader_is_among_the_inputs():
    readers = {name for name, fmt in FORMATS.items() if fmt.reader}
    assert readers <= {source for _, source in INPUTS}


# Hit and miss


def test_a_miss_reads_and_stores_and_a_hit_does_not_read(monkeypatch):
    store, text = MemoryCache(), ART33.read_text("utf-8")
    first = read_with_imports(text, "legalruleml", cache=store)
    assert first.cached is False and len(store) == 1
    lrml = FORMATS["legalruleml"]

    def must_not_run(*args):
        raise AssertionError("a hit must not read, validate or check")

    monkeypatch.setitem(
        formats.FORMATS, "legalruleml", dataclasses.replace(lrml, reader=must_not_run)
    )
    monkeypatch.setattr(CONVERT, "check", must_not_run)
    monkeypatch.setattr(CONVERT, "_check_read", must_not_run)
    second = read_with_imports(text, "legalruleml", cache=store)
    assert second.cached is True
    assert second.doc == first.doc and dump(second.doc) == dump(first.doc)
    assert second.imports.check == first.imports.check == {"done": True, "result": "exact"}
    assert second.doc is not first.doc, "each hit is a fresh copy the caller may change"


def test_without_a_cache_nothing_changes():
    got = read_with_imports(ART33.read_text("utf-8"), "legalruleml")
    assert got.cached is None


def test_the_import_entries_come_back_whole():
    """A foreign document (the OASIS examples) logs entries, some with a model place."""
    text, store = OASIS_EX3.read_text("utf-8"), MemoryCache()
    first = read_with_imports(text, "legalruleml", cache=store)
    second = read_with_imports(text, "legalruleml", cache=store)
    assert second.cached is True
    assert second.imports.lost == first.imports.lost
    assert second.imports.approximated == first.imports.approximated
    assert first.imports.lost or first.imports.approximated


# The key


def test_a_version_bump_or_another_option_forces_a_miss(monkeypatch):
    """The format's output version, panformal's version, the code's fingerprint and the
    options each move the key."""
    store, text = MemoryCache(), ART33.read_text("utf-8")
    assert read_with_imports(text, "legalruleml", cache=store).cached is False
    assert read_with_imports(text, "legalruleml", cache=store).cached is True
    for how in ({"strict": True}, {"validate": False}, {"verify": False}):
        assert read_with_imports(text, "legalruleml", cache=store, **how).cached is False
    bumped = dataclasses.replace(FORMATS["legalruleml"], output_version="bumped")
    monkeypatch.setitem(formats.FORMATS, "legalruleml", bumped)
    assert read_with_imports(text, "legalruleml", cache=store).cached is False
    monkeypatch.setattr(CONVERT, "VERSION", "9.9.9")
    assert read_with_imports(text, "legalruleml", cache=store).cached is False
    monkeypatch.setattr(cache, "code_fingerprint", lambda: "0" * 64)
    assert read_with_imports(text, "legalruleml", cache=store).cached is False
    assert len(store) == 7


def test_another_text_or_format_is_another_key():
    text = ART33.read_text("utf-8")
    keys = {
        cache.read_key(t, FORMATS[f], "0", {"strict": False})
        for t in (text, text + " ")
        for f in ("legalruleml", "legalruleml-compact")
    }
    assert len(keys) == 4
    assert all(k.startswith(cache.READ_PREFIX) and len(k) == 69 for k in keys)


def test_read_and_verify_entries_cannot_be_taken_for_each_other(tmp_path):
    store, text = DirectoryCache(tmp_path), ART33.read_text("utf-8")
    got = read_with_imports(text, "legalruleml", cache=store)
    result = convert(got.doc, "lean", verify_cache=store)
    verify_key = result.report.stages["verify"]["key"]
    read_key = cache.read_key(text, FORMATS["legalruleml"], __version__, CONVERT_OPTIONS)
    assert (tmp_path / "read" / read_key[5:7] / f"{read_key[5:]}.json").exists()
    assert (tmp_path / verify_key[:2] / f"{verify_key}.json").exists()
    log = ImportLog("legalruleml")
    assert cache.decode(read_key, store.get(read_key)) is None
    assert cache.decode_read(verify_key, store.get(verify_key), log) is None
    store.put(read_key, store.get(verify_key))
    assert read_with_imports(text, "legalruleml", cache=store).cached is False


def test_the_directory_cache_refuses_a_read_key_that_is_not_a_digest(tmp_path):
    for key in ("read-../x", "read-" + "0" * 63, "reads" + "0" * 64):
        with pytest.raises(ValueError, match="not a cache key"):
            DirectoryCache(tmp_path).put(key, b"x")


# Damaged, tampered and failed


def _key(text: str, **how: bool) -> str:
    return cache.read_key(text, FORMATS["legalruleml"], __version__, CONVERT_OPTIONS | how)


def test_a_damaged_entry_is_a_miss_and_is_rewritten(tmp_path):
    store, text = DirectoryCache(tmp_path), ART33.read_text("utf-8")
    fresh = read_with_imports(text, "legalruleml", cache=store)
    key = _key(text)
    path = tmp_path / "read" / key[5:7] / f"{key[5:]}.json"
    good = path.read_bytes()
    flipped = good[:300] + bytes([good[300] ^ 1]) + good[301:]
    for damaged in (b"", b"not json", b"[]", good[:-7], flipped):
        path.write_bytes(damaged)
        assert cache.decode_read(key, damaged, ImportLog("legalruleml")) is None
        again = read_with_imports(text, "legalruleml", cache=store)
        assert again.cached is False and again.doc == fresh.doc
        assert path.read_bytes() == good


def test_a_tampered_model_is_a_miss():
    """An entry whose model was changed fails the model's own SHA-256, even when the
    entry's outer checksum was made to match."""
    store, text = MemoryCache(), ART33.read_text("utf-8")
    fresh = read_with_imports(text, "legalruleml", cache=store)
    key = _key(text)
    body = json.loads(json.loads(store.get(key))["body"])
    tampered = body["model"].replace("Article 33", "Article 34", 1)
    assert tampered != body["model"]
    store.put(key, _retarget(store.get(key), model=tampered))
    log = ImportLog("legalruleml")
    assert cache.decode_read(key, store.get(key), log) is None
    assert log.lost == [] and log.check is None, "a refused entry leaves the log alone"
    again = read_with_imports(text, "legalruleml", cache=store)
    assert again.cached is False and again.doc == fresh.doc


def test_an_entry_with_a_wrong_kind_or_shape_is_a_miss():
    store, text = MemoryCache(), ART33.read_text("utf-8")
    read_with_imports(text, "legalruleml", cache=store)
    key, good = _key(text), store.get(_key(text))
    model = json.loads(json.loads(good)["body"])["model"]
    for change in (
        {"kind": "verify"},
        {"lost": [[1, 2, 3, None]]},
        {"lost": [["a", "b", "c", ["x"]]]},
        {"check": "exact"},
        {"model": "[]", "model_sha256": cache._sha("[]")},
        {"model": model + "x", "model_sha256": cache._sha(model + "x")},
    ):
        assert cache.decode_read(key, _retarget(good, **change), ImportLog("x")) is None, change


def test_a_refusal_is_never_stored():
    store = MemoryCache()
    text = OASIS_EX3.read_text("utf-8")
    for _ in range(2):
        with pytest.raises(ImportRefused):
            read_with_imports(text, "legalruleml", strict=True, cache=store)
    with pytest.raises(ValueError, match="not well-formed"):
        read_with_imports("<not xml", "legalruleml", cache=store)
    assert len(store) == 0


def test_an_invalid_model_is_never_stored():
    store = MemoryCache()
    for _ in range(2):
        with pytest.raises(InvalidDocument):
            read_with_imports('{"statements": []}', "json", cache=store)
    assert len(store) == 0


def test_a_document_that_breaks_the_profile_is_never_stored():
    """Read leniently, a document that breaks a rule of the profile it claims gives a
    model and a loss per rule (D21), but it did not conform, so it is not kept."""
    closed = f'style="{vocab.CLOSED}"'
    text = (FIXTURES / "gdpr-art17" / "reading.lrml").read_text("utf-8")
    assert closed in text
    text = text.replace(closed, 'style="http://example.org/style#mine"')
    store = MemoryCache()
    first = read_with_imports(text, "legalruleml", cache=store)
    assert any(e.construct.startswith("panformal profile") for e in first.imports.lost)
    assert first.imports.nonconforming and len(store) == 0
    assert read_with_imports(text, "legalruleml", cache=store).cached is False


def test_a_critical_check_at_reading_is_never_stored(monkeypatch):
    monkeypatch.setitem(formats.FORMATS, BROKEN_WRITER.name, BROKEN_WRITER)
    text = (FIXTURES / "gdpr-art33-1/expected/json/output.panformal.json").read_text("utf-8")
    store = MemoryCache()
    for _ in range(2):
        got = read_with_imports(text, BROKEN_WRITER.name, cache=store, raise_critical=False)
        assert got.imports.critical and got.cached is False
    assert len(store) == 0


def _tuple_reader(text: str, log: ImportLog) -> dict:
    doc = json.loads(text)
    doc["statements"] = tuple(doc["statements"])
    return doc


def test_a_model_its_json_cannot_give_back_is_never_stored(monkeypatch):
    """A hit gives the model from its JSON, so a model that JSON would change (a tuple
    here) is not stored: the hit could not give exactly what the reader gave."""
    tuples = dataclasses.replace(FORMATS["json"], name="tuples", reader=_tuple_reader)
    monkeypatch.setitem(formats.FORMATS, "tuples", tuples)
    text = (FIXTURES / "gdpr-art33-1/expected/json/output.panformal.json").read_text("utf-8")
    store = MemoryCache()
    got = read_with_imports(text, "tuples", validate=False, verify=False, cache=store)
    assert isinstance(got.doc["statements"], tuple) and len(store) == 0


# Many processes, the batch and the CLI


def _read_many(path: str, texts: list[str]) -> None:
    """Read every text twice through one directory, as other processes do the same."""
    store = DirectoryCache(path)
    for _ in range(2):
        for text in texts:
            got = read_with_imports(text, "legalruleml", cache=store)
            assert got.imports.critical == []


def test_concurrent_readers_share_a_directory_cache(tmp_path):
    names = ("gdpr-art33-1", "gdpr-art34-3", "nis2-art3")
    texts = [(FIXTURES / n / "reading.lrml").read_text("utf-8") for n in names]
    context = multiprocessing.get_context("spawn")
    processes = [context.Process(target=_read_many, args=(str(tmp_path), texts)) for _ in range(4)]
    for process in processes:
        process.start()
    for process in processes:
        process.join(120)
        assert process.exitcode == 0
    store = DirectoryCache(tmp_path)
    for text in texts:
        hit = read_with_imports(text, "legalruleml", cache=store)
        assert hit.cached is True
        assert dump(hit.doc) == dump(read_with_imports(text, "legalruleml").doc)
    assert len(list((tmp_path / "read").rglob("*.json"))) == 3
    assert not list(tmp_path.rglob("*.tmp")), "no temporary file is left behind"


def test_convert_many_takes_cache_or_its_old_name_but_not_both():
    items = [(ART33.read_text("utf-8"), "legalruleml")]
    store = MemoryCache()
    convert_many(items, ["lean"], workers=1, verify_cache=store)
    assert len(store) == 2  # the reading and the verdict
    with pytest.raises(ValueError, match="not both"):
        convert_many(items, ["lean"], workers=1, cache=store, verify_cache=store)


@pytest.mark.parametrize("option", ["--cache", "--verify-cache"])
def test_the_cli_keeps_readings_and_verdicts_in_one_directory(tmp_path, option):
    store = tmp_path / "store"
    args = [str(ART33), "-t", "lean", "-o", str(tmp_path / "out.lean"), option, str(store)]
    assert main([*args, "--accept", "loss"]) == 0
    assert len(list((store / "read").rglob("*.json"))) == 1
    assert len([p for p in store.rglob("*.json") if "read" not in p.parts]) == 1
    assert main([*args, "--accept", "loss"]) == 0
