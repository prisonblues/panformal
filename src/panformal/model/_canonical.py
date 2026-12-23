"""The canonical form of a model document: one spelling for each meaning.

Optional fields that are null, empty or false-by-default are dropped, and every
object's keys follow the schema's order. Two documents that mean the same thing then
dump to the same JSON, which is what the LegalRuleML reader gives back.
"""

import math
from decimal import Decimal

DOCUMENT = ("profile_version", "base", "primary_source", "roles", "terms", "statements")
LEGAL_SOURCE = ("same_as", "title", "version_date", "language")
LINK = ("system_source", "ref_id", "quote", "prefix")
ROLE = ("key", "label", "sub_class_of", "source")
TERM = ("key", "label", "is_defined_by", "source")
STATEMENT = (
    "key", "description", "modality", "paraphrase", "presumption", "bearer", "auxiliary_party",
    "action", "object", "scope", "if", "closed", "requirements", "times", "relations", "question",
    "alternatives", "source", "jurisdiction",
)  # fmt: skip
PRESUMPTION = ("kind", "burden", "source")
TEXT = ("text", "source")
ATOM = ("op", "kind", "rel", "target", "outcome", "source")
JUNCTION = ("op", "formulas")
TIME = (
    "kind", "paraphrase", "duration", "comment", "comparator", "has_beginning", "beginnings",
    "conforms_to", "qualifier", "date", "source",
)  # fmt: skip
BEGINNINGS = ("op", "events")
DURATION = ("numeric_duration", "unit_type")
RELATION = ("type", "target", "inferred", "source")
ALTERNATIVE = ("primary", "answer", "statement")
# Fields whose null is meaningful: the schema requires them.
NULLABLE = {"modality", "bearer", "duration"}


def canonical(doc: dict) -> dict:
    """A copy of a valid document in canonical form."""
    out = _pick(doc, DOCUMENT)
    out["primary_source"] = _pick(doc["primary_source"], LEGAL_SOURCE)
    for field, convert in (("roles", _role), ("terms", _term)):
        if field in out:
            out[field] = [convert(item) for item in out[field]]
    out["statements"] = [_statement(s) for s in doc["statements"]]
    if "ruleml" in doc:
        out["ruleml"] = _ordered(doc["ruleml"])
    return out


def _ordered(value):
    """Order arbitrary expanded names deterministically, retaining argument order."""
    if isinstance(value, dict):
        return {k: _ordered(value[k]) for k in sorted(value)}
    if isinstance(value, list):
        return [_ordered(v) for v in value]
    return value


def _pick(value: dict, order: tuple[str, ...]) -> dict:
    out = {}
    for key in order:
        if key not in value:
            continue
        item = value[key]
        if item is None and key not in NULLABLE:
            continue
        if item in ([], {}) or (key == "closed" and item is False):
            continue
        out[key] = item
    return out


def _link(link: dict | None) -> dict | None:
    return None if link is None else _pick(link, LINK)


def _role(role: dict) -> dict:
    out = _pick(role, ROLE)
    if "source" in out:
        out["source"] = _link(out["source"])
    return out


def _term(term: dict) -> dict:
    out = _pick(term, TERM)
    for field in ("is_defined_by", "source"):
        if field in out:
            out[field] = _link(out[field])
    return out


def _statement(statement: dict) -> dict:
    out = _pick(statement, STATEMENT)
    if "presumption" in out:
        out["presumption"] = _with_source(out["presumption"], PRESUMPTION)
    for field in ("action", "object"):
        if field in out:
            out[field] = _text(out[field])
    for field in ("scope", "if", "requirements"):
        if field in out:
            out[field] = _formula(out[field])
    if "times" in out:
        out["times"] = [_time(item) for item in out["times"]]
    if "relations" in out:
        out["relations"] = [_with_source(r, RELATION) for r in out["relations"]]
    if "alternatives" in out:
        out["alternatives"] = [_alternative(a) for a in out["alternatives"]]
    out["source"] = _link(out["source"])
    return out


def _text(value: dict) -> dict:
    return _with_source(value, TEXT)


def _with_source(value: dict, order: tuple[str, ...]) -> dict:
    out = _pick(value, order)
    if "source" in out:
        out["source"] = _link(out["source"])
    return out


def _formula(node: dict) -> dict:
    if node["op"] == "atom":
        return _with_source(node, ATOM)
    out = _pick(node, JUNCTION)
    out["formulas"] = [_formula(child) for child in node["formulas"]]
    return out


def _time(item: dict) -> dict:
    out = _with_source(item, TIME)
    if out.get("duration"):
        duration = _pick(out["duration"], DURATION)
        value = duration["numeric_duration"]
        if isinstance(value, float) and math.isfinite(value):
            exact = Decimal(repr(value))
            if exact == exact.to_integral_value():
                duration["numeric_duration"] = int(exact)
        out["duration"] = duration
    if "beginnings" in out:
        out["beginnings"] = _pick(out["beginnings"], BEGINNINGS)
    return out


def _alternative(alternative: dict) -> dict:
    out = _pick(alternative, ALTERNATIVE)
    out["statement"] = _statement(out["statement"])
    return out
