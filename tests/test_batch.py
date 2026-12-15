"""Bulk conversion in parallel (DECISIONS D26): the same results as one at a time, in
input order, with every failure kept to its own item."""

import concurrent.futures
import json
import multiprocessing

import pytest
from conftest import FIXTURES, fixture_names
from helpers import load_reading
from test_cache import _retarget

from panformal import (
    FORMATS,
    BatchResult,
    Converter,
    DirectoryCache,
    MemoryCache,
    cache,
    convert,
    convert_many,
    read_with_imports,
)
from panformal.cli import main
from panformal.report import EXIT_ERROR, EXIT_INTERNAL

WRITERS = sorted(name for name, fmt in FORMATS.items() if fmt.writer)
ART33 = FIXTURES / "gdpr-art33-1" / "reading.lrml"


def _texts(names: list[str]) -> list[tuple[str, str]]:
    return [((FIXTURES / n / "reading.lrml").read_text("utf-8"), "legalruleml") for n in names]


def _flat(batch) -> list[tuple]:
    """Every conversion as (text, fragments, report JSON), or an error, in order."""
    out = []
    for item in batch.items:
        out.append(item.error)
        for target, got in item.conversions.items():
            if isinstance(got, str):
                out.append((target, got))
            else:
                out.append((target, got.text, got.fragments, json.dumps(got.report.to_dict())))
    return out


@pytest.fixture(scope="module")
def serial():
    return convert_many(_texts(fixture_names()), WRITERS, workers=1)


def test_in_parallel_every_fixture_and_target_is_as_in_serial(serial):
    parallel = convert_many(_texts(fixture_names()), WRITERS, workers=4)
    assert len(parallel.items) == len(fixture_names())
    assert _flat(parallel) == _flat(serial)
    assert (parallel.critical, parallel.errors) == (0, 0)


def test_serial_is_as_one_conversion_at_a_time(serial):
    for (text, source), item in zip(_texts(fixture_names()), serial.items, strict=True):
        got = read_with_imports(text, source)
        for target in ("l4", "json"):
            alone = convert(got.doc, target, source_format=source, imports=got.imports)
            mine = item.conversions[target]
            assert (mine.text, mine.fragments) == (alone.text, alone.fragments)
            assert json.dumps(mine.report.to_dict()) == json.dumps(alone.report.to_dict())


def test_results_are_in_input_order(serial):
    names = fixture_names()[::-1]
    reversed_batch = convert_many(_texts(names), WRITERS, workers=3)
    assert _flat(reversed_batch) == _flat(type(serial)(serial.items[::-1]))


def test_models_are_items_too():
    doc = load_reading("gdpr-art33-1")
    batch = convert_many([doc, doc], ["lean"], workers=2)
    assert [i.conversions["lean"].text for i in batch.items] == [convert(doc, "lean").text] * 2
    assert batch.items[0].conversions["lean"].report.source_format == "model"


@pytest.mark.parametrize("workers", [1, 3])
def test_one_bad_item_does_not_stop_the_others(workers):
    good = ART33.read_text("utf-8")
    invalid = load_reading("gdpr-art33-1")
    invalid["statements"][0]["bearer"] = "nobody"
    items = [(good, "legalruleml"), ("<not xml", "legalruleml"), invalid, (good, "legalruleml")]
    batch = convert_many(items, ["lean", "no-such-format"], workers=workers)
    assert batch.items[0].conversions["lean"].report.critical == []
    assert batch.items[1].error and batch.items[1].conversions == {}
    assert batch.items[2].error and "nobody" in batch.items[2].error
    assert "unknown format" in batch.items[3].conversions["no-such-format"]
    assert batch.errors == 4
    assert batch.exit_code(["loss"]) == EXIT_ERROR


def _poisoned_cache(tmp_path) -> DirectoryCache:
    """A cache holding a verdict for art33 -> lean whose output SHA-256 is wrong."""
    store, doc = DirectoryCache(tmp_path), load_reading("gdpr-art33-1")
    key = convert(doc, "lean", verify_cache=store).report.stages["verify"]["key"]
    store.put(key, _retarget(store.get(key), output_sha256="0" * 64))
    return store


@pytest.mark.parametrize("workers", [1, 2])
def test_a_critical_conversion_in_a_worker_surfaces_in_the_batch(tmp_path, workers):
    store = _poisoned_cache(tmp_path)
    items = [load_reading("gdpr-art34-3"), load_reading("gdpr-art33-1"), load_reading("nis2-art3")]
    batch = convert_many(items, ["lean", "json"], workers=workers, verify_cache=store)
    assert batch.critical == 1
    critical = batch.items[1].conversions["lean"].report.critical
    assert [c.stage for c in critical] == ["cache"]
    assert batch.items[1].exit_code(["loss"]) == EXIT_INTERNAL
    assert batch.exit_code(["loss"]) == EXIT_INTERNAL
    assert batch.items[1].conversions["json"].report.critical == []
    assert all(not i.critical for i in (batch.items[0], batch.items[2]))


