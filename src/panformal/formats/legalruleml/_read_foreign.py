"""Read LegalRuleML that is not a panformal profile document (DECISIONS D7, D19, D21).

The reader works from the standard elements alone and fills the fields the model
requires as D7 describes. It sees the compact form: `read` in `_read` deletes the
tags of skippable edges first (spec 3.8). Whatever it cannot carry, or carries only in
an approximate form, it logs with its place in the input (D21); a strict log refuses.
"""

import base64
import hashlib
import re
from copy import deepcopy
from typing import TYPE_CHECKING

from ... import vocab
from ...model import VERSION, canonical
from ...report import ImportLog
from ._profile import RELATION_KEY
from ._xml import LRML, RULEML, XML_BASE, local_name, lrml, namespace, ruleml

if TYPE_CHECKING:
    from lxml.etree import _Element

KINDS = {
    "Obligation": "obligation",
    "Prohibition": "prohibition",
    "Permission": "permission",
    "Right": "right",
}
STATEMENT_TAGS = ("PrescriptiveStatement", "ConstitutiveStatement", "PenaltyStatement")
ANNOTATIONS = ("Comment", "Paraphrase")


def read_foreign(
    root: "_Element", text: str, log: ImportLog, places: dict["_Element", str]
) -> dict:
    """A model document from a compact LegalRuleML tree, parsed from `text`.

    `places` gives each element's place in the input as written, for the log.
    """
    _refuse_defeaters(root)
    _resolve_references(root)
    return canonical(_Reader(root, _digest(text), _Log(log, places)).document())


# LegalRuleML elements with no model form. Each occurrence is logged as lost.
UNCARRIED = {
    "FactualStatement": "a statement of fact; the model holds rules, not facts",
    "Authority": "the authority that endorses a norm has no model field",
    "Jurisdiction": "a jurisdiction is read only from a panformal profile document",
    "Agent": "an agent has no model field",
    "Figure": "a figure (an agent's function) has no model field",
    "Reference": "a reference by a non-IRI identifier is read only as a LegalReference",
    "appliesStrength": "a strength applied by a Context: the model has no rule strength",
    "appliesModality": "a modality applied by a Context has no model form",
}


# (construct, statement key, path in the statement): see _Log.
At = tuple[str | None, str, str] | None


class _Log:
    """The import log, with each element's place in the input and, once the document is
    assembled, the place in the model where what was read lands (DECISIONS D22).

    Entries wait until the document is built, so a refusal comes before any of them and
    each can name its statement's final place. `at` is (construct, statement key, path
    within the statement); a construct of None is the statement's own kind.
    """

    def __init__(self, log: ImportLog, places: dict["_Element", str]):
        self.log, self.places = log, places
        self.pending: list[tuple[str, str, str, str, At]] = []
        self.current = ""  # the model key of the statement being read

    def where(self, node: "_Element") -> str:
        found = self.places.get(node)
        return found or f"line {node.sourceline}, a copy made for keyref {node.get('keyref')}"

    def statement(self, construct: str | None = None, path: str = ".modality") -> At:
        """A place in the statement being read."""
        return (construct, self.current, path) if self.current else None

    def lose(self, node: "_Element", detail: str, at: At = None) -> None:
        self.pending.append(("lose", _name(node), self.where(node), detail, at))

    def approximate(self, node: "_Element", detail: str, at: At = None) -> None:
        self.pending.append(("approximate", _name(node), self.where(node), detail, at))

    def flush(self, statements: list[dict]) -> None:
        """Log every entry, with its model place where the statement is in the model."""
        found = _statement_places(statements)
        for level, construct, where, detail, at in self.pending:
            model = None
            if at is not None and at[1] in found:
                place, kind = found[at[1]]
                model = (at[0] or kind, place + at[2])
            getattr(self.log, level)(construct, where, detail, model)
        self.pending = []


def _statement_places(statements: list[dict]) -> dict[str, tuple[str, str]]:
    """Each statement's key -> its place in the model and the construct of its kind."""
    out = {}
    for i, statement in enumerate(statements):
        readings = [(statement, f"statements[{i}]")] + [
            (alt["statement"], f"statements[{i}].alternatives[{k}].statement")
            for k, alt in enumerate(statement.get("alternatives", []))
        ]
        for reading, place in readings:
            out[reading["key"]] = (place, reading.get("modality") or "constitutive_statement")
    return out


def _name(node: "_Element") -> str:
    prefix = {LRML: "lrml", RULEML: "ruleml"}.get(namespace(node), "")
    return f"{prefix}:{local_name(node)}" if prefix else str(node.tag)


