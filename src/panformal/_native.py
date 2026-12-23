"""Private binding for the bundled library or a local Cargo build."""

import hashlib
import json
import os
from functools import cache
from pathlib import Path

# Fields only the Python reference path reads and writes. A document with one of them
# is never sent to the library, so it cannot be written without the field.
_PYTHON_ONLY = frozenset({"ruleml", "outcome"})


@cache
def _library():
    path = os.getenv("PANFORMAL_NATIVE")
    if path == "0":
        return None
    if not path:
        bundled = Path(__file__).with_name("libpanformal.so")
        if not bundled.is_file():
            return None
        path = str(bundled)

    import ctypes

    lib = ctypes.CDLL(path)
    lib.panformal_validate.argtypes = (ctypes.c_char_p, ctypes.c_size_t)
    lib.panformal_validate.restype = ctypes.c_bool
    lib.panformal_verified.argtypes = lib.panformal_validate.argtypes * 2
    lib.panformal_verified.restype = ctypes.c_bool
    lib.panformal_write_many.argtypes = lib.panformal_validate.argtypes * 2
    lib.panformal_write_many.restype = ctypes.c_void_p
    lib.panformal_free.argtypes = (ctypes.c_void_p,)
    lib.panformal_free.restype = None
    lib.fingerprint = hashlib.sha256(Path(path).read_bytes()).digest()
    return lib


def fingerprint() -> bytes:
    lib = _library()
    return lib.fingerprint if lib else b""


def _compatible(value) -> bool:
    # json.dumps accepts tuples as arrays and coerces non-string keys. Neither
    # conversion is allowed to turn an invalid Python model into a valid one.
    if isinstance(value, dict):
        if not _PYTHON_ONLY.isdisjoint(value):
            return False
        return all(isinstance(k, str) and _compatible(v) for k, v in value.items())
    if isinstance(value, list):
        return all(map(_compatible, value))
    if isinstance(value, int):
        return value.bit_length() <= 53
    if isinstance(value, float):
        # Keep Python's exponent spelling and its exact derived base digest.
        return "e" not in repr(value)
    return value is None or isinstance(value, str)


def _encode(doc):
    try:
        if _compatible(doc):
            return json.dumps(doc, ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError):
        return None
    return None


def is_clean(doc: object) -> bool:
    lib = _library()
    if lib is None:
        return False
    raw = _encode(doc)
    return raw is not None and lib.panformal_validate(raw, len(raw))


def write_many(docs: list[dict], targets: list[str]):
    lib = _library()
    if lib is None:
        return None
    import ctypes

    from .formats import Written

    raw = _encode(docs)
    if raw is None:
        if len(docs) < 2:
            return None
        # A null row requests reference processing only for that item.
        raw = b"[" + b",".join(_encode(doc) or b"null" for doc in docs) + b"]"
    names = json.dumps(targets).encode()
    ptr = lib.panformal_write_many(raw, len(raw), names, len(names))
    if not ptr:
        return None
    try:
        rows = json.loads(ctypes.string_at(ptr))
        return [
            None if row is None else [Written(text, dict(fragments)) for text, fragments in row]
            for row in rows
        ]
    finally:
        lib.panformal_free(ptr)


def write(doc: dict, target: str):
    rows = write_many([doc], [target])
    return rows[0][0] if rows and rows[0] else None


def verified(doc: dict, target: str, text: str, reported: list[tuple[str, str]]) -> bool:
    """Only a complete native read-back can skip the reference verifier."""
    lib = _library()
    if lib is None or not _compatible(doc):
        return False
    try:
        raw = json.dumps([doc, target, reported], ensure_ascii=False, allow_nan=False).encode()
        output = text.encode()
    except (TypeError, ValueError, RecursionError):
        return False
    return lib.panformal_verified(raw, len(raw), output, len(output))
