"""The panformal command line: a thin wrapper over the library."""

import argparse
import json
import sys
from pathlib import Path

from . import formats
from .batch import BatchResult, convert_many
from .cache import DirectoryCache
from .cases import validate_cases, write_tests
from .convert import VERSION, ConversionResult, convert, read_with_imports
from .formats.legalruleml._check import check as check_profile
from .lint import lint
from .model import InvalidDocument, validate
from .modules import load_modules
from .report import EXIT_ERROR, EXIT_INTERNAL, EXIT_LOST, EXIT_OK

USAGE = """\
panformal -f FORMAT -t FORMAT INPUT [-o OUTPUT] [--report FILE] [--accept approx|loss]
                 [--strict] [--no-verify] [--cache DIR] [--lrml-form normalized|compact]
       panformal batch INPUT... -t FORMAT [-t FORMAT...] [-o PATTERN] [--report FILE]
                 [--workers N] [--cache DIR] [--no-verify] [--accept approx|loss]
       panformal --list-formats
       panformal validate [-f FORMAT] INPUT
       panformal check INPUT
       panformal lint [-f FORMAT] INPUT
       panformal tests INPUT CASES [-f FORMAT] [-t FORMAT -o DIR] [--accept loss]
       panformal coverage -t FORMAT"""


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    commands = {"validate": _validate, "check": _check, "coverage": _coverage, "batch": _batch}
    commands |= {"tests": _tests, "lint": _lint}
    if argv and argv[0] in commands:
        return commands[argv[0]](argv[1:])
    return _convert(argv)


def _convert(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="panformal", usage=USAGE)
    parser.add_argument("input", nargs="?", help="input file, or - for stdin")
    parser.add_argument("-f", "--from", dest="source", help="input format")
    parser.add_argument("-t", "--to", dest="target", help="output format")
    parser.add_argument("-o", "--output", help="output file (default: stdout)")
    parser.add_argument("--report", help="write the loss report as JSON to this file")
    parser.add_argument(
        "--accept",
        action="append",
        choices=["approx", "loss"],
        default=[],
        help="exit 0 despite approximations, or despite loss",
    )
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="skip validation of an input already known to be valid",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="refuse an input the reader cannot carry in full, instead of reporting the loss",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="skip reading the output back to check the ledger (for bulk precomputation)",
    )
    _cache_option(parser)
    parser.add_argument(
        "--lrml-form",
        choices=["normalized", "compact"],
        help="LegalRuleML serialization to write (default: normalized)",
    )
    parser.add_argument("--list-formats", action="store_true")
    parser.add_argument("--version", action="version", version=f"panformal {VERSION}")
    args = parser.parse_args(argv)
    if args.list_formats:
        return _list_formats()
    if args.input is None or args.target is None:
        parser.error("INPUT and -t FORMAT are required")
    try:
        source = _source_format(args.source, args.input)
        result = _run(args, *_read_program(args.input, source))
    except (InvalidDocument, ValueError, OSError) as exc:
        return _fail(exc)
    _write_output(args.output, result.text)
    if args.report:
        Path(args.report).write_text(json.dumps(result.report.to_dict(), indent=2) + "\n")
    if (not args.report and not result.report.lossless) or result.report.critical:
        print(result.report.to_text(), file=sys.stderr)
    return result.exit_code(args.accept)


def _run(args: argparse.Namespace, text: str, source: str, modules: dict) -> ConversionResult:
    """Read and convert; a broken steel thread is kept in the report, to exit 5 (D25)."""
    verify, store = not args.no_verify, _store(args.cache)
    got = read_with_imports(
        text,
        source,
        validate=not args.no_validate,
        strict=args.strict,
        verify=verify,
        raise_critical=False,
        cache=store,
        modules=modules,
    )
    target = _lrml_target(args.target, args.lrml_form)
    return convert(
        got.doc,
        target,
        validate=False,
        source_format=source,
        imports=got.imports,
        verify=verify,
        raise_critical=False,
        verify_cache=store,
    )


def _cache_option(parser: argparse.ArgumentParser) -> None:
    """--cache DIR, also spelt --verify-cache as before it held readings too (D27)."""
    parser.add_argument(
        "--cache",
        "--verify-cache",
        dest="cache",
        metavar="DIR",
        help="keep successful readings and checks in DIR, and take them from it when "
        "the same input is read, or the same reading converted, by the same code again "
        "(D26, D27)",
    )


def _store(path: str | None) -> DirectoryCache | None:
    return DirectoryCache(path) if path else None


def _lrml_target(target: str, form: str | None) -> str:
    """--lrml-form picks the LegalRuleML serialization; it names a format of its own."""
    if form is None:
        return target
    if not target.startswith("legalruleml"):
        raise ValueError("--lrml-form applies only to -t legalruleml")
    return "legalruleml-compact" if form == "compact" else "legalruleml"


