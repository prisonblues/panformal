"""Time model-to-Lean conversion with local, independent statement templates."""

import argparse
import json
from copy import deepcopy
from itertools import cycle, islice
from pathlib import Path
from unittest.mock import patch

from compare import boundary, compare, measure, render, signature

import panformal as pf
from panformal import _native

LEAN = ["lean"]


def variants(models, count):
    """Make independent statements unique without changing their nested shape."""
    templates = [(doc, s) for doc in models for s in doc["statements"]]
    if not templates:
        raise ValueError("no statement templates")
    print(f"{len(templates)} templates, {count} synthetic statements")
    for i, (doc, statement) in enumerate(islice(cycle(templates), count)):
        item = {**doc, "statements": [deepcopy(statement)]}
        s = item["statements"][0]
        s["key"] += f"-{i}"
        s["action"]["text"] += f" (case {i})"
        pf.model.check(item)
        yield item


def run(name, docs, renderer):
    print(name, flush=True)
    compare(docs, LEAN, renderer)

    def batch(verify=True):
        return pf.convert_many(docs, LEAN, workers=1, verify=verify)

    with patch.object(_native, "_library", return_value=None):
        expected = signature(batch(False))
    assert expected == signature(batch(False))
    caches = {True: pf.MemoryCache(), False: pf.MemoryCache()}

    def cached():
        cache = caches[bool(_native.fingerprint())]
        return pf.convert_many(docs, LEAN, workers=1, cache=cache)

    with patch.object(_native, "verified", lambda *_: False):
        before = signature(batch())
    assert before == signature(batch())
    print("                               Python      native")
    measure("verified", batch)
    measure("only change verification", batch, verification_only=True)
    measure("warm verification cache", cached)
    measure("without read-back", lambda: batch(False))
    measure("validate + render only", lambda: render(docs, LEAN))
    boundary(docs, LEAN, renderer)
    if len(docs) > 1:
        measure("individual verified calls", lambda: [pf.convert(d, "lean") for d in docs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+", help="PanFormal JSON documents")
    parser.add_argument("--renderer", type=Path)
    parser.add_argument("--variants", type=int, help="scale independent plain statements")
    args = parser.parse_args()
    models = [json.loads(p.read_bytes()) for p in args.files]
    if not args.variants:
        run("Original inputs", models, args.renderer)
        return
    # Group statements from the same model to retain its source and role definitions.
    if len(models) != 1 or args.variants < 1:
        parser.error("--variants requires one model with independent statements")
    docs = list(variants(models, args.variants))
    source = models[0]
    grouped = {
        **source,
        "statements": [item["statements"][0] for item in docs],
    }
    run("One document", [grouped], args.renderer)
    run("One statement per document", docs, args.renderer)


if __name__ == "__main__":
    main()
