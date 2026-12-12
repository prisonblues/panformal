"""The cache of verification verdicts (DECISIONS D26): a hit skips the read back, never
the check that the output is what the verdict was given for."""

import dataclasses
import importlib
import json
import multiprocessing

import pytest
from conftest import fixture_names
from helpers import load_reading
from test_steel_thread import BROKEN_WRITER

from panformal import (
    FORMATS,
    DirectoryCache,
    MemoryCache,
    SteelThreadBroken,
    __version__,
    cache,
    convert,
    formats,
)
from panformal.formats import Written
from panformal.report import EXIT_INTERNAL

WRITERS = sorted(name for name, fmt in FORMATS.items() if fmt.writer)
ART33 = "gdpr-art33-1"
# The module, not the function `panformal.convert` that the package exports.
CONVERT = importlib.import_module("panformal.convert")


def _verify(result) -> dict:
    return result.report.stages["verify"]


def _without_cache_fields(result) -> str:
    report = result.report.to_dict()
    for field in ("cached", "key"):
        report["stages"]["verify"].pop(field)
    return json.dumps(report)


# Hit and miss


def test_a_miss_checks_and_stores_and_a_hit_takes_the_verdict(monkeypatch):
    store, doc = MemoryCache(), load_reading(ART33)
    first = convert(doc, "l4", verify_cache=store)
    assert _verify(first)["cached"] is False
    assert len(store) == 1

    def must_not_read(*args):
        raise AssertionError("a hit must not read the output back")

    monkeypatch.setattr(CONVERT, "check_written", must_not_read)
    second = convert(doc, "l4", verify_cache=store)
    assert _verify(second) == {**_verify(first), "cached": True}
    assert second.text == first.text


def test_the_key_is_in_the_report_and_names_the_entry():
    store = MemoryCache()
    result = convert(load_reading(ART33), "lean", verify_cache=store)
    key = _verify(result)["key"]
    assert len(key) == 64
    assert cache.decode(key, store.get(key))["verify"]["result"] == "ok"


def test_without_a_cache_the_report_is_unchanged():
    verify = _verify(convert(load_reading(ART33), "l4"))
    assert verify == {"done": True, "result": "ok", "read_back_entries": 0}


@pytest.mark.parametrize("name", fixture_names())
def test_the_cache_changes_no_report_beyond_its_own_fields(name):
    """Over every fixture and every target, a miss and a hit give the text, fragments
    and report (as JSON, key order included) of a conversion without a cache."""
    doc, store = load_reading(name), MemoryCache()
    for target in WRITERS:
        plain = convert(doc, target, validate=False)
        miss = convert(doc, target, validate=False, verify_cache=store)
        hit = convert(doc, target, validate=False, verify_cache=store)
        assert (_verify(miss)["cached"], _verify(hit)["cached"]) == (False, True), target
        expected = json.dumps(plain.report.to_dict())
        for result in (miss, hit):
            assert (result.text, result.fragments) == (plain.text, plain.fragments), target
            assert _without_cache_fields(result) == expected, target


def test_no_verify_and_no_reader_do_not_touch_the_cache():
    store = MemoryCache()
    result = convert(load_reading(ART33), "l4", verify=False, verify_cache=store)
    assert _verify(result) == {"done": False, "reason": "verify=False"}
    assert len(store) == 0


# The key


def test_a_version_bump_forces_the_check_again(monkeypatch):
    """Any version in the key that moves is a miss: the writer's, which also stands
    for the reader's; panformal's; the code's."""
    store, doc = MemoryCache(), load_reading(ART33)
    key = _verify(convert(doc, "lean", verify_cache=store))["key"]
    assert _verify(convert(doc, "lean", verify_cache=store))["cached"]
    bumped = dataclasses.replace(FORMATS["lean"], output_version="bumped")
    monkeypatch.setitem(formats.FORMATS, "lean", bumped)
    again = convert(doc, "lean", verify_cache=store)
    assert _verify(again)["cached"] is False and _verify(again)["key"] != key
    monkeypatch.setattr(CONVERT, "VERSION", "9.9.9")
    assert _verify(convert(doc, "lean", verify_cache=store))["cached"] is False
    monkeypatch.setattr(cache, "code_fingerprint", lambda: "0" * 64)
    assert _verify(convert(doc, "lean", verify_cache=store))["cached"] is False
    assert len(store) == 4


