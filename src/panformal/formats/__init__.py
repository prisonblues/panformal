"""The format registry. Each format module defines one `Format`."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

from ..constructs import CONSTRUCTS
from ..report import ImportLog

Level = Literal["full", "partial", "none"]


@dataclass(frozen=True)
class Support:
    level: Level
    note: str = ""


@dataclass(frozen=True)
class Written:
    """What a writer returns: the whole text, plus each statement's own fragment."""

    text: str
    fragments: dict[str, str]


@dataclass(frozen=True)
class Modules:
    """How a format reads a file together with the files it imports (DECISIONS D34)."""

    imports: Callable[[str], list[str]]  # the names of the modules a text imports
    # The text and every module it reaches, by name, read as one document.
    reader: Callable[[str, ImportLog, Mapping[str, str]], dict]


@dataclass(frozen=True)
class Format:
    name: str
    description: str
    extensions: tuple[str, ...]
    # A reader takes the text and an ImportLog, and logs whatever it cannot carry
    # (DECISIONS D21); in strict mode the log refuses instead.
    reader: Callable[[str, ImportLog], dict] | None = None
    writer: Callable[[dict], Written] | None = None
    output_version: str = ""
    coverage: dict[str, Support] | None = None
    # The part of the writer's text its coverage table describes, when that is not all
    # of it: the check after writing reads back only this (DECISIONS D25).
    coverage_text: Callable[[str], str] | None = None

    # Foreign structure is carried independently of the projected constructs.
    structural: bool = False
    # Set when one document of the format may be split over several files.
    modules: Modules | None = None

    def __post_init__(self) -> None:
        if self.writer is None:
            return
        missing = set(CONSTRUCTS) - set(self.coverage or {})
        extra = set(self.coverage or {}) - set(CONSTRUCTS)
        if missing or extra or not self.output_version:
            raise ValueError(
                f"format {self.name!r}: a writer needs an output_version and a coverage "
                f"entry for every construct (missing {sorted(missing)}, unknown {sorted(extra)})"
            )


def _registry() -> dict[str, Format]:
    from . import catala, l4, lean, legalruleml

    formats = (l4.FORMAT, lean.FORMAT, legalruleml.FORMAT, legalruleml.COMPACT_FORMAT)
    formats += (catala.FORMAT,)
    from . import panjson, scasp

    formats += (scasp.FORMAT, panjson.FORMAT)
    return {f.name: f for f in formats}


_BUILTINS = _registry()
FORMATS: dict[str, Format] = _BUILTINS.copy()


def builtin(fmt: Format) -> bool:
    """A plugin or a replacement writer must always run its own code."""
    return _BUILTINS.get(fmt.name) is fmt


# Formats from other packages register under this entry-point group, each naming a
# Format object, for example in pyproject.toml:
#   [project.entry-points."panformal.formats"]
#   myformat = "mypackage.panformal_format:FORMAT"
PLUGIN_GROUP = "panformal.formats"
_plugins_loaded = False


def load_plugins() -> dict[str, Format]:
    """Add the formats other installed packages provide, once, and return them all.

    Loaded on first need rather than at import, so `import panformal` stays cheap.
    """
    global _plugins_loaded
    if not _plugins_loaded:
        _plugins_loaded = True
        from importlib.metadata import entry_points

        for point in entry_points(group=PLUGIN_GROUP):
            fmt = point.load()
            if not isinstance(fmt, Format):
                raise TypeError(f"plugin {point.value!r} is not a panformal Format")
            if fmt.name in FORMATS:
                raise ValueError(f"plugin {point.value!r} reuses the format name {fmt.name!r}")
            FORMATS[fmt.name] = fmt
    return FORMATS


def get(name: str) -> Format:
    try:
        return load_plugins()[name]
    except KeyError:
        known = ", ".join(sorted(FORMATS))
        raise ValueError(f"unknown format {name!r} (known: {known})") from None


def for_path(path: str) -> Format | None:
    """The format whose extension `path` ends with, longest extension first."""
    matches = [
        (len(ext), f) for f in load_plugins().values() for ext in f.extensions if path.endswith(ext)
    ]
    return max(matches, key=lambda m: m[0])[1] if matches else None
