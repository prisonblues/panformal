"""Read, convert and write, and build the loss report from the writer's coverage table.

Every conversion keeps a ledger of where each construct occurrence went, and by default
reads its own output back to check the ledger's `carried` claims (DECISIONS D25).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import _native, formats
from . import cache as entries
from .constructs import CONSTRUCTS, occurrences
from .ledger import Ledger, account, count_imports
from .model import canonical, check
from .report import Accept, Critical, Entry, ImportLog, LossReport, SteelThreadBroken
from .verify import check_written

if TYPE_CHECKING:
    from .cache import VerifyCache

VERSION = "0.4.0"


@dataclass(frozen=True)
class ConversionResult:
    text: str
    fragments: dict[str, str]
    report: LossReport

    def exit_code(self, accept: Iterable[Accept] = ()) -> int:
        return self.report.exit_code(accept)


@dataclass(frozen=True)
class ReadResult:
    """A model document and what the reader could not carry into it (DECISIONS D21).

    `cached` is None when the read had no cache, True when the reading came from one
    and False when it was read and offered to one (D27)."""

    doc: dict
    imports: ImportLog
    cached: bool | None = None


def read_with_imports(
    text: str,
    from_: str,
    *,
    validate: bool = True,
    strict: bool = False,
    verify: bool = True,
    raise_critical: bool = True,
    cache: "VerifyCache | None" = None,
    modules: Mapping[str, str] | None = None,
) -> ReadResult:
    """Parse `text` in format `from_`, and say what the reader could not carry.

    In strict mode a reader refuses (ImportRefused, a ValueError) what it would
    otherwise report. Pass the result's `imports` to `convert` so the loss report
    covers the whole conversion. With `verify`, a format that also writes re-writes
    the model and compares (D25): the check goes in `imports.check`, and a critical
    failure raises SteelThreadBroken unless `raise_critical` is False.

    `cache` is a store (cache.py, D27): a reading that passed every check asked for is
    kept there, keyed on the input's bytes and the code, and a later read of the same
    input with the same options gives back the same model, import entries and check
    without reading. A refusal, an invalid model, a critical check or a document that
    breaks the profile it claims is never stored, so it fails every time.

    `modules` is the text of each file the input imports, by name (`load_modules` finds
    them): the input and its modules are read as one document (D34).
    """
    fmt = formats.get(from_)
    if fmt.reader is None:
        raise ValueError(f"format {from_!r} cannot be read")
    if modules and fmt.modules is None:
        raise ValueError(f"format {from_!r} has no modules, so none can be read with it")
    modules = dict(modules or {})
    options = {"strict": strict, "validate": validate, "verify": verify}
    if cache is None:
        return ReadResult(*_read(text, modules, fmt, options, raise_critical))
    cache_key = entries.read_key(text, fmt, VERSION, options, modules)
    stored = cache.get(cache_key)
    if stored is not None:
        log = ImportLog(from_, strict)
        doc = entries.decode_read(cache_key, stored, log)
        if doc is not None:
            return ReadResult(doc, log, cached=True)
    doc, log = _read(text, modules, fmt, options, raise_critical)
    if not log.critical and not log.nonconforming:
        value = entries.encode_read(cache_key, doc, log)
        if value is not None:
            cache.put(cache_key, value)
    return ReadResult(doc, log, cached=False)


def _read(
    text: str, modules: dict, fmt: formats.Format, options: dict, raise_critical: bool
) -> tuple[dict, ImportLog]:
    """Read, validate and check a reading, as read_with_imports describes. `options`
    holds read_with_imports's `strict`, `validate` and `verify`."""
    log = ImportLog(fmt.name, options["strict"])
    assert fmt.reader is not None
    if modules and fmt.modules is not None:
        doc = fmt.modules.reader(text, log, modules)
    else:
        doc = fmt.reader(text, log)
    if options["validate"]:
        check(doc)
    if options["verify"] and fmt.writer is not None:
        _check_read(text, doc, fmt, log)
        if log.critical and raise_critical:
            raise SteelThreadBroken(log.critical)
    return doc, log


