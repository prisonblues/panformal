"""Pieces of the panformal profile (docs/PROFILE.md) that the writer, reader and
checker share: quote selectors, the key scheme, and the time item slots.
"""

import re
from functools import lru_cache
from urllib.parse import quote as _encode
from urllib.parse import unquote

from ... import vocab

# A quote is the fragment of its source's IRI, in the W3C Selectors and States syntax
# (Working Group Note, 23 February 2017, section 5): `#selector(type=...,exact=...)`.
# Every character but the RFC 3986 unreserved ones is percent-encoded, so the IRI
# is the same bytes every time and no comma or '=' in a quote can break it.
SELECTOR = re.compile(r"^(?P<source>[^#]+)#selector\((?P<body>[^()]*)\)$")
SELECTOR_KEYS = ("type", "exact", "prefix")

# Statement parts are keyed `<kind>-<path>-<statement key>`; the path never holds a
# hyphen. Time items and relations carry their position in the path.
TIME_KEY = re.compile(r"^(?:ti|tc)-(\d+)-")
RELATION_KEY = re.compile(r"^re-(\d+)(?:\.(\d+))?-(.+)$")

# Time item slots, in the order the writer puts them.
TIME_SLOTS = (
    vocab.HAS_DURATION,
    vocab.COMPARATOR,
    vocab.HAS_BEGINNING,
    vocab.BEGINNINGS,
    vocab.CONFORMS_TO,
    vocab.QUALIFIER,
    vocab.IN_XSD_DATE,
)
TIME_KIND_OF = {iri: kind for kind, iri in vocab.TIME_KINDS.items()}
PRESUMPTION_OF = {iri: kind for kind, iri in vocab.PRESUMPTIONS.items()}
BEGINNING_OP_OF = {iri: op for op, iri in vocab.BEGINNING_OPS.items()}
OUTCOME_OF = {iri: name for name, iri in vocab.OUTCOMES.items()}
UNIT_OF = {iri: unit for unit, iri in vocab.UNITS.items()}
CONVENTION_OF = {iri: name for name, iri in vocab.CONVENTIONS.items()}
REGISTER_PREDICATES = frozenset(
    {
        vocab.CONFORMS_TO,
        vocab.TITLE,
        vocab.LANGUAGE,
        vocab.VERSION_DATE,
        vocab.LABEL,
        vocab.SUB_CLASS_OF,
        vocab.IS_DEFINED_BY,
        vocab.DERIVED_BASE,
        vocab.RDF_TYPE,
    }
)


# Provision IRIs the profile derives from an act's IRI and a citation (PROFILE.md 4).
# ELI subdivisions of an EU act as published in the Official Journal: an article, or a
# numbered paragraph of one (`.../art_1/par_2/oj`, the Publications Office's example).
# legislation.gov.uk identifier URIs of a section, regulation or article and its
# numbered parts, as each provision's IdURI in the publisher's XML gives them
# (`.../id/ukpga/2015/15/section/24/1/a`). Any other citation gives none.
_ELI_ACT = re.compile(r"^(http://data\.europa\.eu/eli/[a-z_]+/\d{4}/\d+)/oj$")
_ELI_CITATION = re.compile(r"^Article (\d+)(?:\((\d+)\))?$")
_UK_ACT = re.compile(r"^http://www\.legislation\.gov\.uk/id/[a-z]+/\d{4}/\d+$")
_UK_CITATION = re.compile(r"^(section|regulation|article) (\d+[A-Z]*)((?:\([0-9A-Za-z]+\))*)$")


def provision_iri(act: str, ref_id: str | None) -> str | None:
    """The IRI of the provision `ref_id` of `act`, where the profile derives one."""
    if not ref_id:
        return None
    eli, cited = _ELI_ACT.match(act), _ELI_CITATION.match(ref_id)
    if eli and cited:
        paragraph = f"/par_{cited.group(2)}" if cited.group(2) else ""
        return f"{eli.group(1)}/art_{cited.group(1)}{paragraph}/oj"
    cited = _UK_CITATION.match(ref_id)
    if _UK_ACT.match(act) and cited:
        parts = "".join(f"/{p}" for p in re.findall(r"\(([0-9A-Za-z]+)\)", cited.group(3)))
        return f"{act}/{cited.group(1)}/{cited.group(2)}{parts}"
    return None


def selector(source: str, quote: str, prefix: str | None = None) -> str:
    """The IRI of `quote` in `source`, with the words before it if they are needed."""
    parts = [f"type={vocab.TEXT_QUOTE_SELECTOR}", f"exact={_encode(quote, safe='')}"]
    if prefix:
        parts.append(f"prefix={_encode(prefix, safe='')}")
    return f"{source}#selector({','.join(parts)})"


def parse_selector(iri: str) -> dict | None:
    """{system_source, quote[, prefix]} from a selector IRI, or None if it is not one.

    The checker and the reader parse each quote's IRI several times, so the parse is
    cached (`_selector`); each call gets a dict of its own."""
    parsed = _selector(iri)
    return None if parsed is None else dict(parsed)


@lru_cache(maxsize=4096)
def _selector(iri: str) -> tuple[tuple[str, str], ...] | None:
    """parse_selector's fields, as a tuple of pairs, so the cache holds nothing that a
    caller could change."""
    match = SELECTOR.match(iri)
    if match is None:
        return None
    fields = {}
    for part in match.group("body").split(","):
        key, _, value = part.partition("=")
        fields[key] = unquote(value)
    if fields.get("type") != vocab.TEXT_QUOTE_SELECTOR or "exact" not in fields:
        return None
    if set(fields) - set(SELECTOR_KEYS):
        return None
    link = [("system_source", match.group("source")), ("quote", fields["exact"])]
    if "prefix" in fields:
        link.append(("prefix", fields["prefix"]))
    return tuple(link)


def part_iri(base: str, key: str) -> str:
    return f"{base}#{key}"


def decimal(value: int | float) -> str:
    """An xs:decimal for a model number: an int stays whole, a float keeps its point."""
    if isinstance(value, int):
        return str(value)
    from decimal import Decimal

    text = format(Decimal(repr(value)), "f")
    return text if "." in text else f"{text}.0"


def number(text: str) -> int | float:
    return float(text) if "." in text else int(text)
