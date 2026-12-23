"""Check a model document: first against the JSON Schema, then for consistency.

The schema checks shape. The consistency checks are what a schema cannot say: keys
are unique, targets resolve, the role hierarchy has no cycle, and an ambiguous
statement has exactly one primary alternative. An override cycle is valid but
reported as a warning, because the model represents conflicts rather than resolving
them.
"""

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from functools import cache
from importlib.resources import files
from typing import TYPE_CHECKING, Literal

from .. import _native
from ..vocab import JSON_SCHEMA_ID

if TYPE_CHECKING:
    from jsonschema import Draft202012Validator

SCHEMA: dict = {
    "$id": JSON_SCHEMA_ID,
    **json.loads(files("panformal.model").joinpath("schema.json").read_text("utf-8")),
}


@dataclass(frozen=True)
class Issue:
    level: Literal["error", "warning"]
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level}: {self.where or '(document)'}: {self.message}"


class InvalidDocument(ValueError):
    """Raised when a document has errors. `issues` lists all of them."""

    def __init__(self, issues: list[Issue]):
        self.issues = issues
        errors = [i for i in issues if i.level == "error"]
        super().__init__(f"{len(errors)} error(s); first: {errors[0]}")


@cache
def _validator() -> "Draft202012Validator":
    from jsonschema import Draft202012Validator

    return Draft202012Validator(SCHEMA)


def validate(doc: object) -> list[Issue]:
    """Return every problem with `doc`. An empty list means it is valid."""
    if _native.is_clean(doc):
        return []
    schema_issues = [
        Issue("error", format_path(e.absolute_path), e.message)
        for e in sorted(_validator().iter_errors(doc), key=lambda e: list(map(str, e.path)))
    ]
    if schema_issues:
        return schema_issues
    issues = _Consistency(doc).check()
    if "ruleml" in doc and not any(i.level == "error" for i in issues):
        from ..formats.legalruleml._structure import check_structure

        try:
            check_structure(doc)
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            issues.append(Issue("error", "ruleml", str(exc)))
    return issues


def check(doc: object) -> None:
    """Raise InvalidDocument if `doc` has any errors."""
    issues = validate(doc)
    if any(i.level == "error" for i in issues):
        raise InvalidDocument(issues)


def format_path(path) -> str:
    out = ""
    for part in path:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else part)
    return out


def is_external(ref: str) -> bool:
    return ":" in ref


# Characters XML 1.0 forbids, which no statute text needs: C0 controls other than
# tab, newline and carriage return, lone surrogates, and U+FFFE and U+FFFF.
_ILLEGAL_CHARACTER = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*")


def _is_calendar_date(text: str) -> bool:
    if len(text) != 10:
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


