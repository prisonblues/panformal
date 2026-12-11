"""panformal's internal model: a reading of legal rules as plain dicts and lists.

The model is the content of a panformal profile document (docs/PROFILE.md). Its
canonical form for storage and exchange is that LegalRuleML document (D14). As JSON it
is also the published `json` format, for programs (D15); `load` and `dump` read and
write that JSON, and schema.json is its published schema.
"""

import json

from .. import vocab
from ._canonical import canonical
from ._validate import SCHEMA, InvalidDocument, Issue, check, cycles, is_external, validate

VERSION = vocab.PROFILE_VERSION

__all__ = [
    "SCHEMA",
    "VERSION",
    "InvalidDocument",
    "Issue",
    "canonical",
    "check",
    "cycles",
    "dump",
    "is_external",
    "load",
    "locate",
    "validate",
]


def load(text: str) -> dict:
    """Parse a model document from JSON. It is not validated; call `check` for that."""
    return json.loads(text)


def dump(doc: object) -> str:
    """The model as JSON: two-space indent, UTF-8 text kept as is, a final newline."""
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def locate(link: dict, text: str) -> tuple[int, int]:
    """The character offsets of a source link's quote in its provision's `text`.

    The model does not store offsets: they follow from the quote, and from its
    `prefix` when the quote occurs more than once. Raises ValueError unless the
    quote (after its prefix, if any) occurs exactly once.
    """
    prefix = link.get("prefix", "")
    needle = prefix + link["quote"]
    first = text.find(needle)
    if first < 0 or text.find(needle, first + 1) >= 0:
        found = "does not occur" if first < 0 else "occurs more than once"
        raise ValueError(f"the quote {link['quote']!r} {found} in the provision")
    start = first + len(prefix)
    return start, start + len(link["quote"])
