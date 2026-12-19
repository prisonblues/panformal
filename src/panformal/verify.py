"""The strict comparison of two model documents (DECISIONS D20, D22, D25).

`differences` lists the places where two documents differ. `silent` says which of
them no report entry accounts for. The rule for what accounts for a change is strict:
the changed field belongs to the innermost construct whose place (constructs.py)
contains it, and an entry must name that construct at that place. A broad entry around
it, such as `role` at `roles[0]` for a changed `roles[0].sub_class_of`, does not. An And
or Or has no construct of its own; it belongs to its tree's construct. The one
exception is `alternatives`: a reading a format does not carry is lost whole, and an
ambiguous statement a format cannot carry comes back as some other shape of statement,
so an `alternatives` entry accounts for everything in its place except the inside of a
reading, which its own constructs must account for.

Statements, roles and terms are compared by key, not by position, so a statement that
a format adds or drops does not move the ones after it.

The chain tests and the check after every conversion (`convert(..., verify=True)`)
share this one implementation.
"""

import re
from collections.abc import Callable
from functools import cached_property
from typing import TYPE_CHECKING

from .constructs import occurrences
from .model import canonical
from .report import Critical, ImportLog

KEYED = ("statements", "roles", "terms")
Reported = list[tuple[str, str]]  # (construct, place) in the model a leg starts from
Place = tuple[str, str, bool]  # (construct, place, whether constructs.py names it)
TREES = ("rule.scope", "rule.if", "requirements")

if TYPE_CHECKING:
    from .formats import Format


def differences(a: object, b: object, where: str = "") -> list[str]:
    """The paths at which two model documents differ, as loss reports spell them.

    Paths use a's positions. A missing list or object counts as each of its parts.
    """
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for key in [*a, *(k for k in b if k not in a)]:
            path = f"{where}.{key}" if where else key
            present = a.get(key, b.get(key))
            empty = type(present)() if isinstance(present, (list, dict)) else None
            parts = a.get(key, empty), b.get(key, empty)
            if key in KEYED and not where:
                out += _keyed(*parts, path)
            else:
                out += differences(*parts, path)
        return out
    if isinstance(a, list) and isinstance(b, list):
        out = []
        for i in range(max(len(a), len(b))):
            if i >= len(a) or i >= len(b):
                out.append(f"{where}[{i}]")
            else:
                out += differences(a[i], b[i], f"{where}[{i}]")
        return out
    return [] if a == b else [where]


def _keyed(a: list, b: list, where: str) -> list[str]:
    """Differences between two keyed lists: items are matched by key (`matched`)."""
    pairs, dropped, added = matched(a, b, where)
    out = [p for x, y, path in pairs for p in differences(x, y, path)]
    return out + dropped + [f"{where}[+{y['key']}]" for y in added]


def matched(a: list, b: list, where: str) -> tuple[list[tuple[dict, dict, str]], list, list]:
    """Pair the items of two keyed lists: (a's item, b's item, its place in a), then a's
    places left unpaired and b's items left unpaired.

    An item of b with the key of one of a's alternative readings is that reading given
    back as a statement of its own. The items left unmatched on both sides are paired in
    order (a key that changed); an item of b left over after that was added.
    """
    pairs = []
    by_key = {item["key"]: item for item in b}
    readings = _readings(a, where)
    keys_a = {x["key"] for x in a}
    unmatched_b = []
    for item in b:
        if item["key"] in keys_a:
            continue
        if item["key"] in readings:
            reading, path = readings[item["key"]]
            pairs.append((reading, item, path))
        else:
            unmatched_b.append(item)
    unmatched_a = []
    for i, item in enumerate(a):
        if item["key"] in by_key:
            pairs.append((item, by_key[item["key"]], f"{where}[{i}]"))
        else:
            unmatched_a.append(i)
    for i, item in zip(unmatched_a, unmatched_b, strict=False):
        pairs.append((a[i], item, f"{where}[{i}]"))
    dropped = [f"{where}[{i}]" for i in unmatched_a[len(unmatched_b) :]]
    return pairs, dropped, unmatched_b[len(unmatched_a) :]


def _readings(statements: list, where: str) -> dict[str, tuple[dict, str]]:
    """Each alternative reading, by its key, with its place."""
    out = {}
    for i, statement in enumerate(statements):
        for k, alternative in enumerate(statement.get("alternatives", [])):
            reading = alternative["statement"]
            path = f"{where}[{i}].alternatives[{k}].statement"
            out[reading["key"]] = reading, path
    return out