def _check_read(text: str, doc: dict, fmt: formats.Format, log: ImportLog) -> None:
    """Re-write the model in the format it was read from (D25).

    The same text proves the reader carried everything the writer writes. Other text
    proves nothing either way: the input may just be written differently. Then the
    re-write is read back and checked like any output, so a reader and writer of one
    format that disagree about a `full` construct are caught.
    """
    assert fmt.writer is not None
    if fmt.writer(doc).text == text:
        log.check = {"done": True, "result": "exact"}
        return
    again = convert(doc, fmt.name, validate=False, source_format="model", raise_critical=False)
    log.critical = [
        Critical("read", c.construct, c.where, f"re-writing the input in {fmt.name}: {c.detail}")
        for c in again.report.critical
    ]
    log.check = {"done": True, "result": "failed" if log.critical else "not exact"}


def read(
    text: str, from_: str, *, validate: bool = True, modules: Mapping[str, str] | None = None
) -> dict:
    """Parse `text` in format `from_` into a model document, strictly.

    Anything the reader cannot carry refuses the input (ImportRefused). Use
    `read_with_imports` to read it anyway and have each loss reported.
    """
    return read_with_imports(text, from_, validate=validate, strict=True, modules=modules).doc


def convert(
    doc: dict,
    to: str,
    *,
    validate: bool = True,
    source_format: str = "model",
    imports: ImportLog | None = None,
    verify: bool = True,
    raise_critical: bool = True,
    verify_cache: "VerifyCache | None" = None,
) -> ConversionResult:
    """Write a model document in format `to`, reporting what it could not carry.

    `imports` is what the reader lost on the way in (`read_with_imports`); its entries
    lead the report. Pass validate=False only for a document already validated, for
    example when it was stored. Loss never raises; read `result.report` or
    `result.exit_code()`.

    Every occurrence goes into the report's ledger, and with `verify` (the default) the
    output is read back and every occurrence the ledger marks carried is checked
    (D25). verify=False skips that read, for bulk precomputation; the ledger is kept.
    A broken invariant or a failed check raises SteelThreadBroken unless
    `raise_critical` is False, when it is in `report.critical` and exits 5.

    `verify_cache` is a store of verdicts (cache.py, D26): a successful check is kept
    there, and a later conversion of the same model by the same code takes the verdict
    from it instead of reading the output back. The output is written and hashed even
    then, and output that differs from the cached verdict's is critical.
    """
    fmt = formats.get(to)
    if fmt.writer is None:
        raise ValueError(f"format {to!r} cannot be written")
    # One native call validates and renders the original model. Keep the
    # reference path for diagnostics, extension documents and custom writers.
    if validate and formats.builtin(fmt) and (written := _native.write(doc, fmt.name)):
        return _finish(
            canonical(doc),
            fmt,
            written,
            source_format,
            imports,
            verify,
            raise_critical,
            verify_cache,
        )
    if validate:
        check(doc)
    # Writers see one spelling per meaning, so output depends only on what the model
    # says, never on its key order or on empty optional fields (D1, D26).
    doc = canonical(doc)
    if "ruleml" in doc and not fmt.structural:
        from .formats.legalruleml._structure import unsupported

        raise unsupported(doc, fmt.name)
    written = fmt.writer(doc)
    return _finish(doc, fmt, written, source_format, imports, verify, raise_critical, verify_cache)