def _digest(text: str) -> str:
    """A named-information URI (RFC 6920) for the text read, when nothing names its source."""
    raw = hashlib.sha256(text.encode("utf-8")).digest()
    return "ni:///sha-256;" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _refuse_defeaters(root: "_Element") -> None:
    """A defeater only blocks the opposite of its head and never concludes it (4.2.1).

    The model has no such statement: reading one as an ordinary statement would assert
    its head. DefeasibleStrength and StrictStrength are read as nothing (DECISIONS D19).
    """
    prefixes = {n.get("pre"): n.get("refID") for n in root.iter(lrml("Prefix"))}
    for node in root.iter(lrml("Defeater"), ruleml("Rule"), lrml("appliesStrength")):
        iri = node.get("iri", "")
        prefix, _, suffix = iri.partition(":")
        if prefix in prefixes and prefixes[prefix]:
            iri = prefixes[prefix] + suffix
        if (
            local_name(node) == "Defeater"
            or node.get("strength") == "defeater"
            or iri == vocab.LRML_VOCAB + "Defeater"
        ):
            raise ValueError(
                "a defeater (lrml:Defeater, @strength='defeater' or a Context or Association "
                "that applies the strength lrmlv:Defeater) has no model form: it blocks a "
                "conclusion without stating one"
            )


def _resolve_references(root: "_Element") -> None:
    """Resolve @keyref on RuleML nodes and deontic operators (5.12).

    An element whose only attribute is @keyref and which has no content stands for a
    copy of the construct with that key. One with attributes or content of its own is
    a merger: "a new syntactic construct that is based on the referenced construct,
    modified by the attributes and/or content of the parent" (`_merge`). A keyref on an
    edge, a Bearer, a Violation or a statement is a link, not a copy.
    """
    keyed = {_keyref(n.get("key")): n for n in root.iter() if n.get("key")}
    for _ in range(len(keyed) + 1):
        pending = [n for n in root.iter() if _is_copy(n)]
        if not pending:
            return
        for node in pending:
            target = keyed.get(_keyref(node.get("keyref")))
            if target is None or target in node.iterancestors():
                raise ValueError(f"cannot resolve keyref {node.get('keyref')!r}")
            if any(_is_copy(n) for n in target.iter()):
                continue  # resolve what it names first
            copy = _copy(target) if _is_bare_reference(node) else _merge(node, target)
            copy.tail = node.tail
            node.getparent().replace(node, copy)
            if node.get("key"):
                keyed[_keyref(node.get("key"))] = copy
    raise ValueError("keyref references form a cycle")


def _is_copy(node: "_Element") -> bool:
    """A RuleML node or a deontic operator whose @keyref asks for a copy or a merger."""
    if not isinstance(node.tag, str) or not node.get("keyref"):
        return False
    if namespace(node) == RULEML:
        return local_name(node)[:1].isupper()
    return namespace(node) == LRML and local_name(node) in KINDS


def _is_bare_reference(node: "_Element") -> bool:
    content = len(node) or (node.text or "").strip()
    return not content and list(node.attrib) == ["keyref"]


def _copy(target: "_Element") -> "_Element":
    """A copy of a construct without its keys, so that no key is defined twice."""
    copy = deepcopy(target)
    for node in copy.iter():
        if isinstance(node.tag, str):
            node.attrib.pop("key", None)
    return copy


# The children of a compact ruleml:Rule are all edges, in this order (lrml-compact.xsd).
_RULE_EDGES = (
    lrml("Comment"),
    lrml("Paraphrase"),
    lrml("hasStrength"),
    ruleml("if"),
    ruleml("then"),
)


def _merge(node: "_Element", target: "_Element") -> "_Element":
    """A merger (5.12): the referenced construct, modified by the node's own parts.

    Read edge by edge, as the OASIS examples use it (example 3, "Constitutive Statement
    2. with referenced body"): a Rule takes each edge it states and keeps the referenced
    Rule's other edges, and an Atom that states only its Rel keeps the referenced Atom's
    arguments. The node's attributes replace the referenced ones. Any other merger is
    refused: 5.12 does not say how content modifies a construct beyond that.
    """
    own = [c for c in node if isinstance(c.tag, str)]
    if (node.text or "").strip() or node.tag != target.tag:
        raise _merger_error(node)
    merged = _copy(target)
    for name, value in node.attrib.items():
        if name != "keyref":
            merged.set(name, value)
    kept = [c for c in merged if isinstance(c.tag, str)]  # not XML comments
    if _is(node, RULEML, "Rule") and all(c.tag in _RULE_EDGES for c in own + kept):
        stated = {c.tag for c in own}
        children = [c for c in kept if c.tag not in stated] + [deepcopy(c) for c in own]
        for child in list(merged):
            merged.remove(child)
        merged.extend(sorted(children, key=lambda c: _RULE_EDGES.index(c.tag)))
        return merged
    rel = merged.find(ruleml("Rel"))
    if (
        _is(node, RULEML, "Atom")
        and len(own) == 1
        and _is(own[0], RULEML, "Rel")
        and rel is not None
    ):
        merged.replace(rel, deepcopy(own[0]))
        return merged
    raise _merger_error(node)


def _merger_error(node: "_Element") -> ValueError:
    return ValueError(
        f"{local_name(node)} with keyref {node.get('keyref')!r} and content of its own is a "
        "merger (5.12) that the reader cannot read: the specification does not say how "
        "this content modifies the construct it names"
    )


def _keyref(value: str | None) -> str:
    """A keyref without its '#' or ':' marker."""
    return (value or "").lstrip("#:")


def _strip(key: str, prefix: str) -> str:
    return key[len(prefix) :] if key.startswith(prefix) else key


def _tail(iri: str) -> str:
    """The last segment of an IRI or CURIE: what follows '#', '/' or ':'."""
    return re.split(r"[#/:]", iri.rstrip("#/"))[-1] or iri