def inside(path: str, place: str) -> bool:
    """Whether a path is the place itself or lies inside it."""
    return path == place or re.match(re.escape(place) + r"[.\[]", path) is not None


def covered(path: str, reported: list[str]) -> bool:
    """Whether a reported place is the path itself or contains it."""
    return any(inside(path, w) for w in reported)


class Leg:
    """One comparison, x to y, that finds the places of each model once (D25).

    `owner` costs only the length of the path it is asked about: the places are indexed
    by their spelling, and the places that can contain a path are its own prefixes that
    end where a field or an index starts. So a comparison stays linear in the size of the
    documents, however many fields changed. `places` finds a model's places; a caller
    comparing a chain of models passes one that remembers them.
    """

    def __init__(self, x: dict, y: dict, places: Callable[[dict], list[Place]] | None = None):
        self.x, self.y = x, y
        self.places = places or _places

    @cached_property
    def _start(self) -> dict[str, list[tuple[str, bool]]]:
        return _by_place(self.places(self.x))

    @cached_property
    def _result(self) -> dict[str, list[tuple[str, bool]]]:
        return _by_place(_translated(self.x, self.y, self.places(self.y)))

    def owner(self, path: str) -> set[tuple[str, str]]:
        """What can account for a changed path: the constructs whose place is the
        innermost one that contains it, each at the nearest place constructs.py gives
        it. They come from the model the leg started with, or, for a field only the
        model read back has, from that model, with its places spelt as the starting
        model's. Both are found only when first needed."""
        candidates = _containing(path)
        for index in ("_start", "_result"):
            by_place = getattr(self, index)
            found = [(c, w, named) for w in candidates for c, named in by_place.get(w, ())]
            if found:
                deepest = max(len(w) for _, w, _ in found)
                constructs = {c for c, w, _ in found if len(w) == deepest}
                nearest = {
                    c: max((w for d, w, n in found if d == c and n), key=len) for c in constructs
                }
                return set(nearest.items())
        return set()

    def silent(self, changed: list[str], reported: Reported) -> list[str]:
        """The changed paths that no entry in `reported` accounts for (`accounted`)."""
        named, changes = set(reported), set(changed)
        alternatives = [w for c, w in reported if c == "alternatives"]
        return [p for p in changed if not self.accounted(p, named, alternatives, changes)]

    def accounted(
        self, path: str, named: set[tuple[str, str]], alternatives: list[str], changed: set[str]
    ) -> bool:
        """Whether an entry (`named`) names a construct that owns the changed path, at
        its place; or an `alternatives` entry (at one of `alternatives`) holds it outside
        any reading (module docstring).

        Where a formula above the path changed its operator (a group of one read back as
        its member, say), what lies below it is compared with a different tree, so the
        entry that accounts for that operator accounts for the path too."""
        if self.owner(path) & named:
            return True
        if any(_whole(path, w) for w in alternatives):
            return True
        above = [m.start() for m in re.finditer(r"[.\[]", path)]
        shapes = [path[:i] + ".op" for i in above if path[:i] + ".op" in changed]
        return any(self.owner(op) & named for op in shapes if op != path)


def _containing(path: str) -> list[str]:
    """Every place that `inside` says contains the path: the path itself, and each of
    its prefixes that a `.` or `[` follows."""
    return [path] + [path[:i] for i, char in enumerate(path) if char in ".["]


def _by_place(places: list[Place]) -> dict[str, list[tuple[str, bool]]]:
    """The constructs at each place, in the order they were found."""
    out: dict[str, list[tuple[str, bool]]] = {}
    for construct, where, named in places:
        out.setdefault(where, []).append((construct, named))
    return out


def _places(doc: dict) -> list[Place]:
    """Every construct's place, and each And or Or inside a condition tree as a place
    of the tree's construct: a junction has no construct of its own, and a change to it
    is a change to the tree's shape."""
    out = [(c, w, True) for c, w in occurrences(doc)]
    for construct, where in occurrences(doc):
        if construct in TREES:
            out += [(construct, w, False) for w in _junctions(_at(doc, where), where)]
    return out


def _junctions(node: dict, where: str) -> list[str]:
    found = [where] if node["op"] in ("and", "or", "xor") else []
    for k, child in enumerate(node.get("formulas", [])):
        found += _junctions(child, f"{where}.formulas[{k}]")
    return found