def _finish(
    doc: dict,
    fmt: formats.Format,
    written: formats.Written,
    source_format: str,
    imports: ImportLog | None,
    verify: bool,
    raise_critical: bool,
    verify_cache: "VerifyCache | None",
) -> ConversionResult:
    """Use the same accounting and verification for individual and bulk writes."""
    report = loss_report(doc, fmt, source_format)
    if imports is not None:
        report.add_imports(imports)
    assert fmt.coverage is not None
    ledger = account(doc, fmt.coverage, report.lost, report.approximated)
    ledger.read = count_imports(imports)
    checked, critical = _verify(doc, written.text, fmt, ledger, verify, verify_cache)
    report.stages = _stages(fmt, source_format, imports, ledger, checked)
    report.ledger = ledger.to_dict()
    if "ruleml" in doc:
        report.ledger["ruleml"] = {"structure": "preserved", "execution": "unsupported"}
        report.stages["write"]["profile"] = "foreign"
    report.critical = (imports.critical if imports else []) + ledger.critical + critical
    if report.critical and raise_critical:
        raise SteelThreadBroken(report.critical, report)
    return ConversionResult(text=written.text, fragments=written.fragments, report=report)


def _verify(
    doc: dict,
    text: str,
    fmt: formats.Format,
    ledger: Ledger,
    verify: bool,
    store: "VerifyCache | None",
) -> tuple[dict, list[Critical]]:
    if not verify:
        return {"done": False, "reason": "verify=False"}, []
    if fmt.reader is None:
        return {"done": False, "reason": f"{fmt.name} has no reader"}, []
    if ledger.critical:
        return {"done": False, "reason": "the ledger is broken"}, []
    if store is not None:
        return _verify_cached(doc, text, fmt, ledger, store)
    return check_written(doc, text, fmt, ledger.not_carried())


def _verify_cached(
    doc: dict, text: str, fmt: formats.Format, ledger: Ledger, store: "VerifyCache"
) -> tuple[dict, list[Critical]]:
    """The check after writing, through a store of verdicts (D26).

    A hit skips the read but not the comparison of the output's SHA-256; a miss, or an
    entry that is damaged, checks as usual and stores the verdict only if it is `ok`.
    """
    cache_key = entries.key(doc, fmt, VERSION)
    stored = store.get(cache_key)
    body = entries.decode(cache_key, stored) if stored is not None else None
    if body is not None:
        critical = entries.check(body, ledger, text)
        verdict = {**body["verify"], "result": "failed"} if critical else body["verify"]
        return {**verdict, "cached": True, "key": cache_key}, critical
    checked, critical = check_written(doc, text, fmt, ledger.not_carried())
    if not critical and checked["result"] == "ok":
        store.put(cache_key, entries.encode(cache_key, checked, ledger, text))
    return {**checked, "cached": False, "key": cache_key}, critical


def _stages(
    fmt: formats.Format, source: str, imports: ImportLog | None, ledger: Ledger, checked: dict
) -> dict:
    read: dict = {"format": source}
    if imports is not None:
        read["import_entries"] = len(imports.lost) + len(imports.approximated)
        read["check"] = imports.check or {"done": False}
    return {
        "read": read,
        "model": {"occurrences": ledger.total},
        "write": {"format": fmt.name, "output_version": fmt.output_version},
        "verify": checked,
    }


def loss_report(doc: dict, fmt: formats.Format, source_format: str) -> LossReport:
    """List each occurrence of a construct the writer carries in part or not at all."""
    assert fmt.coverage is not None
    report = LossReport(source_format, fmt.name, VERSION, fmt.output_version)
    carries_alternatives = fmt.coverage["alternatives"].level != "none"
    if not carries_alternatives:
        report.lost += _dropped_alternatives(doc, fmt.coverage["alternatives"].note)
    for construct, where in occurrences(doc, all_alternatives=carries_alternatives):
        support = fmt.coverage[construct]
        if support.level == "full":
            continue
        detail = support.note or f"{fmt.name} cannot carry {CONSTRUCTS[construct].lower()}"
        entry = Entry(construct, where, detail)
        (report.lost if support.level == "none" else report.approximated).append(entry)
    return report


def _dropped_alternatives(doc: dict, note: str) -> list[Entry]:
    entries = []
    for i, statement in enumerate(doc["statements"]):
        for k, alternative in enumerate(statement.get("alternatives", [])):
            if not alternative["primary"]:
                detail = note or "only the primary reading is carried"
                where = f"statements[{i}].alternatives[{k}]"
                entries.append(Entry("alternatives", where, detail))
    return entries