def _ident(value: str) -> str:
    """A model key made from arbitrary text."""
    ident = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip()).strip("_") or "x"
    return ident if ident[0].isalpha() else f"x{ident}"


def _nodes(element: "_Element") -> list["_Element"]:
    """The child elements, without annotations (Comment, Paraphrase)."""
    return [
        c
        for c in element
        if isinstance(c.tag, str) and not (namespace(c) == LRML and local_name(c) in ANNOTATIONS)
    ]


def _is(element: "_Element", ns: str, *names: str) -> bool:
    return namespace(element) == ns and local_name(element) in names


class _Reader:
    def __init__(self, root: "_Element", digest: str, log: _Log):
        self.root = root
        self.digest = digest
        self.log = log
        self.same_as = {
            node.get("key"): node.get("sameAs")
            for node in root.iter(lrml("LegalSource"), lrml("Source"))
            if node.get("key") and node.get("sameAs")
        }
        self.keyed = {_keyref(n.get("key")): n for n in root.iter() if n.get("key")}
        self.ids: dict[str, str] = {}  # LegalRuleML statement key -> model key
        self._pending: list[str] = []  # keyrefs of Violations, resolved after all are read
        self.roles: dict[str, str] = {}  # roles met in slots: key -> label
        self.primary_source = self._primary_source()
        self.applied: set[str] = set()  # keys of the sources something applies
        self.source_of, self.temporal_of = self._associations()

    # --- the document --------------------------------------------------------

    def document(self) -> dict:
        self._survey()
        built = self._build_statements()
        statements = self._assemble(built)
        if not statements:
            self.log.lose(
                self.root,
                "no Prescriptive, Constitutive or Penalty statement: the model has no "
                "statement, and holds only the source",
            )
        doc: dict = {"profile_version": VERSION, "primary_source": self.primary_source}
        roles = self._roles()
        if roles:
            doc["roles"] = roles
        doc["statements"] = statements
        self.log.flush(statements)
        return doc

    def _survey(self) -> None:
        """Log every element the model has no form for (UNCARRIED), and actors' roles."""
        for node in self.root.iter(*(lrml(name) for name in UNCARRIED)):
            self.log.lose(node, UNCARRIED[local_name(node)])
        for node in self.root.iter(lrml("Role")):
            if not (node.get("key") or "").startswith("pa-"):
                self.log.lose(node, "the role of an actor (an author, say) has no model field")
        primary = self.primary_source["same_as"]
        for node in self.root.iter(lrml("LegalSource"), lrml("LegalReference")):
            key = node.get("key") or node.get("refersTo")
            named = node.get("sameAs") or node.get("refID")
            if key and named and key not in self.applied and node.get("sameAs") != primary:
                self.log.lose(
                    node,
                    "nothing applies this source to a statement, and the model holds only the "
                    "primary source and each statement's own",
                )

    def _primary_source(self) -> dict:
        for node in self.root.iter(lrml("LegalSource")):
            if node.get("sameAs"):
                return {"same_as": node.get("sameAs")}
        return {"same_as": self.root.get(XML_BASE) or self.digest}

    def _roles(self) -> list[dict]:
        roles = []
        declared = set()
        for node in self.root.iter(lrml("Role")):
            key = node.get("key", "")
            if not key.startswith("pa-"):
                continue  # an authorship role, not a party the rules bind
            role = {"key": _strip(key, "pa-"), "label": self.roles.get(_strip(key, "pa-"), key)}
            declared.add(role["key"])
            roles.append(role)
        for key, label in self.roles.items():
            if key not in declared:
                roles.append({"key": key, "label": label})
        return roles

    def _associations(self) -> tuple[dict[str, dict], dict[str, list["_Element"]]]:
        """Map each target key to its source link, and to its temporal characteristics.

        An Association applies them to its toTargets, or, with none, to the scope
        (inScope) of each Context that applies it. A Context applies its own to its scope.
        A LegalSource or Source gives the link's source; a LegalReference (by @refersTo)
        gives the provision as written (@refID) and, if it names one, its source. A target
        is a statement, a Rule in one, a Statements collection (each statement in it), an
        Alternatives, or an Atom (its source only).
        """
        references = {
            n.get("refersTo"): n
            for n in self.root.iter(lrml("LegalReference"))
            if n.get("refersTo")
        }
        scopes = self._context_scopes()
        sources: dict[str, dict] = {}
        temporal: dict[str, list[_Element]] = {}
        for node in self.root.iter(lrml("Association"), lrml("Context")):
            link = self._link(node, references)
            characteristics = self._characteristics(node)
            if not link and not characteristics:
                continue
            for target, key in self._targets(node, scopes):
                if self._is_atom(key):
                    self._atom_target(target, key, characteristics)
                elif characteristics:
                    found = temporal.setdefault(key, [])
                    found += [c for c in characteristics if c not in found]
                if link and key in sources and sources[key] != link:
                    self.log.lose(node, f"a second source for {key!r}: the first is kept")
                elif link:
                    sources[key] = link
        return sources, temporal

    def _context_scopes(self) -> dict["_Element", list["_Element"]]:
        """Each Association a Context applies (by keyref, or inside it) -> its inScopes."""
        scopes: dict[_Element, list[_Element]] = {}
        for context in self.root.iter(lrml("Context")):
            scope = context.findall(lrml("inScope"))
            applied = []
            for edge in context.findall(lrml("appliesAssociation")) + context.findall(
                lrml("appliesAssociations")
            ):
                found = self.keyed.get(_keyref(edge.get("keyref")))
                applied += [found] if found is not None else []
                applied += list(edge.iter(lrml("Association")))
            for item in applied:
                for association in item.iter(lrml("Association")):
                    scopes.setdefault(association, []).extend(scope)
        return scopes

    def _targets(
        self, node: "_Element", scopes: dict["_Element", list["_Element"]]
    ) -> list[tuple["_Element", str]]:
        """(the edge, the key) of each thing an Association or Context applies to."""
        edges = node.findall(lrml("toTarget")) or node.findall(lrml("inScope"))
        if not edges and local_name(node) == "Association":
            edges = scopes.get(node, [])
        if not edges:
            self.log.lose(node, "it applies a source or a time to nothing: no target, no scope")
        return [(edge, key) for edge in edges for key in self._target_keys(edge)]

    def _target_keys(self, edge: "_Element") -> list[str]:
        key = _keyref(edge.get("keyref"))
        node = self.keyed.get(key)
        if node is None:
            self.log.lose(edge, f"it names {edge.get('keyref')!r}, which is not in the document")
            return []
        if _is(node, LRML, *STATEMENT_TAGS, "Alternatives") or _is(node, RULEML, "Atom"):
            return [node.get("key") if _is(node, LRML, *STATEMENT_TAGS) else key]
        if _is(node, RULEML, "Rule"):
            owner = next((a for a in node.iterancestors() if _is(a, LRML, *STATEMENT_TAGS)), None)
            if owner is not None and owner.get("key"):
                return [owner.get("key")]
        if _is(node, LRML, "Statements"):
            return [n.get("key") for n in self._statement_nodes(node) if n.get("key")]
        self.log.lose(
            edge,
            f"it names a {_name(node)}: the model gives a source or a time only to a statement "
            "or an atom",
        )
        return []

    def _is_atom(self, key: str) -> bool:
        node = self.keyed.get(key)
        return node is not None and _is(node, RULEML, "Atom")

    def _atom_target(self, edge: "_Element", key: str, characteristics: list) -> None:
        if characteristics:
            self.log.lose(
                edge, f"a time applied to the atom {key!r}: the model dates statements, not atoms"
            )

    def _characteristics(self, node: "_Element") -> list["_Element"]:
        """The TemporalCharacteristics an Association or Context applies, groups opened."""
        found = []
        for edge in node.findall(lrml("appliesTemporalCharacteristic")) + node.findall(
            lrml("appliesTemporalCharacteristics")
        ):
            target = self.keyed.get(_keyref(edge.get("keyref")))
            if target is None:
                self.log.lose(
                    edge, f"it names {edge.get('keyref')!r}, which is not in the document"
                )
            else:
                found += list(target.iter(lrml("TemporalCharacteristic")))
        return found

    def _link(self, node: "_Element", references: dict[str, "_Element"]) -> dict:
        """The source link that an element's applied sources make: the first of each."""
        link: dict = {}
        uris, cited = [], []
        for edge in node.findall(lrml("appliesSource")):
            key = _keyref(edge.get("keyref"))
            self.applied.add(key)
            if key in self.same_as:
                uris.append(self.same_as[key])
            elif key in references:
                cited.append(references[key])
            else:
                self.log.lose(
                    edge,
                    f"it names {edge.get('keyref')!r}, which is no LegalSource, Source or "
                    "LegalReference of the document that gives an IRI or a citation",
                )
        if len(uris) > 1 or len(cited) > 1:
            self.log.lose(
                node, "a source link holds one act and one provision: the first of each is kept"
            )
        if uris:
            link["system_source"] = uris[0]
        if cited:
            link.setdefault("system_source", cited[0].get("refIDSystemSource"))
            link["ref_id"] = cited[0].get("refID")
        if link and not link["system_source"]:
            link["system_source"] = self.primary_source["same_as"]
        return {k: v for k, v in link.items() if v}

    # --- statements ----------------------------------------------------------

    def _build_statements(self) -> dict[str, list[dict]]:
        built: dict[str, list[dict]] = {}
        for n, node in enumerate(self._statement_nodes()):
            key = node.get("key") or f"statement-{n + 1}"
            if key in built:
                raise ValueError(f"two statements have the key {key!r}")
            built[key] = self._statement(node, key)
            self.ids[key] = built[key][0]["key"]
            self._alias_rules(node, built[key][0]["key"])
        for group in built.values():
            for statement in group:
                for relation in statement.get("relations", []):
                    if relation["target"] in self._pending:
                        relation["target"] = self._ref(relation["target"])
        self._attach_relations(built)
        return built

    def _alias_rules(self, statement: "_Element", sid: str) -> None:
        """Let a keyref to a ruleml:Rule inside a statement name the statement.

        Override relates rules, and the OASIS examples sometimes name the Rule's own
        key (example 12) rather than the statement's.
        """
        for rule in statement.iter(f"{{{RULEML}}}Rule"):
            if rule.get("key"):
                self.ids.setdefault(_keyref(rule.get("key")), sid)

    def _statement_nodes(self, within: "_Element | None" = None) -> list["_Element"]:
        """Statements, without bare references: a Statements collection that lists a
        statement defined elsewhere (example 9) includes it, and defines nothing new."""
        return [
            n
            for n in (self.root if within is None else within).iter()
            if _is(n, LRML, *STATEMENT_TAGS) and not _is_bare_reference(n)
        ]

    def _assemble(self, built: dict[str, list[dict]]) -> list[dict]:
        """Top-level statements in document order, with Alternatives as alternatives."""
        members: dict[str, _Element] = {}
        for alternatives in self.root.iter(lrml("Alternatives")):
            for member in _members(alternatives):
                if member in members:
                    raise ValueError(
                        f"statement {member!r} is a member of two lrml:Alternatives; a "
                        "model statement belongs to one ambiguous statement at most"
                    )
                members[member] = alternatives
        out: list[dict] = []
        for node in self.root.iter():
            if _is(node, LRML, "Alternatives"):
                out.append(self._ambiguous(node, built))
            elif _is(node, LRML, *STATEMENT_TAGS):
                key = node.get("key") or ""
                if key not in members:
                    out += built.get(key, [])
        return out

    def _statement(self, node: "_Element", key: str) -> list[dict]:
        sid = _strip(key, "st-")
        self.log.current = sid
        common = self._common(key)
        if local_name(node) == "PenaltyStatement":
            self._terms(node)
            return self._split(sid, _nodes(node), common)
        rule = self._rule(node, key)
        self._strength(rule)
        self._terms(rule)
        conditions, breaches = self._antecedent(rule)
        if conditions:
            common["if"] = conditions
        split = self._split(sid, _nodes(_only(rule, ruleml("then"))), common)
        if breaches:
            split[0]["relations"] = breaches + split[0].get("relations", [])
        return split

    def _strength(self, rule: "_Element") -> None:
        """Strength (5.6, 4.2.1): the model has none (DECISIONS D19, D21)."""
        found = [n for s in rule.findall(lrml("hasStrength")) for n in _nodes(s)]
        named = rule.get("strength")
        for node in found:
            self._strength_of(node, local_name(node))
        if named in ("strict", "defeasible"):
            self._strength_of(rule, f"{named.capitalize()}Strength")

    def _strength_of(self, node: "_Element", name: str) -> None:
        if name == "StrictStrength":
            self.log.lose(
                node,
                "a strict rule beats a conflicting defeasible one with no Override; the model "
                "resolves conflicts only by Override, so it is read as an ordinary statement",
                self.log.statement(),
            )
        else:
            self.log.approximate(
                node,
                "the model has no strength: a defeasible rule is read as an ordinary "
                "statement, which yields only to statements that override it",
                self.log.statement(),
            )

    def _terms(self, rule: "_Element") -> None:
        """Log once per rule what its terms lose: variables, IRIs as words, slots."""
        variables = next(rule.iter(ruleml("Var")), None)
        if variables is not None:
            self.log.approximate(
                variables,
                "variables are read as their names: each atom becomes one proposition in "
                "words, not a rule over every value of the variable",
                self.log.statement(),
            )
        named = [n for n in rule.iter(ruleml("Rel"), ruleml("Fun")) if n.get("iri") and not n.text]
        if named:
            self.log.approximate(
                named[0],
                "a predicate named by an IRI is read as the IRI's last segment",
                self.log.statement(),
            )
        for slot in rule.iter(ruleml("slot")):
            first = _nodes(slot)[0] if _nodes(slot) else slot
            if not _is(first, LRML, "Bearer", "AuxiliaryParty"):
                self.log.lose(
                    slot,
                    "a slot other than Bearer or AuxiliaryParty is not read",
                    self.log.statement(),
                )

    def _rule(self, node: "_Element", key: str) -> "_Element":
        rules = [n for n in _nodes(node) if _is(n, RULEML, "Rule")]
        if len(rules) != 1 or rules[0].find(ruleml("then")) is None:
            raise ValueError(f"statement {key!r}: expected one ruleml:Rule with a then part")
        return rules[0]

    def _antecedent(self, rule: "_Element") -> tuple[dict | None, list[dict]]:
        """The rule's conditions, and the reparations its Violations state.

        An lrml:Violation that is the whole antecedent, or a conjunct of a top-level And,
        makes the statement a remedy that applies on that breach: a reparation relation
        (4.2.3.2; the OASIS example 3 writes one so). Anywhere else it is a condition.
        """
        found = rule.find(ruleml("if"))
        if found is None or not _nodes(found):
            return None, []
        body = _nodes(found)[0]
        parts = _nodes(body) if _is(body, RULEML, "And") else [body]
        violations = [p for p in parts if _is(p, LRML, "Violation") and self._names_rule(p)]
        breaches = [self._breach(p) for p in violations]
        rest = [p for p in parts if p not in violations]
        if not rest:
            return None, breaches  # an empty And is true: no conditions
        if len(rest) == 1:
            return self._condition(rest[0], ".if"), breaches
        formulas = [self._condition(p, f".if.formulas[{k}]") for k, p in enumerate(rest)]
        return {"op": "and", "formulas": formulas}, breaches

    def _names_rule(self, violation: "_Element") -> bool:
        """Whether a Violation names a key of this document; if not, it is logged."""
        if _keyref(violation.get("keyref")) in self.keyed:
            return True
        self.log.lose(
            violation,
            f"the Violation names {violation.get('keyref')!r}, which is not in the document: "
            "no reparation is read, and the Violation is read as one fact in words",
            self.log.statement("rule.if", ".if"),
        )
        return False

    def _breach(self, violation: "_Element") -> dict:
        target = violation.get("keyref")
        if not target:
            raise ValueError("an lrml:Violation in an antecedent names no statement")
        self._pending.append(target)
        return {"type": "reparation", "target": target, "inferred": True}

    def _common(self, key: str) -> dict:
        """The fields every statement made from this node shares."""
        return {"times": self._times(key), "source": self._source(key)}

    def _split(self, sid: str, heads: list["_Element"], common: dict) -> list[dict]:
        """One statement per deontic in a SuborderList; each repairs the one before."""
        if len(heads) == 1 and _is(heads[0], LRML, "SuborderList"):
            heads = _nodes(heads[0])
        # Each element repairs the one before. A breach presupposes the breached element
        # applies, and that one applies only on the breach of the one before it, so the
        # chain gives what 4.2.3.2 says: an element holds when all before it are violated.
        out: list[dict] = []
        for k, head in enumerate(heads):
            statement = {"key": sid if k == 0 else f"{sid}.{k + 1}", **common}
            self.log.current = statement["key"]
            statement |= self._head(head)
            if k:
                previous = out[-1]["key"]
                statement["relations"] = [
                    {"type": "reparation", "target": previous, "inferred": True}
                ]
                if out[-1].get("modality") not in ("obligation", "prohibition"):
                    raise ValueError(
                        f"SuborderList {sid!r}: an element after a Permission or Right never "
                        "holds (4.2.3.2), and the model cannot say so"
                    )
            out.append(statement)
        return out

    def _times(self, key: str) -> list[dict]:
        items = []
        for tc in self.temporal_of.get(key, []):
            item = self._temporal_item(tc)
            if item:
                items.append(item)
        return items

    def _temporal_item(self, tc: "_Element") -> dict | None:
        development = tc.find(lrml("hasStatusDevelopment"))
        status = tc.find(lrml("forStatus"))
        at = tc.find(lrml("atTime"))
        time = self.keyed.get(_keyref(at.get("keyref"))) if at is not None else None
        data = time.find(f".//{ruleml('Data')}") if time is not None else None
        known = development is not None and development.get("iri") in (vocab.STARTS, vocab.ENDS)
        applicable = status is not None and status.get("iri") == vocab.APPLICABLE
        if not known or not applicable or data is None or not data.text:
            self.log.lose(
                tc,
                "only a date from or until which a norm is Applicable (Starts, Ends, a "
                "ruleml:Time with a date) has a model form",
                self.log.statement(),
            )
            return None
        date = data.text.strip()[:10]
        ends = development.get("iri") == vocab.ENDS
        kind, word = ("until", "applicable until") if ends else ("from_date", "applicable from")
        reason = "a date of application, from lrml:TemporalCharacteristic"
        paraphrase = f"{word} {date}"
        return {
            "kind": kind,
            "paraphrase": paraphrase,
            "duration": None,
            "comment": reason,
            "date": date,
        }

    # --- the head: modality, roles, action ---------------------------------------

    def _head(self, head: "_Element") -> dict:
        if namespace(head) == LRML and local_name(head) in KINDS:
            fields = {"modality": KINDS[local_name(head)]}
            fields |= self._slots(head)
            content = [n for n in _nodes(head) if not _is(n, RULEML, "slot")]
            if len(content) != 1:
                raise ValueError(f"lrml:{local_name(head)} needs exactly one formula")
            return fields | self._content(content[0])
        if not _is(head, RULEML, "Atom", "And"):
            self.log.lose(
                head,
                "the head of a constitutive rule is an atom or an And of atoms",
                self.log.statement("action", ".action.text"),
            )
        return {"modality": None, "bearer": None} | self._content(head)

    def _slots(self, deontic: "_Element") -> dict:
        fields: dict = {"bearer": None}
        for slot in deontic.findall(ruleml("slot")):
            role, filler = _nodes(slot)[:2]
            name = {"Bearer": "bearer", "AuxiliaryParty": "auxiliary_party"}.get(local_name(role))
            if name and namespace(role) == LRML:
                fields[name] = self._role_ref(role, filler, "#pa-")
            else:
                self.log.lose(
                    slot,
                    "a deontic slot other than Bearer or AuxiliaryParty",
                    self.log.statement(),
                )
        return fields

    def _role_ref(self, role: "_Element", filler: "_Element", prefix: str) -> str:
        label = (filler.text or "").strip()
        if role.get("keyref"):
            key = _strip(role.get("keyref"), prefix).lstrip("#:")
        elif role.get("iri"):
            key = _ident(_tail(role.get("iri")))
        else:
            key = _ident(label)
        self.roles.setdefault(key, label or key)
        return key

    def _content(self, content: "_Element") -> dict:
        """Action, object and requirements from the formula a deontic qualifies."""
        if _is(content, RULEML, "Atom"):
            return self._action(content)
        parts = _nodes(content)
        if _is(content, RULEML, "And") and len(parts) >= 2 and _is(parts[0], RULEML, "Atom"):
            paths = (
                [".requirements"]
                if len(parts) == 2
                else [f".requirements.formulas[{k}]" for k in range(len(parts) - 1)]
            )
            rest = [self._condition(p, w) for p, w in zip(parts[1:], paths, strict=True)]
            requirements = rest[0] if len(rest) == 1 else {"op": "and", "formulas": rest}
            return self._action(parts[0]) | {"requirements": requirements}
        self.log.lose(
            content,
            f"the content is read as the words {_render(content)!r}: only an atom, or an And "
            "of an atom and requirements, has a model form",
            self.log.statement("action", ".action.text"),
        )
        return {"action": {"text": _render(content)}}

    def _action(self, atom: "_Element") -> dict:
        rel, args = _atom_parts(atom)
        fields: dict = {}
        if len(args) == 1 and _is(args[0], RULEML, "Ind") and rel is not None:
            fields["action"] = {"text": _rel_text(rel)}
            fields["object"] = {"text": _render(args[0])}
        else:
            fields["action"] = {"text": _render(atom)}
            if args:
                self.log.approximate(
                    atom,
                    "an action with other than one Ind argument is read as its words",
                    self.log.statement("action", ".action.text"),
                )
        source = self.source_of.get(_keyref(atom.get("key")))
        if source:
            fields["action"]["source"] = dict(source)
        return fields

    # --- conditions ------------------------------------------------------------

    def _condition(self, node: "_Element", path: str) -> dict:
        """A condition tree; `path` is its place in the statement, for the log."""
        if _is(node, RULEML, "Atom"):
            return self._atom(node, path)
        if _is(node, RULEML, "And", "Or") and _nodes(node):
            formulas = [
                self._condition(c, f"{path}.formulas[{k}]") for k, c in enumerate(_nodes(node))
            ]
            return {"op": local_name(node).lower(), "formulas": formulas}
        if _is(node, RULEML, "Neg") and len(_nodes(node)) == 1:
            return {
                "op": "neg",
                "formulas": [self._condition(_nodes(node)[0], f"{path}.formulas[0]")],
            }
        self.log.approximate(
            node,
            _UNCARRIED_CONDITION.get(local_name(node), _OTHER_CONDITION),
            self.log.statement("fact", path),
        )
        return {"op": "atom", "kind": "fact", "rel": _render(node)}

    def _atom(self, node: "_Element", path: str) -> dict:
        if _atom_parts(node)[0] is None:
            self.log.approximate(
                node, "an atom with no Rel is read as its words", self.log.statement("fact", path)
            )
        atom = {"op": "atom", "kind": "fact", "rel": _render(node)}
        source = self.source_of.get(_keyref(node.get("key")))
        return atom | {"source": dict(source)} if source else atom

    # --- relations and alternatives ----------------------------------------------

    def _attach_relations(self, built: dict[str, list[dict]]) -> None:
        by_id = {s["key"]: s for group in built.values() for s in group}
        found = self._element_relations(by_id)
        for owner, _, relation in sorted(found, key=lambda f: f[1]):
            by_id[owner].setdefault("relations", []).append(relation)

    def _element_relations(self, by_id: dict[str, dict]) -> list[tuple[str, int, dict]]:
        """Override and Reparation elements, grouped by the model relation they came from.

        panformal keys a relation's element `re-<j>-<owner>`, or `re-<j>.<k>-<owner>`
        when it wrote one element per alternative of an ambiguous target. Elements of one
        group become one relation again. Any other element is a relation of its own,
        unless it repeats one already read: the OASIS examples state one Override in
        two forms, implicit and explicit, side by side.
        """
        groups: dict[tuple[str, int], list[dict]] = {}
        foreign: set[tuple[str, str, str]] = set()
        n = 0
        for node in self.root.iter(lrml("Override"), lrml("Reparation")):
            match = RELATION_KEY.match(node.get("key") or "")
            for owner, found in self._relations(node):
                n += 1
                if owner not in by_id:
                    continue
                if match is None:
                    if (owner, found["type"], found["target"]) in foreign:
                        continue
                    foreign.add((owner, found["type"], found["target"]))
                order = int(match.group(1)) if match else n + 1_000_000
                groups.setdefault((owner, order), []).append(found)
        alternatives = self._alternative_ids()
        found = []
        for (owner, order), relations in groups.items():
            ambiguous = alternatives.get(tuple(r["target"] for r in relations))
            if ambiguous is not None:
                relations = [relations[0] | {"target": ambiguous}]
            found += [(owner, order, r) for r in relations]
        return found

    def _alternative_ids(self) -> dict[tuple[str, ...], str]:
        """The model keys of each Alternatives' member statements -> the ambiguous key."""
        out = {}
        for node in self.root.iter(lrml("Alternatives")):
            members = tuple(self.ids.get(k, k) for k in _members(node))
            out[members] = self._ambiguous_id(node)
        return out

    def _relations(self, node: "_Element") -> list[tuple[str, dict]]:
        """(owner, relation) for each pair an Override or Reparation names.

        A Reparation may apply several penalties and name several statements (4.2.3.2):
        each penalty repairs each statement. A bare reference to an element defined
        elsewhere names no pair.
        """
        if local_name(node) == "Override":
            owners, targets = [node.get("over")], [node.get("under")]
            kind = "override"
        else:
            owners = [n.get("keyref") for n in node.findall(lrml("appliesPenalty"))]
            targets = [n.get("keyref") for n in node.findall(lrml("toPrescriptiveStatement"))]
            kind = "reparation"
        if None in owners or None in targets or not owners or not targets:
            self.log.lose(node, "an Override or Reparation that names no pair of rules")
            return []
        return [
            (
                self.ids.get(_keyref(owner), _keyref(owner)),
                {"type": kind, "target": self._ref(target), "inferred": True},
            )
            for owner in owners
            for target in targets
        ]

    def _ref(self, keyref: str | None) -> str:
        """The model key of the statement a keyref names, or the IRI of a Source it names."""
        key = _keyref(keyref)
        if key in self.ids:
            return self.ids[key]
        if key in self.same_as:
            return self.same_as[key]
        raise ValueError(f"relation target {keyref!r} names no statement and no source")

    def _ambiguous_id(self, node: "_Element") -> str:
        return _strip(node.get("key") or "alternatives", "al-")

    def _ambiguous(self, node: "_Element", built: dict[str, list[dict]]) -> dict:
        key = node.get("key") or "alternatives"
        members = _members(node)
        if len(members) < 2 or any(len(built.get(m, [])) != 1 for m in members):
            raise ValueError(
                f"lrml:Alternatives {key!r}: a model alternative is one statement, so each "
                "member must name a single statement (not a collection or a SuborderList), "
                "and there must be two or more"
            )
        self.log.approximate(
            node,
            "LegalRuleML has no preferred alternative: the first is read as the primary "
            "reading, and the question and answers are made from the keys",
            ("alternatives", self._ambiguous_id(node), ""),
        )
        alternatives = [
            {
                "primary": n == 0,
                "answer": f"alternative {n + 1}, statement {member!r}",
                "statement": built[member][0],
            }
            for n, member in enumerate(members)
        ]
        return {
            "key": self._ambiguous_id(node),
            "question": f"Which alternative in lrml:Alternatives {key!r} applies?",
            "alternatives": alternatives,
            "source": self._source(key),
        }

    def _source(self, key: str) -> dict:
        """The source link an Association ties `key` to, or else the document's own."""
        return dict(self.source_of.get(key, {"system_source": self.primary_source["same_as"]}))