def _validate(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="panformal validate")
    parser.add_argument("input")
    parser.add_argument("-f", "--from", dest="source")
    args = parser.parse_args(argv)
    try:
        source = _source_format(args.source, args.input)
        text, _, modules = _read_program(args.input, source)
        got = read_with_imports(text, source, validate=False, raise_critical=False, modules=modules)
    except (ValueError, OSError) as exc:
        return _fail(exc)
    for critical in got.imports.critical:
        print(critical, file=sys.stderr)
    for level, entries in (("lost", got.imports.lost), ("approximated", got.imports.approximated)):
        for entry in entries:
            print(
                f"read {level}: {entry.construct} at {entry.where}: {entry.detail}", file=sys.stderr
            )
    issues = validate(got.doc)
    for issue in issues:
        print(issue, file=sys.stderr)
    if got.imports.critical:
        return EXIT_INTERNAL
    return EXIT_ERROR if any(i.level == "error" for i in issues) else EXIT_OK


def _check(argv: list[str]) -> int:
    """Check a LegalRuleML file against the profile's conformance rules (C1 to C24)."""
    parser = argparse.ArgumentParser(prog="panformal check")
    parser.add_argument("input", help="a LegalRuleML file, or - for stdin")
    args = parser.parse_args(argv)
    try:
        issues = check_profile(_read_input(args.input))
    except (ValueError, OSError) as exc:
        return _fail(exc)
    for issue in issues:
        print(issue, file=sys.stderr)
    return EXIT_ERROR if issues else EXIT_OK


def _coverage(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="panformal coverage")
    parser.add_argument("-t", "--to", dest="target", required=True)
    args = parser.parse_args(argv)
    try:
        fmt = formats.get(args.target)
    except ValueError as exc:
        return _fail(exc)
    if fmt.coverage is None:
        return _fail(ValueError(f"format {fmt.name!r} has no writer"))
    width = max(map(len, fmt.coverage))
    for construct, support in fmt.coverage.items():
        note = f"  {support.note}" if support.note else ""
        print(f"{construct:<{width}}  {support.level:<7}{note}".rstrip())
    level = "structural" if fmt.structural else "refused"
    print(f"{'ruleml':<{width}}  {level}  foreign RuleML is unevaluated")
    return EXIT_OK


def _lint(argv: list[str]) -> int:
    """Print the questions `lint` asks of a valid reading. They are never errors."""
    parser = argparse.ArgumentParser(prog="panformal lint")
    parser.add_argument("input")
    parser.add_argument("-f", "--from", dest="source")
    args = parser.parse_args(argv)
    try:
        text, source, modules = _read_program(args.input, _source_format(args.source, args.input))
        doc = read_with_imports(text, source, modules=modules).doc
    except (ValueError, OSError) as exc:
        return _fail(exc)
    for issue in lint(doc):
        print(issue)
    return EXIT_OK


def _tests(argv: list[str]) -> int:
    """Check cases against a reading and, with -t, write them as that format's tests."""
    parser = argparse.ArgumentParser(prog="panformal tests")
    parser.add_argument("input", help="the reading")
    parser.add_argument("cases", help="its cases, as JSON")
    parser.add_argument("-f", "--from", dest="source", help="the reading's format")
    parser.add_argument("-t", "--to", dest="target", help="l4, catala, scasp or lean")
    parser.add_argument("-o", "--output", default=".", help="folder for the test files")
    parser.add_argument("--accept", action="append", choices=["loss"], default=[])
    args = parser.parse_args(argv)
    try:
        text, source, modules = _read_program(args.input, _source_format(args.source, args.input))
        doc = read_with_imports(text, source, modules=modules).doc
        cases = json.loads(_read_input(args.cases))
        if args.target is None:
            issues = validate_cases(cases, doc)
            for issue in issues:
                print(issue, file=sys.stderr)
            return EXIT_ERROR if issues else EXIT_OK
        made = write_tests(doc, cases, args.target)
        folder = Path(args.output)
        folder.mkdir(parents=True, exist_ok=True)
        for name, content in made.files.items():
            _write_output(str(folder / name), content)
            print(folder / name)
    except (ValueError, OSError) as exc:
        return _fail(exc)
    print(f"{made.tested} expectations tested", file=sys.stderr)
    for untested in made.untested:
        print(untested, file=sys.stderr)
    return EXIT_LOST if made.untested and "loss" not in args.accept else EXIT_OK


BATCH_PATTERN = "panformal-out/{name}/{target}{ext}"


def _batch(argv: list[str]) -> int:
    """Convert many inputs to many targets in parallel (D26), with one JSON line of
    report per input and target and a summary line."""
    parser = _batch_parser()
    args = parser.parse_args(argv)
    try:
        paths = _batch_inputs(args.inputs, args.source)
        outputs = _batch_outputs(paths, args.target, args.output)
        items = [_read_program(str(p), source) for p, source in paths]
        batch = convert_many(
            items,
            args.target,
            workers=args.workers,
            verify=not args.no_verify,
            cache=_store(args.cache),
            validate=not args.no_validate,
            strict=args.strict,
        )
        lines = _batch_lines(paths, outputs, batch, args.accept)
        report = "".join(json.dumps(line) + "\n" for line in lines)
        _write_output(None if args.report == "-" else args.report, report)
    except (ValueError, OSError) as exc:
        return _fail(exc)
    return batch.exit_code(args.accept)