def test_a_different_model_or_target_is_a_different_key():
    doc = load_reading(ART33)
    other = json.loads(json.dumps(doc))
    other["statements"][0]["description"] += "."
    keys = {cache.key(d, FORMATS[t], "0") for d in (doc, other) for t in ("l4", "lean")}
    assert len(keys) == 4


def test_a_model_in_another_key_order_is_the_same_conversion():
    """convert() hands writers the canonical model, so the same meaning in another key
    order writes the same bytes and hits the same cached verdict (D1, D26)."""
    store, doc = MemoryCache(), load_reading(ART33)

    def reverse(value):
        if isinstance(value, dict):
            return {k: reverse(value[k]) for k in reversed(list(value))}
        if isinstance(value, list):
            return [reverse(item) for item in value]
        return value

    for target in ("l4", "scasp"):
        first = convert(doc, target, verify_cache=store)
        second = convert(reverse(doc), target, verify_cache=store)
        assert first.text == second.text
        assert _verify(second)["cached"] is True
        assert second.report.critical == []


# Damaged, tampered and failed


def test_a_damaged_entry_is_a_miss_and_is_rewritten(tmp_path):
    store, doc = DirectoryCache(tmp_path), load_reading(ART33)
    key = _verify(convert(doc, "lean", verify_cache=store))["key"]
    path = tmp_path / key[:2] / f"{key}.json"
    good = path.read_bytes()
    flipped = good[:200] + bytes([good[200] ^ 1]) + good[201:]
    for damaged in (b"", b"not json", b"[]", good[:-7], flipped):
        path.write_bytes(damaged)
        assert cache.decode(key, damaged) is None
        result = convert(doc, "lean", verify_cache=store)
        assert _verify(result)["cached"] is False
        assert result.report.critical == []
        assert path.read_bytes() == good


def test_an_entry_for_another_key_is_a_miss():
    store, doc = MemoryCache(), load_reading(ART33)
    key = _verify(convert(doc, "lean", verify_cache=store))["key"]
    lean_entry = store.get(key)
    l4_key = cache.key(doc, FORMATS["l4"], __version__)
    store.put(l4_key, lean_entry)
    assert _verify(convert(doc, "l4", verify_cache=store))["cached"] is False


def _retarget(value: bytes, **changes: object) -> bytes:
    """An entry changed and given a checksum that matches: what a tamperer would make."""
    outer = json.loads(value)
    body = json.loads(outer["body"]) | changes
    raw = json.dumps(body, separators=(",", ":"))
    return json.dumps({"v": outer["v"], "sha256": cache._sha(raw), "body": raw}).encode()


def test_output_that_differs_on_a_hit_is_critical():
    store, doc = MemoryCache(), load_reading(ART33)
    key = _verify(convert(doc, "lean", verify_cache=store))["key"]
    store.put(key, _retarget(store.get(key), output_sha256="0" * 64))
    with pytest.raises(SteelThreadBroken):
        convert(doc, "lean", verify_cache=store)
    result = convert(doc, "lean", verify_cache=store, raise_critical=False)
    assert result.exit_code(["loss"]) == EXIT_INTERNAL
    assert [(c.stage, c.construct) for c in result.report.critical] == [("cache", "document")]
    assert _verify(result)["result"] == "failed" and _verify(result)["cached"] is True