_OTHER_CONDITION = "this condition has no model form: it is read as one fact in words"
_UNCARRIED_CONDITION = {
    "Naf": "negation as failure is read as one fact in words, not as `neg`: Naf of an "
    "unknown is true, while the model's neg of neither stays neither (DECISIONS D7)",
    "Data": "a data value as a condition is read as one fact in words",
    "Violation": "a Violation inside a condition (not a conjunct of the antecedent) is "
    "read as one fact in words",
    "And": "an empty And is read as one fact in words",
    "Or": "an empty Or is read as one fact in words",
}


def _members(alternatives: "_Element") -> list[str]:
    return [_keyref(m.get("keyref")) for m in alternatives.iter(lrml("hasAlternative"))]


def _only(node: "_Element", tag: str) -> "_Element":
    found = node.find(tag)
    assert found is not None
    return found


def _atom_parts(atom: "_Element") -> tuple["_Element | None", list["_Element"]]:
    nodes = [n for n in _nodes(atom) if not _is(n, RULEML, "slot")]
    if nodes and _is(nodes[0], RULEML, "Rel", "Fun"):
        return nodes[0], nodes[1:]
    return None, nodes


def _rel_text(rel: "_Element") -> str:
    return _leaf_text(rel, "relation")


def _leaf_text(node: "_Element", default: str) -> str:
    """A leaf's text exactly as written; the end of its @iri only when it has no text."""
    if node.text:
        return node.text
    return _tail(node.get("iri", default))


def _render(node: "_Element") -> str:
    """Plain text for a RuleML formula or term: rel(arg, ...) for an atom."""
    if _is(node, RULEML, "Atom", "Expr"):
        rel, args = _atom_parts(node)
        name = _rel_text(rel) if rel is not None else local_name(node)
        return f"{name}({', '.join(_render(a) for a in args)})" if args else name
    if _is(node, RULEML, "Ind", "Var", "Data", "Rel", "Fun"):
        return _leaf_text(node, local_name(node))
    if namespace(node) == LRML and local_name(node) in KINDS:
        inner = [n for n in _nodes(node) if not _is(n, RULEML, "slot")]
        return f"{local_name(node)}: {_render(inner[0])}" if inner else local_name(node)
    parts = [_render(c) for c in _nodes(node)]
    keyref = _keyref(node.get("keyref"))
    label = f"{local_name(node)} {keyref}".strip()
    return f"{label}({', '.join(parts)})" if parts else label