def _at(doc: object, path: str) -> dict:
    """The value at a place, such as `statements[2].if.formulas[0]`."""
    for name, index in re.findall(r"\.?([A-Za-z_]+)|\[(\d+)\]", path):
        doc = doc[name] if name else doc[int(index)]  # type: ignore[index]
    return doc  # type: ignore[return-value]


def _translated(x: dict, y: dict, y_places: list[Place]) -> list[Place]:
    """The places of y's constructs, with y's keyed items at the places of x's items
    they are compared with (as `differences` compares them)."""
    moved = {}
    for key in KEYED:
        pairs, _, added = matched(x.get(key, []), y.get(key, []), key)
        index = {id(item): i for i, item in enumerate(y.get(key, []))}
        moved |= {f"{key}[{index[id(b)]}]": path for _, b, path in pairs}
        moved |= {f"{key}[{index[id(b)]}]": f"{key}[+{b['key']}]" for b in added}
    out = []
    for construct, where, named in y_places:
        head = re.match(r"^[a-z]+\[\d+\]", where)
        if head and head.group(0) in moved:
            where = moved[head.group(0)] + where[head.end() :]
        out.append((construct, where, named))
    return out


def _whole(path: str, place: str) -> bool:
    """Whether an `alternatives` entry at `place` accounts for `path`: the path is in
    the place and not inside one of its readings, unless the place is that reading."""
    if not inside(path, place):
        return False
    rest = path[len(place) :]
    return re.match(r"\.alternatives\[\d+\]\.statement[.\[]", rest) is None


def silent(models: list[dict], reported: list[Reported]) -> list[list[str]]:
    """For each leg, the places that changed and that its report does not account for.

    Each model's places are found once, though the models between legs are in two."""
    known: dict[int, list[Place]] = {}

    def places(doc: dict) -> list[Place]:
        if id(doc) not in known:
            known[id(doc)] = _places(doc)
        return known[id(doc)]

    out = []
    for x, y, r in zip(models, models[1:], reported, strict=False):
        out.append(Leg(x, y, places).silent(differences(x, y), r))
    return out


def check_written(
    doc: dict, text: str, fmt: "Format", not_carried: Reported
) -> tuple[dict, list[Critical]]:
    """Read a writer's output back and check that every occurrence the ledger marks
    carried is present and equal (DECISIONS D25).

    `fmt` is the target format, which has a reader; `not_carried` is every occurrence
    the ledger placed as approximated or lost, and every reading dropped whole. A
    change that none of them accounts for is a `Critical` failure: the writer's table
    claimed something the writer did not do, or the reader dropped it.
    """
    if fmt.name in ("lean", "json") and "ruleml" not in doc:
        from . import _native, formats

        if formats.builtin(fmt) and _native.verified(doc, fmt.name, text, not_carried):
            return {"done": True, "result": "ok", "read_back_entries": 0}, []
    log = ImportLog(fmt.name)
    if "ruleml" in doc and fmt.name in ("legalruleml", "legalruleml-compact"):
        from .formats.legalruleml._structure import read_structure

        try:
            back = read_structure(text)
        except ValueError as exc:
            return {"done": True, "result": "failed"}, [
                Critical("verify", "ruleml", "ruleml", str(exc))
            ]
        changed = differences(doc, back)
        if changed:
            return {"done": True, "result": "failed"}, [
                Critical("verify", "ruleml", changed[0], "foreign structure changed on read-back")
            ]
        return {"done": True, "result": "ok", "read_back_entries": 0}, []
    source = fmt.coverage_text(text) if fmt.coverage_text else text
    try:
        back = fmt.reader(source, log)
    except ValueError as exc:
        detail = f"the {fmt.name} reader refused the output: {exc}"
        return {"done": True, "result": "failed"}, [Critical("verify", "document", "", detail)]
    x = canonical(doc)
    leg = Leg(x, back)
    unaccounted = leg.silent(differences(x, back), not_carried)
    critical = [_carried_changed(path, leg, fmt.name) for path in unaccounted]
    result = {"done": True, "result": "failed" if critical else "ok"}
    result["read_back_entries"] = len(log.lost) + len(log.approximated)
    return result, critical


def _carried_changed(path: str, leg: "Leg", name: str) -> Critical:
    owners = sorted(leg.owner(path))
    construct = ", ".join(c for c, _ in owners) or "(no construct)"
    where = owners[0][1] if owners else path
    detail = f"marked carried, but {path} differs when the {name} output is read back"
    return Critical("verify", construct, where, detail)
