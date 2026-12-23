"""A cache of verification verdicts and of readings, keyed on content (DECISIONS D26, D27).

The check after writing (D25) reads the output back, which costs far more than writing
it. Output is deterministic (D1), so the same model through the same writer and reader
gives the same output and the same verdict. A verdict is stored under a key that hashes
everything it depends on (`key`); a later conversion with the same key skips the read
but still writes, and must write output with the stored SHA-256, or the conversion is
critical (`check`).

Reading an input, with its checks, costs about as much as converting it. A reading is
deterministic too, so a successful one is stored under a key over the input's bytes and
everything else it depends on (`read_key`, D27): the model as canonical JSON with its
SHA-256, the import entries and the check at reading. A read key starts `read-`, so a
read entry and a verdict never share a key in one store.

Only success is stored. A store is anything with `get` and `put` of bytes by key
(`VerifyCache`): `MemoryCache` within one process, `DirectoryCache` across processes, or
the host's own, backed by its database, say.
"""

import hashlib
import json
import os
import threading
from collections import OrderedDict
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from . import _native
from .report import Critical, ImportEntry, ImportLog

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .formats import Format
    from .ledger import Ledger

# The layout of an entry and of a key. Bump it when either changes.
ENTRY_VERSION = 1
# A read entry's key: this prefix and 64 hex digits (D27).
READ_PREFIX = "read-"


class VerifyCache(Protocol):
    """Where verdicts and readings are kept. `get` gives None for a key it does not hold."""

    def get(self, key: str) -> bytes | None: ...

    def put(self, key: str, value: bytes) -> None: ...


class MemoryCache:
    """An in-memory store that forgets the least recently used entry beyond `maxsize`.

    Safe under threads. Pickled (to a worker process) it is a copy: what the copy
    stores stays in the copy.
    """

    def __init__(self, maxsize: int = 4096):
        self.maxsize = maxsize
        self._entries: OrderedDict[str, bytes] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> bytes | None:
        with self._lock:
            value = self._entries.get(key)
            if value is not None:
                self._entries.move_to_end(key)
            return value

    def put(self, key: str, value: bytes) -> None:
        with self._lock:
            self._entries[key] = value
            self._entries.move_to_end(key)
            while len(self._entries) > self.maxsize:
                self._entries.popitem(last=False)

    def __len__(self) -> int:
        return len(self._entries)

    def __getstate__(self) -> dict:
        with self._lock:
            return {"maxsize": self.maxsize, "entries": list(self._entries.items())}

    def __setstate__(self, state: dict) -> None:
        self.maxsize = state["maxsize"]
        self._entries = OrderedDict(state["entries"])
        self._lock = threading.Lock()