def test_a_writer_that_stops_being_deterministic_is_critical_on_a_hit(monkeypatch):
    store, doc = MemoryCache(), load_reading(ART33)
    convert(doc, "lean", verify_cache=store)
    lean = FORMATS["lean"]

    def drifting(d: dict) -> Written:
        written = lean.writer(d)
        return Written(written.text + "-- drift\n", written.fragments)

    monkeypatch.setitem(formats.FORMATS, "lean", dataclasses.replace(lean, writer=drifting))
    result = convert(doc, "lean", verify_cache=store, raise_critical=False)
    assert result.exit_code() == EXIT_INTERNAL
    assert "no longer deterministic" in result.report.critical[0].detail


def test_a_ledger_that_differs_on_a_hit_is_critical():
    store, doc = MemoryCache(), load_reading(ART33)
    key = _verify(convert(doc, "lean", verify_cache=store))["key"]
    ledger = json.loads(json.loads(store.get(key))["body"])["ledger"]
    store.put(key, _retarget(store.get(key), ledger=ledger | {"carried": 0}))
    result = convert(doc, "lean", verify_cache=store, raise_critical=False)
    assert [c.stage for c in result.report.critical] == ["cache"]


def test_a_failed_verdict_is_never_stored(monkeypatch):
    monkeypatch.setitem(formats.FORMATS, BROKEN_WRITER.name, BROKEN_WRITER)
    store, doc = MemoryCache(), load_reading(ART33)
    for _ in range(2):
        result = convert(doc, BROKEN_WRITER.name, verify_cache=store, raise_critical=False)
        assert result.exit_code() == EXIT_INTERNAL
        assert _verify(result)["cached"] is False
    assert len(store) == 0


def test_a_hit_on_a_failed_verdict_is_refused():
    """An entry can say only `ok`; one that says otherwise is not a verdict to reuse."""
    store, doc = MemoryCache(), load_reading(ART33)
    key = _verify(convert(doc, "lean", verify_cache=store))["key"]
    failed = _retarget(store.get(key), verify={"done": True, "result": "failed"})
    assert cache.decode(key, failed) is None


# The stores


def test_the_memory_cache_forgets_the_least_recently_used():
    store = MemoryCache(maxsize=2)
    store.put("a", b"1")
    store.put("b", b"2")
    store.get("a")
    store.put("c", b"3")
    assert (store.get("a"), store.get("b"), store.get("c")) == (b"1", None, b"3")


def test_the_directory_cache_refuses_a_key_that_is_not_a_digest(tmp_path):
    with pytest.raises(ValueError, match="not a cache key"):
        DirectoryCache(tmp_path).put("../escape", b"x")


def _write_many(path: str, worker: int) -> None:
    """Write shared keys and keys of its own, and read the shared ones back meanwhile:
    a reader sees a whole entry or none, never part of one."""
    store = DirectoryCache(path)
    for round_ in range(200):
        shared = f"{round_ % 8:064x}"
        store.put(shared, json.dumps({"round": round_ % 8, "pad": "x" * 40000}).encode())
        own = f"{worker + 1:032x}{round_:032x}"
        store.put(own, json.dumps({"worker": worker, "round": round_}).encode())
        seen = store.get(f"{(round_ + worker) % 8:064x}")
        if seen is not None:
            json.loads(seen)


def test_concurrent_writers_do_not_corrupt_the_directory_cache(tmp_path):
    workers = 6
    context = multiprocessing.get_context("spawn")
    processes = [
        context.Process(target=_write_many, args=(str(tmp_path), w)) for w in range(workers)
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(60)
        assert process.exitcode == 0
    store = DirectoryCache(tmp_path)
    for round_ in range(8):
        entry = json.loads(store.get(f"{round_:064x}"))
        assert entry == {"round": round_, "pad": "x" * 40000}
    for worker in range(workers):
        for round_ in range(200):
            entry = json.loads(store.get(f"{worker + 1:032x}{round_:032x}"))
            assert entry == {"worker": worker, "round": round_}
    assert not list(tmp_path.rglob("*.tmp")), "no temporary file is left behind"
