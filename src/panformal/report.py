"""The loss report: what a conversion could not carry, and the exit codes it implies.

Losses arise in two places. A writer loses what its coverage table does not carry in
`full` (`Entry`, placed in the model). A reader loses what it finds in its input and
cannot carry into the model (`ImportEntry`, placed in the input). Both go into one
`LossReport`, so the exit codes of DECISIONS D4 cover the whole conversion (D21).

The report also carries the conversion's stages and its ledger (D25), and any
`Critical` failure: an internal error that breaks the steel thread, never a loss.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_LOST = 3
EXIT_APPROXIMATED = 4
EXIT_INTERNAL = 5

Accept = Literal["approx", "loss"]


@dataclass(frozen=True)
class Entry:
    construct: str
    where: str
    detail: str

    def to_dict(self) -> dict:
        return {"construct": self.construct, "where": self.where, "detail": self.detail}


@dataclass(frozen=True)
class Critical:
    """A broken steel thread (D25): the ledger's invariant failed, or a `full` claim did
    not survive reading the output back. `stage` is `ledger`, `verify` or `read`, or
    `cache` when output or ledger differ from what a cached verdict was given (D26)."""

    stage: str
    construct: str
    where: str
    detail: str

    def to_dict(self) -> dict:
        return {
            "stage": self.stage,
            "construct": self.construct,
            "where": self.where,
            "detail": self.detail,
        }

    def __str__(self) -> str:
        return f"CRITICAL {self.stage}: {self.construct} at {self.where}: {self.detail}"


class SteelThreadBroken(RuntimeError):
    """A conversion broke the steel thread (D25). Not a loss: a bug in panformal or in a
    format, which the report names. The CLI exits 5 instead of raising."""

    def __init__(self, critical: list[Critical], report: "LossReport | None" = None):
        self.critical = critical
        self.report = report
        self.issues = [str(c) for c in critical]
        super().__init__(f"internal: the steel thread broke ({len(critical)} critical)")


@dataclass(frozen=True)
class ImportEntry:
    """Something a reader found in its input and could not carry into the model.

    `construct` names the construct in the input format (such as
    `lrml:FactualStatement`), `where` is its place in the input (a line, and for XML
    an XPath), and `detail` says what was lost or how it was approximated. A reader
    that knows which model construct the loss falls on, and where in the model it
    put what it read, says so in `model`, as (construct, place); a chain of conversions
    then lets the entry account for a change there (DECISIONS D22).
    """

    construct: str
    where: str
    detail: str
    model: tuple[str, str] | None = None

    def to_dict(self) -> dict:
        out = {
            "stage": "read",
            "construct": self.construct,
            "where": self.where,
            "detail": self.detail,
        }
        if self.model is not None:
            out["model_construct"], out["model_where"] = self.model
        return out


class ImportRefused(ValueError):
    """A strict reader met something it could not carry, and refused the input."""

    def __init__(self, source_format: str, entries: list[tuple[str, ImportEntry]]):
        self.entries = entries
        self.issues = [f"{level}: {e.construct} at {e.where}: {e.detail}" for level, e in entries]
        super().__init__(
            f"the {source_format} reader cannot carry everything in this input (strict mode)"
        )


class ImportLog:
    """What one reading of an input could not carry, collected as the reader finds it.

    Every reader takes one. In strict mode the first entry refuses the input
    (ImportRefused); otherwise the entries are kept for the loss report.
    """

    def __init__(self, source_format: str, strict: bool = False):
        self.source_format = source_format
        self.strict = strict
        self.lost: list[ImportEntry] = []
        self.approximated: list[ImportEntry] = []
        # The check of this reading against a re-write, once made (D25).
        self.check: dict | None = None
        self.critical: list[Critical] = []
        # Set when the input breaks the rules of a profile it claims and the reader went
        # on (D21): such a reading is never cached (D27).
        self.nonconforming = False

    def lose(
        self, construct: str, where: str, detail: str, model: tuple[str, str] | None = None
    ) -> None:
        self._add("lost", ImportEntry(construct, where, detail, model))

    def approximate(
        self, construct: str, where: str, detail: str, model: tuple[str, str] | None = None
    ) -> None:
        self._add("approximated", ImportEntry(construct, where, detail, model))

    def _add(self, level: str, entry: ImportEntry) -> None:
        if self.strict:
            raise ImportRefused(self.source_format, [(level, entry)])
        getattr(self, level).append(entry)

    @property
    def empty(self) -> bool:
        return not self.lost and not self.approximated


@dataclass
class LossReport:
    source_format: str
    target_format: str
    panformal_version: str
    writer_version: str
    lost: list[Entry | ImportEntry] = field(default_factory=list)
    approximated: list[Entry | ImportEntry] = field(default_factory=list)
    # Set by a conversion (D25): its stages, its ledger and any critical failure.
    stages: dict | None = None
    ledger: dict | None = None
    critical: list[Critical] = field(default_factory=list)

    def add_imports(self, log: ImportLog) -> None:
        """Put a reader's entries first: they happened before the writer ran."""
        self.lost[:0] = log.lost
        self.approximated[:0] = log.approximated

    @property
    def lossless(self) -> bool:
        return not self.lost and not self.approximated

    def exit_code(self, accept: Iterable[Accept] = ()) -> int:
        """The CLI's exit code for this report (DECISIONS D4).

        5 when the steel thread broke (D25), whatever is accepted; 3 when something was
        lost, 4 when something was only approximated, 0 otherwise. `accept` names what
        the caller tolerates; "loss" implies "approx".
        """
        if self.critical:
            return EXIT_INTERNAL
        accepted = set(accept)
        if "loss" in accepted:
            accepted.add("approx")
        if self.lost and "loss" not in accepted:
            return EXIT_LOST
        if self.approximated and "approx" not in accepted:
            return EXIT_APPROXIMATED
        return EXIT_OK

    def to_dict(self) -> dict:
        out = {
            "from": self.source_format,
            "to": self.target_format,
            "panformal": self.panformal_version,
            "writer_version": self.writer_version,
            "lost": [e.to_dict() for e in self.lost],
            "approximated": [e.to_dict() for e in self.approximated],
        }
        if self.stages is not None:
            out["stages"] = self.stages
            out["ledger"] = self.ledger
            out["critical"] = [c.to_dict() for c in self.critical]
        return out

    def to_text(self) -> str:
        """A summary for a terminal: one line per construct and detail, with a count.

        The places themselves are in to_dict(), which --report writes out.
        """
        lines = [
            f"{self.source_format} -> {self.target_format}: "
            f"{len(self.lost)} lost, {len(self.approximated)} approximated"
        ]
        for label, entries in (("lost", self.lost), ("approximated", self.approximated)):
            counts = Counter((_stage(e), e.construct, e.detail) for e in entries)
            lines += [f"  {s}{label} {n}x {c}: {d}" for (s, c, d), n in counts.items()]
        if self.ledger is not None:
            lines.append(self._ledger_line())
        lines += [f"  {c}" for c in self.critical]
        return "\n".join(lines)

    def _ledger_line(self) -> str:
        assert self.ledger is not None and self.stages is not None
        n = self.ledger
        verify = self.stages["verify"]
        checked = f"verify {verify['result']}" if verify["done"] else "verify skipped"
        return (
            f"  ledger: {n['occurrences']} occurrences = {n['carried']} carried + "
            f"{n['approximated']} approximated + {n['lost']} lost; {checked}"
        )


def _stage(entry: Entry | ImportEntry) -> str:
    return "read: " if isinstance(entry, ImportEntry) else ""