def _batch_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="panformal batch")
    parser.add_argument("inputs", nargs="+", help="input files, or directories of them")
    parser.add_argument("-f", "--from", dest="source", help="input format of every input")
    parser.add_argument("-t", "--to", dest="target", action="append", required=True)
    parser.add_argument(
        "-o",
        "--output",
        default=BATCH_PATTERN,
        help="where each output goes: {name} is the input's name without its format's "
        "extension, {parent} its directory's name, {target} the format and {ext} its "
        f"extension (default: {BATCH_PATTERN})",
    )
    parser.add_argument("--report", default="-", help="JSON lines report (default: stdout)")
    parser.add_argument("--workers", type=int, help="processes (default: one per CPU)")
    _cache_option(parser)
    parser.add_argument("--no-verify", action="store_true")
    parser.add_argument("--no-validate", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--accept", action="append", choices=["approx", "loss"], default=[])
    return parser


def _batch_inputs(inputs: list[str], source: str | None) -> list[tuple[Path, str]]:
    """Each input file with its format; a directory gives its readable files, sorted."""
    paths: list[Path] = []
    for name in inputs:
        path = Path(name)
        if path.is_dir():
            readable = [p for p in sorted(path.iterdir()) if p.is_file() and _readable(p)]
            paths += readable
        else:
            paths.append(path)
    return [(p, _source_format(source, str(p))) for p in paths]


def _readable(path: Path) -> bool:
    fmt = formats.for_path(str(path))
    return fmt is not None and fmt.reader is not None


def _batch_outputs(
    paths: list[tuple[Path, str]], targets: list[str], pattern: str
) -> list[dict[str, Path]]:
    """Each input's output path for each target; two outputs may not share one."""
    out, seen = [], set()
    for path, source in paths:
        name = _strip_extension(path.name, source)
        places = {}
        for target in targets:
            ext = formats.get(target).extensions[0]
            fields = {"name": name, "parent": path.parent.name, "target": target, "ext": ext}
            places[target] = place = Path(pattern.format(**fields))
            if place in seen:
                raise ValueError(f"two outputs would both be written to {place}; change -o")
            seen.add(place)
        out.append(places)
    return out


def _strip_extension(name: str, source: str) -> str:
    for ext in sorted(formats.get(source).extensions, key=len, reverse=True):
        if name.endswith(ext):
            return name[: -len(ext)]
    return name


def _batch_lines(
    paths: list[tuple[Path, str]], outputs: list[dict[str, Path]], batch: BatchResult, accept: list
) -> list[dict]:
    """Write each output, and say what became of each input and target."""
    lines = []
    for (path, _), places, item in zip(paths, outputs, batch.items, strict=True):
        for target, place in places.items():
            line: dict = {"input": str(path), "target": target}
            got = item.error if item.error is not None else item.conversions[target]
            if isinstance(got, str):
                print(f"panformal: {path} -> {target}: {got}", file=sys.stderr)
                lines.append(line | {"exit": EXIT_ERROR, "error": got})
                continue
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_text(got.text, "utf-8")
            if got.report.critical:
                print(f"{path}: {got.report.to_text()}", file=sys.stderr)
            line |= {"exit": got.exit_code(accept), "output": str(place)}
            lines.append(line | {"report": got.report.to_dict()})
    summary = {
        "items": len(batch.items),
        "conversions": len(lines),
        "critical": batch.critical,
        "errors": batch.errors,
        "exit": batch.exit_code(accept),
    }
    return lines + [{"summary": summary}]


def _list_formats() -> int:
    available = formats.load_plugins()
    width = max(map(len, available))
    for fmt in available.values():
        modes = "".join(["r" if fmt.reader else "-", "w" if fmt.writer else "-"])
        print(f"{fmt.name:<{width}}  {modes}  {fmt.description}")
    return EXIT_OK


def _source_format(name: str | None, path: str) -> str:
    if name:
        return name
    fmt = formats.for_path(path)
    if fmt is None:
        raise ValueError(f"cannot tell the format of {path!r}; pass -f FORMAT")
    return fmt.name


def _read_input(path: str) -> str:
    return sys.stdin.read() if path == "-" else Path(path).read_text("utf-8")


def _read_program(path: str, source: str) -> tuple[str, str, dict[str, str]]:
    """The input, its format and the modules it imports from its own folder (D34).
    Standard input has no folder, so it can import none."""
    text = _read_input(path)
    if path == "-":
        return text, source, {}
    return text, source, load_modules(text, source, Path(path).parent)


def _write_output(path: str | None, text: str) -> None:
    if path:
        Path(path).write_text(text, "utf-8")
    else:
        sys.stdout.write(text)


def _fail(exc: Exception) -> int:
    print(f"panformal: {exc}", file=sys.stderr)
    for issue in getattr(exc, "issues", []):
        print(f"  {issue}", file=sys.stderr)
    return EXIT_ERROR
