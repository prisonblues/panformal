"""The ledger: where every construct occurrence went in one conversion (DECISIONS D25).

Every occurrence `constructs.occurrences` finds in the model goes into exactly one
bucket: `carried` (no writer entry names it, and the writer's table says `full`),
`approximated` or `lost` (a writer entry names it, or it lies inside a reading the
writer dropped whole). So occurrences = carried + approximated + lost. An occurrence in
two buckets, an occurrence the ledger cannot place, and a writer entry that names no
occurrence each break that invariant: a `Critical` failure naming the occurrence, never
a warning.

The reader's import entries are a stage of their own. What a reader lost never reached
the model, so it has no occurrence there; the ledger counts those entries by level.
"""

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .constructs import CONSTRUCTS, Occurrence, occurrences
from .report import Critical, Entry, ImportLog

if TYPE_CHECKING:
    from .formats import Support

BUCKETS = ("carried", "approximated", "lost")


@dataclass
class Ledger:
    total: int = 0
    placed: dict[Occurrence, str] = field(default_factory=dict)
    # Readings the writer dropped whole: an entry each, with everything inside lost.
    dropped: list[str] = field(default_factory=list)
    # The reader's import entries by level; None when no reader ran.
    read: dict[str, int] | None = None
    critical: list[Critical] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        found = Counter(self.placed.values())
        return {bucket: found[bucket] for bucket in BUCKETS}

    def by_construct(self) -> dict[str, dict[str, int]]:
        """Counts per bucket for each construct that occurs, in CONSTRUCTS order."""
        found = Counter((c, bucket) for (c, _), bucket in self.placed.items())
        seen = {c for c, _ in self.placed}
        return {c: {b: found[c, b] for b in BUCKETS} for c in CONSTRUCTS if c in seen}

    def not_carried(self) -> list[Occurrence]:
        """Every place an entry accounts for: what verification may find changed."""
        found = [o for o, bucket in self.placed.items() if bucket != "carried"]
        return found + [("alternatives", w) for w in self.dropped]

    def to_dict(self) -> dict:
        return {
            "occurrences": self.total,
            **self.counts(),
            "read": self.read,
            "constructs": self.by_construct(),
        }


def account(doc: dict, coverage: dict[str, "Support"], lost: list, approximated: list) -> Ledger:
    """Place every occurrence in `doc` by the writer's entries, and check the invariant.

    `coverage` is the writer's table; `lost` and `approximated` are the report's entries,
    of which only the writer's (`Entry`) count here.
    """
    ledger = Ledger()
    named: dict[Occurrence, list[str]] = {}
    for bucket, entries in (("lost", lost), ("approximated", approximated)):
        for e in entries:
            if isinstance(e, Entry):
                named.setdefault((e.construct, e.where), []).append(bucket)
    found = list(occurrences(doc))
    ledger.total = len(found)
    places = set(found)
    # A reading the writer drops whole is one entry at the reading, which is not itself
    # an occurrence; everything inside it is lost with it.
    ledger.dropped = dropped = [
        w
        for (c, w), b in named.items()
        if c == "alternatives" and (c, w) not in places and "lost" in b
    ]
    for c, w in named:
        if (c, w) not in places and w not in dropped:
            ledger.critical.append(Critical("ledger", c, w, "a writer entry names no occurrence"))
    for occurrence, n in Counter(found).items():
        if n > 1:
            ledger.critical.append(Critical("ledger", *occurrence, f"occurs {n} times"))
    for occurrence in dict.fromkeys(found):
        _place(ledger, occurrence, named.get(occurrence, []), dropped, coverage)
    return ledger


def _place(
    ledger: Ledger,
    occurrence: Occurrence,
    named: list[str],
    dropped: list[str],
    coverage: dict[str, "Support"],
) -> None:
    construct, where = occurrence
    buckets = named + ["lost" for w in dropped if _inside(where, w)]
    if len(buckets) > 1:
        detail = f"in more than one bucket, or named twice: {', '.join(sorted(buckets))}"
        ledger.critical.append(Critical("ledger", construct, where, detail))
    elif buckets:
        ledger.placed[occurrence] = buckets[0]
    elif coverage[construct].level == "full":
        ledger.placed[occurrence] = "carried"
    else:
        level = coverage[construct].level
        detail = f"cannot be placed: the writer's table says {level!r} but no entry names it"
        ledger.critical.append(Critical("ledger", construct, where, detail))


def count_imports(log: ImportLog | None) -> dict[str, int] | None:
    if log is None:
        return None
    return {"lost": len(log.lost), "approximated": len(log.approximated)}


def _inside(path: str, place: str) -> bool:
    """Whether `path` lies strictly inside `place`."""
    return path.startswith(place) and path[len(place) : len(place) + 1] in (".", "[")