def test_workers_1_does_not_start_a_process(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("workers=1 must not start a pool")

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", refuse)
    monkeypatch.setattr(multiprocessing, "get_context", refuse)
    batch = convert_many(_texts(["gdpr-art33-1", "gdpr-art34-3"]), ["lean"], workers=1)
    assert batch.exit_code(["loss"]) == 0


def test_workers_must_be_positive():
    with pytest.raises(ValueError, match="at least 1"):
        convert_many([], ["lean"], workers=0)


def test_a_pool_stores_its_readings_and_verdicts_in_the_hosts_cache():
    store = MemoryCache()
    items = _texts(["gdpr-art33-1", "gdpr-art34-3"])
    first = convert_many(items, ["lean", "l4"], workers=2, cache=store)
    assert len(store) == 6  # two readings (D27) and four verdicts
    readings = [k for k, _ in store.__getstate__()["entries"] if k.startswith(cache.READ_PREFIX)]
    assert len(readings) == 2
    second = convert_many(items, ["lean", "l4"], workers=2, cache=store)
    verdicts = [
        c.report.stages["verify"]["cached"] for i in second.items for c in i.conversions.values()
    ]
    assert verdicts == [True] * 4
    assert _flat(first) != _flat(second)  # only the `cached` field differs
    key = second.items[0].conversions["lean"].report.stages["verify"]["key"]
    assert cache.decode(key, store.get(key)) is not None


def test_the_import_stays_cheap():
    import subprocess
    import sys

    code = "import sys, panformal; print([m for m in sys.modules if m.startswith(%r)])"
    for heavy in ("multiprocessing", "concurrent"):
        run = [sys.executable, "-c", code % heavy]
        out = subprocess.run(run, check=True, capture_output=True, text=True)
        assert out.stdout.strip() == "[]", out.stdout


# The command line


def _lines(text: str) -> tuple[list[dict], dict]:
    lines = [json.loads(line) for line in text.splitlines()]
    return lines[:-1], lines[-1]["summary"]


def test_batch_writes_each_output_and_a_report_line_each(tmp_path, capsys):
    inputs = [str(FIXTURES / n / "reading.lrml") for n in ("gdpr-art33-1", "gdpr-art34-3")]
    pattern = str(tmp_path / "out" / "{parent}" / "{target}{ext}")
    args = ["batch", *inputs, "-t", "scasp", "-t", "json", "-o", pattern, "--workers", "2"]
    assert main([*args, "--accept", "loss"]) == 0
    lines, summary = _lines(capsys.readouterr().out)
    assert [(line["input"], line["target"]) for line in lines] == [
        (i, t) for i in inputs for t in ("scasp", "json")
    ]
    assert summary == {"items": 2, "conversions": 4, "critical": 0, "errors": 0, "exit": 0}
    written = tmp_path / "out" / "gdpr-art34-3" / "json.panformal.json"
    assert written.read_text() == convert(load_reading("gdpr-art34-3"), "json").text
    assert lines[3]["output"] == str(written)
    assert main(args) == 3, "without --accept, the worst exit code of the batch"


def test_batch_lean_and_json_is_lossless_without_accept(tmp_path, capsys):
    inputs = [str(FIXTURES / n / "reading.lrml") for n in ("gdpr-art33-1", "gdpr-art34-3")]
    pattern = str(tmp_path / "out" / "{parent}" / "{target}{ext}")
    args = ["batch", *inputs, "-t", "lean", "-t", "json", "-o", pattern, "--workers", "2"]
    assert main(args) == 0
    lines, summary = _lines(capsys.readouterr().out)
    assert summary == {"items": 2, "conversions": 4, "critical": 0, "errors": 0, "exit": 0}
    for line in lines:
        assert line["exit"] == 0
        assert line["report"]["lost"] == []
        assert line["report"]["approximated"] == []
        assert line["report"]["critical"] == []
    written = tmp_path / "out" / "gdpr-art33-1" / "lean.lean"
    assert written.read_text() == convert(load_reading("gdpr-art33-1"), "lean").text


def test_batch_takes_a_directory_and_a_report_file(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "a.lrml").write_text(ART33.read_text())
    (folder / "notes.txt").write_text("not an input")
    report = tmp_path / "report.jsonl"
    args = ["batch", str(folder), "-t", "lean", "-o", str(tmp_path / "{name}{ext}")]
    assert main([*args, "--report", str(report), "--workers", "1", "--accept", "loss"]) == 0
    lines, summary = _lines(report.read_text())
    assert [line["input"] for line in lines] == [str(folder / "a.lrml")]
    assert (tmp_path / "a.lean").exists()


def test_batch_exits_5_for_a_critical_item_and_keeps_the_others(tmp_path, capsys):
    store = _poisoned_cache(tmp_path / "cache")
    inputs = [str(FIXTURES / n / "reading.lrml") for n in ("gdpr-art34-3", "gdpr-art33-1")]
    pattern = str(tmp_path / "{parent}{ext}")
    args = ["batch", *inputs, "-t", "lean", "-o", pattern, "--verify-cache", str(store.path)]
    assert main([*args, "--accept", "loss"]) == EXIT_INTERNAL
    out = capsys.readouterr()
    lines, summary = _lines(out.out)
    assert [line["exit"] for line in lines] == [0, EXIT_INTERNAL]
    assert summary["critical"] == 1 and summary["exit"] == EXIT_INTERNAL
    assert "CRITICAL cache" in out.err


def test_batch_reports_an_unreadable_input_and_goes_on(tmp_path, capsys):
    bad = tmp_path / "bad.lrml"
    bad.write_text("<not xml")
    args = ["batch", str(bad), str(ART33), "-t", "lean", "-o", str(tmp_path / "{parent}{name}")]
    assert main([*args, "--accept", "loss"]) == EXIT_ERROR
    lines, summary = _lines(capsys.readouterr().out)
    assert [line["exit"] for line in lines] == [EXIT_ERROR, 0]
    assert "error" in lines[0] and summary["errors"] == 1


def test_batch_refuses_two_outputs_in_one_place(tmp_path, capsys):
    inputs = [str(FIXTURES / n / "reading.lrml") for n in ("gdpr-art33-1", "gdpr-art34-3")]
    args = ["batch", *inputs, "-t", "lean", "-o", str(tmp_path / "{name}{ext}")]
    assert main(args) == EXIT_ERROR
    assert "both be written to" in capsys.readouterr().err


def test_convert_takes_a_verify_cache(tmp_path):
    report = tmp_path / "report.json"
    args = [str(ART33), "-t", "lean", "-o", str(tmp_path / "o"), "--report", str(report)]
    cached = []
    for _ in range(2):
        assert main([*args, "--verify-cache", str(tmp_path / "c"), "--accept", "loss"]) == 0
        cached.append(json.loads(report.read_text())["stages"]["verify"]["cached"])
    assert cached == [False, True]


# A pool kept between batches (D27)


def test_a_converter_keeps_one_pool_for_many_batches(serial):
    names = fixture_names()
    with Converter(3) as converter:
        first = converter.convert_many(_texts(names), WRITERS)
        pool = converter._pool
        processes = set(pool._processes)
        second = converter.convert_many(_texts(list(reversed(names))), WRITERS)
        assert converter._pool is pool and set(pool._processes) == processes
    assert converter._pool is None, "leaving the block stops the processes"
    assert _flat(first) == _flat(serial)
    again = BatchResult(list(reversed(second.items)))
    assert _flat(again) == _flat(serial), "the same results, in the order given"


def test_a_converter_of_one_worker_starts_no_process(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("workers=1 must not start a pool")

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", refuse)
    with Converter(1) as converter:
        batch = converter.convert_many(_texts(["gdpr-art33-1", "gdpr-art34-3"]), ["lean"])
    assert batch.exit_code(["loss"]) == 0


def test_convert_many_starts_one_pool_per_call_not_per_item(monkeypatch):
    started = []
    real = concurrent.futures.ProcessPoolExecutor

    def counting(*args, **kwargs):
        started.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", counting)
    items = _texts(["gdpr-art33-1", "gdpr-art34-3", "nis2-art3", "gdpr-art17"])
    batch = convert_many(items, ["lean"], workers=2)
    assert len(started) == 1 and len(batch.items) == 4


def test_a_converter_stores_what_its_workers_find_in_the_hosts_cache():
    store = MemoryCache()
    items = _texts(["gdpr-art33-1", "gdpr-art34-3"])
    with Converter(2, cache=store) as converter:
        converter.convert_many(items, ["lean"])
        assert len(store) == 4  # two readings and two verdicts
        again = converter.convert_many(items, ["lean"])
    # The workers' copies were taken when they started, empty: they check again.
    assert [i.conversions["lean"].report.stages["verify"]["cached"] for i in again.items] == [
        False,
        False,
    ]
    hit = convert_many(items, ["lean"], workers=2, cache=store)
    assert [i.conversions["lean"].report.stages["verify"]["cached"] for i in hit.items] == [
        True,
        True,
    ]