class _Consistency:
    def __init__(self, doc: dict):
        self.doc = doc
        self.issues: list[Issue] = []
        self.modality: dict[str, str | None] = {}  # of each statement with content
        self.statements = self._statement_ids()
        self.roles = {r["key"]: i for i, r in enumerate(doc.get("roles", []))}

    def check(self) -> list[Issue]:
        version_date = self.doc["primary_source"].get("version_date")
        if version_date is not None and not _is_calendar_date(version_date):
            self._error("primary_source.version_date", f"{version_date!r} is not a real date")
        self._unique("roles", self.doc.get("roles", []))
        self._unique("terms", self.doc.get("terms", []))
        self._role_hierarchy()
        for i, statement in enumerate(self.doc["statements"]):
            self._statement(statement, f"statements[{i}]")
        self._override_cycles()
        self._characters(self.doc, "")
        self._iris(self.doc, "")
        return self.issues

    def _iris(self, value: object, where: str) -> None:
        """The base and every source are absolute IRIs, and some may not have a fragment.

        A part's IRI is the base, '#' and its key, and a quote's selector is the fragment
        of its source's IRI, so neither the base nor a quoted source may have one.
        """
        if isinstance(value, dict):
            for key, child in value.items():
                path = f"{where}.{key}" if where else key
                if key in ("base", "system_source", "same_as") and isinstance(child, str):
                    whole = key == "base" or "quote" in value
                    bad = (
                        ":" not in child
                        or any(c.isspace() for c in child)
                        or (whole and "#" in child)
                    )
                    if bad:
                        rule = "an absolute IRI" + (" without a fragment" if whole else "")
                        self._error(path, f"{child!r} is not {rule}")
                else:
                    self._iris(child, path)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                self._iris(child, f"{where}[{i}]")

    def _characters(self, value: object, where: str) -> None:
        """Strings must be text that every target can hold: no control characters."""
        if isinstance(value, str):
            if match := _ILLEGAL_CHARACTER.search(value):
                code = f"U+{ord(match.group()):04X}"
                self._error(where or "$", f"a string holds the control character {code}")
        elif isinstance(value, dict):
            for key, child in value.items():
                self._characters(child, f"{where}.{key}" if where else key)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                self._characters(child, f"{where}[{i}]")

    def _error(self, where: str, message: str) -> None:
        self.issues.append(Issue("error", where, message))

    def _warning(self, where: str, message: str) -> None:
        self.issues.append(Issue("warning", where, message))

    def _statement_ids(self) -> dict[str, str]:
        seen: dict[str, str] = {}

        def add(statement: dict, where: str) -> None:
            key = statement["key"]
            if not _ID.fullmatch(key):
                self._error(f"{where}.key", f"key {key!r} is not a valid id")
            if key in seen:
                self._error(f"{where}.key", f"duplicate statement key {key!r}")
            seen.setdefault(key, where)
            if "alternatives" not in statement:
                self.modality.setdefault(key, statement["modality"])
            for k, alternative in enumerate(statement.get("alternatives", [])):
                add(alternative["statement"], f"{where}.alternatives[{k}].statement")

        for i, statement in enumerate(self.doc["statements"]):
            add(statement, f"statements[{i}]")
        return seen

    def _unique(self, field: str, items: list[dict]) -> None:
        seen: set[str] = set()
        for i, item in enumerate(items):
            key = item["key"]
            if not _ID.fullmatch(key):
                self._error(f"{field}[{i}].key", f"key {key!r} is not a valid id")
            if key in seen:
                self._error(f"{field}[{i}].key", f"duplicate key {key!r}")
            seen.add(key)

    def _role_hierarchy(self) -> None:
        roles = self.doc.get("roles", [])
        parent_of = {r["key"]: r.get("sub_class_of") for r in roles}
        for i, role in enumerate(roles):
            parent = role.get("sub_class_of")
            if parent is not None and parent not in parent_of:
                self._error(f"roles[{i}].sub_class_of", f"unknown role {parent!r}")
                continue
            seen = {role["key"]}
            while parent is not None:
                if parent in seen:
                    self._error(f"roles[{i}].sub_class_of", "role hierarchy has a cycle")
                    break
                seen.add(parent)
                parent = parent_of.get(parent)

    def _statement(self, statement: dict, where: str) -> None:
        alternatives = statement.get("alternatives")
        if alternatives is not None:
            self._alternatives(alternatives, where)
            return
        for field in ("bearer", "auxiliary_party"):
            role = statement.get(field)
            if role is not None and role not in self.roles:
                self._error(f"{where}.{field}", f"unknown role {role!r}")
        if "presumption" in statement:
            self._presumption(statement, f"{where}.presumption")
        if statement.get("closed") and not statement.get("if"):
            self._error(f"{where}.closed", "a closed rule needs an if-part")
        for j, item in enumerate(statement.get("times", [])):
            if "date" in item and not _is_calendar_date(item["date"]):
                self._error(f"{where}.times[{j}].date", f"{item['date']!r} is not a real date")
            duration = item.get("duration")
            if (
                duration
                and isinstance(duration["numeric_duration"], float)
                and not math.isfinite(duration["numeric_duration"])
            ):
                self._error(
                    f"{where}.times[{j}].duration.numeric_duration",
                    "duration must be a finite number",
                )
        for field in ("scope", "if", "requirements"):
            if statement.get(field):
                self._formula(statement[field], f"{where}.{field}")
        for j, relation in enumerate(statement.get("relations", [])):
            rel_where = f"{where}.relations[{j}]"
            self._target(relation["target"], f"{rel_where}.target")
            if relation["target"] == statement["key"]:
                self._error(f"{rel_where}.target", "a statement cannot relate to itself")
            if not relation["inferred"] and "quote" not in relation.get("source", {}):
                self._error(rel_where, "a relation the text states needs a source quote")

    def _presumption(self, statement: dict, where: str) -> None:
        """A duty is not presumed. What a constitutive statement establishes may be."""
        burden = statement["presumption"].get("burden")
        if statement["modality"] is not None:
            self._error(where, "only a constitutive statement can be a presumption")
        if burden is None:
            return
        if burden not in self.roles:
            self._error(f"{where}.burden", f"unknown role {burden!r}")
        if statement["presumption"]["kind"] != "rebuttable":
            self._error(f"{where}.burden", "only a rebuttable presumption has a burden")

    def _alternatives(self, alternatives: list[dict], where: str) -> None:
        primaries = sum(1 for a in alternatives if a["primary"])
        if primaries != 1:
            message = f"needs exactly one primary alternative, has {primaries}"
            self._error(f"{where}.alternatives", message)
        for k, alternative in enumerate(alternatives):
            self._statement(alternative["statement"], f"{where}.alternatives[{k}].statement")

    def _formula(self, node: dict, where: str) -> None:
        if node["op"] == "atom":
            if node["kind"] == "holds":
                self._target(node["target"], f"{where}.target")
            if "outcome" in node:
                self._outcome(node, where)
            return
        for k, child in enumerate(node["formulas"]):
            self._formula(child, f"{where}.formulas[{k}]")

    def _outcome(self, node: dict, where: str) -> None:
        """A step ends only if there is something to do, and only a duty is broken. These
        are warnings: a format without modalities gives every statement back as
        constitutive (Catala), and that must stay readable."""
        target, outcome = node["target"], node["outcome"]
        if target not in self.modality:
            return  # another document's provision, or an ambiguous statement
        modality = self.modality[target]
        if modality is None:
            self._warning(
                f"{where}.outcome", f"{target!r} is constitutive: nothing in it is {outcome}"
            )
        elif modality == "permission" and outcome == "breached":
            self._warning(f"{where}.outcome", f"{target!r} is a permission, which nobody breaches")

    def _target(self, target: str, where: str) -> None:
        if not is_external(target) and target not in self.statements:
            self._error(where, f"unresolved target {target!r} (not a statement key or a URI)")

    def _override_cycles(self) -> None:
        edges: dict[str, list[str]] = {}
        for sid in self.statements:
            edges.setdefault(sid, [])
        for statement, _ in self._all_statements():
            for relation in statement.get("relations", []):
                if relation["type"] == "override" and relation["target"] in self.statements:
                    edges[statement["key"]].append(relation["target"])
        for cycle in cycles(edges):
            members = ", ".join(cycle)
            where = self.statements[cycle[0]]
            message = f"overrides form a cycle among {members}: a conflict, left unresolved"
            self._warning(where, message)

    def _all_statements(self):
        def walk(statement: dict):
            yield statement, None
            for alternative in statement.get("alternatives", []):
                yield from walk(alternative["statement"])

        for statement in self.doc["statements"]:
            yield from walk(statement)


def cycles(edges: dict[str, list[str]]) -> list[list[str]]:
    """Return the groups of statements that override each other in a cycle.

    Each group is a strongly connected component with more than one member, found
    with Tarjan's algorithm (linear in the number of overrides). Groups and their
    members are sorted, so the output is stable.
    """
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    groups: list[list[str]] = []

    for root in sorted(edges):
        if root in index:
            continue
        work = [(root, iter(edges[root]))]
        index[root] = low[root] = len(index)
        stack.append(root)
        on_stack.add(root)
        while work:
            node, children = work[-1]
            child = next(children, None)
            if child is None:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index[node]:
                    group = []
                    while True:
                        member = stack.pop()
                        on_stack.discard(member)
                        group.append(member)
                        if member == node:
                            break
                    if len(group) > 1:
                        groups.append(sorted(group))
            elif child not in index:
                index[child] = low[child] = len(index)
                stack.append(child)
                on_stack.add(child)
                work.append((child, iter(edges[child])))
            elif child in on_stack:
                low[node] = min(low[node], index[child])
    return sorted(groups)
