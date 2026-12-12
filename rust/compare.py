"""Compare the installed native wheel (or PANFORMAL_NATIVE) with the Python reference."""

import argparse
import hashlib
import json
import statistics
import subprocess
import time
from pathlib import Path
from unittest.mock import patch

import panformal as pf
from panformal import _native

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ["catala", "scasp", "json", "l4", "lean", "legalruleml", "legalruleml-compact"]


def signature(batch):
    assert not batch.errors and not batch.critical
    return json.dumps(
        [
            [
                (target, result.text, result.fragments, result.report.to_dict(), result.exit_code())
                for target, result in item.conversions.items()
            ]
            for item in batch.items
        ],
        ensure_ascii=False,
    ).encode()


def compare(docs, targets, renderer=None):
    direct = _native.write_many(docs, targets)
    assert direct and all(direct), "native render unavailable, refusing to benchmark fallback"
    if renderer:
        wire = subprocess.check_output([renderer, *targets], input=json.dumps(docs).encode())
        assert json.loads(wire) == [
            [[w.text, [list(pair) for pair in w.fragments.items()]] for w in row] for row in direct
        ]
        bad = subprocess.run([renderer, *targets], input=b"[{}]", capture_output=True, check=False)
        assert bad.returncode and not bad.stdout and b"index 0" in bad.stderr
    checks = []
    verify = _native.verified

    def track(doc, target, text, reported):
        ok = verify(doc, target, text, reported)
        checks.append((target, ok))
        return ok

    with patch.object(_native, "verified", track):
        actual = pf.convert_many(docs, targets, workers=1)
    for name in ("lean", "json"):
        if name in targets:
            accepted = checks.count((name, True))
            print(f"{name} native read-back {accepted}/{len(docs)}")
            assert accepted == len(docs), f"{name} verification used the fallback"
    with patch.object(_native, "_library", return_value=None):
        expected = pf.convert_many(docs, targets, workers=1)
    for row, item in zip(direct, expected.items, strict=True):
        for result, target in zip(row, targets, strict=True):
            ref = item.conversions[target]
            assert result.text.encode() == ref.text.encode(), target
            assert result.fragments == ref.fragments, target
    assert signature(actual) == signature(expected)
    print(
        f"{len(docs) * len(targets)} identical results",
        hashlib.sha256(signature(actual)).hexdigest(),
    )


def measure(name, fn, repeats=5, *, verification_only=False):
    timings = {False: [], True: []}
    for i in range(repeats + 1):
        for enabled in (bool(i % 2), not i % 2):
            if verification_only:
                mode = patch.object(
                    _native, "verified", _native.verified if enabled else lambda *_: False
                )
            else:
                mode = patch.object(
                    _native, "_library", _native._library if enabled else lambda: None
                )
            with mode:
                start = time.perf_counter()
                result = fn()
                elapsed = time.perf_counter() - start
                if isinstance(result, pf.BatchResult):
                    assert not result.errors and not result.critical
                if i:
                    timings[enabled].append(elapsed * 1000)
    py, native = [statistics.median(values) for values in timings.values()]
    print(f"{name:26} {py:9.2f} ms {native:9.2f} ms {py / native:6.2f}x", flush=True)


def render(docs, targets):
    """Validate and render only, keeping the same ordered Written objects."""
    native = _native.write_many(docs, targets)
    if native is not None:
        assert all(native)
        return native
    rows = []
    for doc in docs:
        pf.model.check(doc)
        model = pf.model.canonical(doc)
        rows.append([pf.FORMATS[name].writer(model) for name in targets])
    return rows


def boundary(docs, targets, renderer, repeats=5):
    """Measure the binding with Python objects and with bytes ready at both ends."""
    import ctypes

    lib = _native._library()
    raw = _native._encode(docs)
    names = json.dumps(targets).encode()

    def wire():
        ptr = lib.panformal_write_many(raw, len(raw), names, len(names))
        assert ptr
        try:
            return ctypes.string_at(ptr)
        finally:
            lib.panformal_free(ptr)

    cases = {
        "Python objects via binding": lambda: _native.write_many(docs, targets),
        "pre-encoded bytes via ABI": wire,
    }
    if renderer:
        cases["standalone bytes via CLI"] = lambda: subprocess.check_output(
            [renderer, *targets], input=raw
        )
        assert cases["standalone bytes via CLI"]() == wire()
    samples = {name: [] for name in cases}
    for i in range(repeats + 1):
        for name in list(cases)[:: -1 if i % 2 else 1]:
            start = time.perf_counter()
            result = cases[name]()
            elapsed = time.perf_counter() - start
            assert result
            if i:
                samples[name].append(elapsed * 1000)
    print(f"{len(raw)} input bytes, {len(wire())} output bytes")
    for name, values in samples.items():
        print(f"{name:26} {statistics.median(values):9.2f} ms")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="only compare results")
    parser.add_argument("--renderer", type=Path, help="also compare a panformal-render binary")
    args = parser.parse_args()
    docs = [
        json.loads(path.read_bytes())
        for path in sorted(ROOT.glob("fixtures/*/expected/json/output.panformal.json"))
    ]
    inputs = [
        (path.read_text(), "legalruleml") for path in sorted(ROOT.glob("fixtures/*/reading.lrml"))
    ]
    assert len(docs) == len(inputs) > 0
    compare(docs, TARGETS, args.renderer)
    if args.check:
        return
    print("                               Python      native")
    targets = ["l4", "lean"]
    print(f"{len(docs)} models, {sum(len(d['statements']) for d in docs)} top-level statements")
    measure("validate models", lambda: [pf.validate(d) for d in docs])
    measure("individual model writes", lambda: [pf.convert(d, "l4") for d in docs])
    measure("validate + render only", lambda: render(docs, targets))
    measure(
        "batch without read-back", lambda: pf.convert_many(docs, targets, workers=1, verify=False)
    )
    measure("batch models to L4 + Lean", lambda: pf.convert_many(docs, targets, workers=1))
    measure("XML to L4 + Lean", lambda: pf.convert_many(inputs, targets, workers=1))
    measure("all seven model outputs", lambda: pf.convert_many(docs, TARGETS, workers=1))
    boundary(docs, targets, args.renderer)


if __name__ == "__main__":
    main()