class DirectoryCache:
    """One small file per key in a directory, safe across processes.

    A file is written in full to a temporary name in the same directory, then renamed
    over the key's name, so a reader sees the old entry or the new one, never part of
    one. Two writers of one key write the same verdict; the last rename wins.
    """

    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)

    def _file(self, key: str) -> Path:
        """A verdict's file is `ab/<key>.json`; a reading's is `read/ab/<digest>.json`."""
        folder, digest = self.path, key
        if key.startswith(READ_PREFIX):
            folder, digest = self.path / "read", key[len(READ_PREFIX) :]
        if len(digest) != 64 or not all(c in "0123456789abcdef" for c in digest):
            raise ValueError(f"not a cache key: {key!r}")
        return folder / digest[:2] / f"{digest}.json"

    def get(self, key: str) -> bytes | None:
        try:
            return self._file(key).read_bytes()
        except FileNotFoundError:
            return None

    def put(self, key: str, value: bytes) -> None:
        import tempfile

        target = self._file(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=target.parent, prefix=".", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(value)
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


@cache
def code_fingerprint() -> str:
    """The SHA-256 of panformal's own files, found once per process.

    A reader can change without a new output version (D25 records two such fixes), and
    panformal's version changes only at a release, so a verdict is also keyed on the
    code that made it.
    """
    root = Path(__file__).parent
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    digest.update(_native.fingerprint())
    return digest.hexdigest()


def key(doc: dict, fmt: "Format", panformal_version: str) -> str:
    """The cache key of verifying `doc` written in `fmt`: a SHA-256 over the model as
    JSON, the target, its writer's output version, its reader's version (a reader has
    no version of its own, so the format's output version stands for it), panformal's
    version and the code's fingerprint.

    `doc` is the canonical form that convert() hands every writer, so two documents
    that mean the same thing share a key and an output (D26).
    """
    from .model import dump

    head = [
        "panformal-verify",
        ENTRY_VERSION,
        fmt.name,
        fmt.output_version,
        fmt.output_version,
        panformal_version,
        code_fingerprint(),
    ]
    digest = hashlib.sha256(json.dumps(head).encode() + b"\n")
    digest.update(dump(doc).encode())
    return digest.hexdigest()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _sealed(body: dict) -> bytes:
    """An entry: its body as JSON, with a SHA-256 of it so that a damaged entry is found."""
    raw = json.dumps(body, separators=(",", ":"))
    return json.dumps({"v": ENTRY_VERSION, "sha256": _sha(raw), "body": raw}).encode()


def _opened(cache_key: str, value: bytes) -> dict | None:
    """An entry's body, or None for an entry that is damaged or not for this key."""
    try:
        outer = json.loads(value)
        raw = outer["body"]
        if outer["v"] != ENTRY_VERSION or outer["sha256"] != _sha(raw):
            return None
        body = json.loads(raw)
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(body, dict) or body.get("key") != cache_key:
        return None
    return body


def _ledger_counts(ledger: "Ledger") -> dict:
    """What a verdict's key decides of the ledger: everything but the reader's stage."""
    out = ledger.to_dict()
    del out["read"]
    return out


def encode(cache_key: str, verdict: dict, ledger: "Ledger", text: str) -> bytes:
    """An entry: the key, the verdict, the ledger's counts and the output's SHA-256,
    with a SHA-256 of all four so that a damaged entry is found."""
    body = {
        "key": cache_key,
        "verify": verdict,
        "ledger": _ledger_counts(ledger),
        "output_sha256": _sha(text),
    }
    return _sealed(body)


def decode(cache_key: str, value: bytes) -> dict | None:
    """The entry's body, or None for an entry that is damaged or not for this key."""
    body = _opened(cache_key, value)
    if body is None:
        return None
    if not isinstance(body.get("verify"), dict) or body["verify"].get("result") != "ok":
        return None
    return body


def check(body: dict, ledger: "Ledger", text: str) -> list[Critical]:
    """On a hit, the output just written and the ledger just kept must be what the
    stored verdict was given; otherwise determinism broke, which is critical."""
    critical = []
    if body["output_sha256"] != _sha(text):
        detail = (
            "the output differs from the output this verdict was cached for, under the "
            "same key: output is no longer deterministic"
        )
        critical.append(Critical("cache", "document", "", detail))
    if body["ledger"] != _ledger_counts(ledger):
        detail = "the ledger differs from the ledger this verdict was cached with"
        critical.append(Critical("cache", "document", "", detail))
    return critical


# Readings (D27)


def read_key(
    text: str,
    fmt: "Format",
    panformal_version: str,
    options: dict,
    modules: "Mapping[str, str] | None" = None,
) -> str:
    """The cache key of reading `text` as `fmt`: a SHA-256 over the input's bytes, the
    format, its output version (which stands for its reader's), panformal's version, the
    code's fingerprint and the options that change what a read checks or gives back
    (strict, validate, verify), and over the name and bytes of each module read with it
    (D34), behind `READ_PREFIX`."""
    head = [
        "panformal-read",
        ENTRY_VERSION,
        fmt.name,
        fmt.output_version,
        panformal_version,
        code_fingerprint(),
        sorted(options.items()),
        [
            [name, hashlib.sha256(module.encode("utf-8", "surrogatepass")).hexdigest()]
            for name, module in sorted((modules or {}).items())
        ],
    ]
    digest = hashlib.sha256(json.dumps(head).encode() + b"\n")
    # A str may hold lone surrogates; surrogatepass still gives each text its own bytes.
    digest.update(text.encode("utf-8", "surrogatepass"))
    return READ_PREFIX + digest.hexdigest()


def encode_read(cache_key: str, doc: object, log: ImportLog) -> bytes | None:
    """A read entry: the model as canonical JSON and its SHA-256, the import entries and
    the check at reading. None when the model would not come back exactly from its JSON
    (a tuple, a key that is not a string, NaN, a lone surrogate): such a reading is not
    stored, so a hit can only ever give what the reading gave."""
    from .model import dump

    if not isinstance(doc, dict):
        return None
    try:
        model = dump(doc)
        model.encode("utf-8")
    except (TypeError, ValueError):
        return None
    entries = [*log.lost, *log.approximated]
    if json.loads(model) != doc or not all(map(_plain, entries)):
        return None
    body = {
        "kind": "read",
        "key": cache_key,
        "model": model,
        "model_sha256": _sha(model),
        "lost": [_entry(e) for e in log.lost],
        "approximated": [_entry(e) for e in log.approximated],
        "check": log.check,
    }
    return _sealed(body)


def _plain(entry: ImportEntry) -> bool:
    """Whether an import entry comes back exactly from its JSON."""
    fields = (entry.construct, entry.where, entry.detail)
    model = entry.model
    pair = isinstance(model, tuple) and len(model) == 2 and all(isinstance(m, str) for m in model)
    return all(isinstance(f, str) for f in fields) and (model is None or pair)


def _entry(entry: ImportEntry) -> list:
    return [entry.construct, entry.where, entry.detail, entry.model]


def decode_read(cache_key: str, value: bytes, log: ImportLog) -> dict | None:
    """The model a read entry holds, with its import entries and check put into `log`;
    None for an entry that is damaged, not for this key, or whose model does not match
    its SHA-256. `log` is left untouched unless the entry is whole."""
    body = _opened(cache_key, value)
    if body is None or body.get("kind") != "read":
        return None
    try:
        model = body["model"]
        if not isinstance(model, str) or body["model_sha256"] != _sha(model):
            return None
        doc = json.loads(model)
        lost = [_import_entry(e) for e in body["lost"]]
        approximated = [_import_entry(e) for e in body["approximated"]]
        check = body["check"]
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(doc, dict) or not (check is None or isinstance(check, dict)):
        return None
    log.lost, log.approximated, log.check = lost, approximated, check
    return doc


def _import_entry(value: list) -> ImportEntry:
    construct, where, detail, model = value
    if isinstance(model, list):
        model = tuple(model)
    entry = ImportEntry(construct, where, detail, model)
    if not _plain(entry):
        raise TypeError("an import entry holds something other than strings")
    return entry
