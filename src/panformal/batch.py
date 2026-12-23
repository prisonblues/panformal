"""Many readings through many writers, in parallel (DECISIONS D26).

Each item is converted on its own: an item that cannot be read, or a conversion that
is critical, is that item's result and never stops the others. Results come back in
input order, the same whether one process does the work or many.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from . import _native, formats
from .convert import ConversionResult, _finish, convert, read_with_imports
from .report import EXIT_ERROR, EXIT_INTERNAL, EXIT_OK, Accept

if TYPE_CHECKING:
    from .cache import VerifyCache

# A model, or a text, the format to read it from and, if any, the modules it imports.
Item = dict | tuple[str, str] | tuple[str, str, Mapping[str, str]]
# Worst first: an exit code's rank when a batch reports one code for all its items.
SEVERITY = (EXIT_INTERNAL, EXIT_ERROR, 3, 4, EXIT_OK)


@dataclass(frozen=True)
class Options:
    validate: bool = True
    strict: bool = False
    verify: bool = True


@dataclass(frozen=True)
class ItemResult:
    """One item: an error that stopped it before any writer ran (it could not be read,
    or it is invalid), or a conversion or an error for each target, in target order."""

    error: str | None = None
    conversions: dict[str, ConversionResult | str] = field(default_factory=dict)

    def exit_codes(self, accept: Iterable[Accept] = ()) -> dict[str, int]:
        accept = tuple(accept)
        return {
            t: c.exit_code(accept) if isinstance(c, ConversionResult) else EXIT_ERROR
            for t, c in self.conversions.items()
        }

    def exit_code(self, accept: Iterable[Accept] = ()) -> int:
        if self.error is not None:
            return EXIT_ERROR
        return worst(self.exit_codes(accept).values())

    @property
    def critical(self) -> bool:
        return any(
            isinstance(c, ConversionResult) and c.report.critical for c in self.conversions.values()
        )


@dataclass(frozen=True)
class BatchResult:
    items: list[ItemResult]

    @property
    def critical(self) -> int:
        """How many items had a conversion that broke the steel thread (exit 5)."""
        return sum(item.critical for item in self.items)

    @property
    def errors(self) -> int:
        """How many items had an error: unreadable, invalid, or a target that failed."""
        return sum(
            item.error is not None or any(isinstance(c, str) for c in item.conversions.values())
            for item in self.items
        )

    def exit_code(self, accept: Iterable[Accept] = ()) -> int:
        accept = tuple(accept)
        return worst(item.exit_code(accept) for item in self.items)


def worst(codes: Iterable[int]) -> int:
    return min(codes, key=SEVERITY.index, default=EXIT_OK)


def convert_many(
    items: Iterable[Item],
    targets: Sequence[str],
    *,
    workers: int | None = None,
    verify: bool = True,
    cache: "VerifyCache | None" = None,
    validate: bool = True,
    strict: bool = False,
    verify_cache: "VerifyCache | None" = None,
) -> BatchResult:
    """Convert each item to each target, in a pool of `workers` processes.

    An item is a model, or a (text, source format) pair, which is read with
    `read_with_imports` (with `strict` and `verify` as given); a third member holds the
    modules the text imports, by name (D34). `workers=None` uses every
    CPU; `workers=1` works in this process, with no pool. A pool's processes are
    spawned, not forked, so this is safe on any platform and in a threaded host; a
    host's main module must then be importable (guard it with `if __name__ ==
    "__main__"`). Critical conversions never raise: they are in the results, counted
    by `critical`, and `exit_code()` is 5.

    `cache` (D26, D27) keeps readings and verdicts. It is used in this process when
    `workers=1`. With a pool, each worker reads from a copy of it, and the entries the
    workers find are stored by this process, in input order. `verify_cache` is its
    older name.

    The pool lives for this one call. A host that converts batch after batch can keep
    one with `Converter` instead.
    """
    if cache is not None and verify_cache is not None:
        raise ValueError("pass cache or verify_cache, not both")
    store = cache if cache is not None else verify_cache
    items = list(items)
    count = _count(workers)
    with Converter(min(count, max(len(items), 1)), cache=store) as converter:
        return converter.convert_many(
            items, targets, verify=verify, validate=validate, strict=strict
        )


def _count(workers: int | None) -> int:
    import os

    count = (os.cpu_count() or 1) if workers is None else workers
    if count < 1:
        raise ValueError("workers must be at least 1")
    return count


class Converter:
    """A pool of worker processes kept for many calls of `convert_many` (D27).

    Starting a pool costs each process an interpreter, panformal's imports and its first
    read (lxml, jsonschema and the XSD): a few hundred milliseconds that one call of
    `convert_many` pays every time. A Converter pays it once, when its processes first
    start, and keeps them until `close()` or the end of a `with` block. It holds no
    global state; two Converters are two pools.

    `workers=1` (or a batch of one item) works in this process, with no pool. `cache`
    is as for `convert_many`; each process reads from the copy it was given when it
    started, so entries this process stores later (in a `MemoryCache`) are not seen
    there, and the work they would have saved is done again, with the same results. A
    `DirectoryCache` is shared as it is.
    """

    def __init__(self, workers: int | None = None, *, cache: "VerifyCache | None" = None):
        self.workers = _count(workers)
        self.cache = cache
        self._pool = None

    def convert_many(
        self,
        items: Iterable[Item],
        targets: Sequence[str],
        *,
        verify: bool = True,
        validate: bool = True,
        strict: bool = False,
    ) -> BatchResult:
        """As the function `convert_many`, in this Converter's processes."""
        items, targets = list(items), list(targets)
        options = Options(validate, strict, verify)
        if self.workers == 1 or len(items) <= 1:
            if (
                items
                and targets
                and _native.fingerprint()
                and all(isinstance(x, dict) for x in items)
            ):
                bulk = _bulk(items, targets, options, self.cache)
                if bulk is not None:
                    return bulk
            return BatchResult([_one(item, targets, options, self.cache) for item in items])
        jobs = [(item, targets, options) for item in items]
        # Big enough chunks to keep each process busy between messages, small enough
        # that the processes finish together: about four per process.
        chunk = max(1, len(jobs) // (self.workers * 4))
        done = list(self._started().map(_job, jobs, chunksize=chunk))
        if self.cache is not None:
            for _, puts in done:
                for key, value in puts:
                    self.cache.put(key, value)
        return BatchResult([result for result, _ in done])

    def _started(self):
        if self._pool is None:
            import multiprocessing
            from concurrent.futures import ProcessPoolExecutor

            context = multiprocessing.get_context("spawn")
            self._pool = ProcessPoolExecutor(
                self.workers, mp_context=context, initializer=_start, initargs=(self.cache,)
            )
        return self._pool

    def close(self) -> None:
        """Stop the processes, once their work is done. A closed Converter starts a new
        pool if it is used again."""
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None

    def __enter__(self) -> "Converter":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class _Recorder:
    """A worker's view of the host's store: it reads from its copy and keeps what it
    would store, for the host to store."""

    def __init__(self, store: "VerifyCache"):
        self.store = store
        self.puts: list[tuple[str, bytes]] = []

    def get(self, key: str) -> bytes | None:
        return self.store.get(key)

    def put(self, key: str, value: bytes) -> None:
        self.puts.append((key, value))


_worker_store: "list[VerifyCache | None]" = [None]


def _start(store: "VerifyCache | None") -> None:
    """A worker process's initializer: its copy of the host's store."""
    _worker_store[0] = store


def _job(job: tuple[Item, list[str], Options]) -> tuple[ItemResult, list[tuple[str, bytes]]]:
    store = _worker_store[0]
    recorder = _Recorder(store) if store is not None else None
    result = _one(*job, recorder)
    return result, recorder.puts if recorder is not None else []


def _bulk(
    docs: list[dict], targets: list[str], options: Options, store: "VerifyCache | None"
) -> BatchResult | None:
    """One native call per batch of models. Keep custom formats and errors on the normal path."""
    from .model import canonical

    builtins = {t: formats.FORMATS.get(t) for t in targets}
    if any(fmt is None or not formats.builtin(fmt) for fmt in builtins.values()):
        return None
    rows = _native.write_many(docs, targets)
    if rows is None:
        return None
    results = []
    for doc, row in zip(docs, rows, strict=True):
        if row is None:
            results.append(_one(doc, targets, options, store))
            continue
        model = canonical(doc)
        conversions = {
            t: _finish(model, builtins[t], written, "model", None, options.verify, False, store)
            for t, written in zip(targets, row, strict=True)
        }
        results.append(ItemResult(conversions=conversions))
    return BatchResult(results)


def _one(
    item: Item, targets: list[str], options: Options, store: "VerifyCache | None"
) -> ItemResult:
    """Read the item if it is text, then convert it to each target."""
    try:
        doc, how = _model(item, options, store)
    except ValueError as exc:
        return ItemResult(error=_message(exc))
    how |= {"validate": False, "verify": options.verify, "raise_critical": False}
    return ItemResult(conversions={t: _to(doc, t, how, store) for t in targets})


def _model(item: Item, options: Options, store: "VerifyCache | None") -> tuple[dict, dict]:
    """The item's model, and how to convert it: its source format and import log."""
    if isinstance(item, dict):
        if options.validate:
            from .model import check

            check(item)
        return item, {"source_format": "model", "imports": None}
    text, source, *rest = item
    got = read_with_imports(
        text,
        source,
        validate=options.validate,
        strict=options.strict,
        verify=options.verify,
        raise_critical=False,
        cache=store,
        modules=rest[0] if rest else None,
    )
    return got.doc, {"source_format": source, "imports": got.imports}


def _to(doc: dict, target: str, how: dict, store: "VerifyCache | None") -> ConversionResult | str:
    try:
        return convert(doc, target, verify_cache=store, **how)
    except ValueError as exc:
        return _message(exc)


def _message(exc: Exception) -> str:
    issues = getattr(exc, "issues", [])
    return "\n".join([str(exc), *(f"  {i}" for i in issues)])
