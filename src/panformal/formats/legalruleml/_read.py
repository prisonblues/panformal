"""Read LegalRuleML Core 1.0, in either serialization, into a model document.

The input is first made compact by deleting the tags of skippable edges (spec 3.8),
which is a no-op on compact input, so the rest of the reader sees one form. A document
that claims the panformal profile (root typed pf:Document) is checked against the
profile's conformance rules and then read exactly, by `_read_profile`. Any other
LegalRuleML is read from its standard elements as DECISIONS D7, D19 and D21 describe,
by `_read_foreign`. Whatever either reader cannot carry goes into the import log
(DECISIONS D21): a strict log refuses it instead.
"""

from typing import TYPE_CHECKING

from ... import vocab
from ...report import ImportEntry, ImportLog, ImportRefused
from ._read_foreign import read_foreign
from ._read_profile import read_profile
from ._xml import compactify, locations, parse

if TYPE_CHECKING:
    from lxml.etree import _Element

PROFILE_RULE = "panformal profile"


def read(text: str, log: ImportLog | None = None) -> dict:
    log = log if log is not None else ImportLog("legalruleml", strict=True)
    original = parse(text)
    if original.get("type") == vocab.DOCUMENT:
        compact, broken = _check_claimed_profile(original, log)
        try:
            return read_profile(compact)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
            if not broken:
                raise
            raise ValueError(f"cannot read a document that breaks the profile: {exc!r}") from None
    from ._structure import attached, preserve

    if attached(original):
        from ._read_foreign import _refuse_defeaters

        _refuse_defeaters(original)
        return preserve(original)
    places = locations(original)
    return read_foreign(compactify(original), text, log, places)


def _check_claimed_profile(original: "_Element", log: ImportLog) -> tuple["_Element", bool]:
    """A document that claims the profile is held to it (DECISIONS D21). Returns its
    compact form (the check makes `original` compact in place) and whether it broke a
    rule.

    In strict mode any broken rule refuses the document, with every rule it breaks.
    Otherwise each broken rule is a loss: the reader goes on, and what it makes of the
    part that breaks the rule is not what the profile says it means.
    """
    from ._check import checked

    issues, compact = checked(original)
    if not issues:
        return compact, False
    entries = [
        ImportEntry(
            f"{PROFILE_RULE} {i.message.split(':')[0]}",
            i.where or "the document",
            f"{i.message.split(': ', 1)[-1]}; the reader went on, so this part may not mean "
            "what the profile says",
        )
        for i in issues
    ]
    if log.strict:
        raise ImportRefused(log.source_format, [("lost", e) for e in entries])
    log.lost.extend(entries)
    log.nonconforming = True
    return compact, True
