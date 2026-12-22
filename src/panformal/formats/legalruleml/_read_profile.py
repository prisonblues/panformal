"""Read a panformal profile document (docs/PROFILE.md) back into the model, exactly.

The reader sees the compact form. Everything it returns comes from elements,
attributes, IRIs and keys. lrml:Comment and lrml:Paraphrase only fill the fields that
hold words for people; when one is missing, that field reads `(not given)`.
"""

from functools import cache
from typing import TYPE_CHECKING

from ... import vocab
from ...model import VERSION, canonical
from ._profile import (
    BEGINNING_OP_OF,
    CONVENTION_OF,
    OUTCOME_OF,
    PRESUMPTION_OF,
    RELATION_KEY,
    TIME_KEY,
    TIME_KIND_OF,
    UNIT_OF,
    number,
    parse_selector,
)
from ._xml import LRML, RULEML, XML_BASE, local_name, lrml, ruleml

if TYPE_CHECKING:
    from lxml.etree import _Element

MODALITIES = {"Obligation", "Prohibition", "Permission", "Right"}
STATEMENTS = ("PrescriptiveStatement", "ConstitutiveStatement")
NOT_GIVEN = "(not given)"


def read_profile(root: "_Element") -> dict:
    """The model a profile document holds.

    The base is the reading's own unless the register says the writer derived it from
    the content (`pf:derivedBase`, DECISIONS D21): then the model has none, and writing
    it again derives the same one. A derived base that is not the content's digest is
    refused, since the document then says something false about itself.
    """
    from ._write import base_of

    reader = _Reader(root)
    doc = canonical(reader.document())
    if (vocab.DERIVED_BASE, doc["base"]) not in reader.facts:
        return doc
    content = {k: v for k, v in doc.items() if k != "base"}
    if base_of(content) != doc["base"]:
        raise ValueError("the register says the base was derived from the content, but it is not")
    return content


def _key(value: str | None) -> str:
    """A key or keyref without its '#' or ':' marker."""
    return (value or "").lstrip("#:")


def _is(node: "_Element", ns: str, *names: str) -> bool:
    """Whether the node is an element in namespace `ns` with one of these local names."""
    return node.tag in _qualified(ns, names)


@cache
def _qualified(ns: str, names: tuple[str, ...]) -> frozenset[str]:
    """The tags ({ns}local) of these names, found once per set of names (D27)."""
    return frozenset(f"{{{ns}}}{name}" for name in names)


def _words(node: "_Element", tag: str) -> str | None:
    """The text of a Comment or Paraphrase child: words for people, never parsed."""
    found = node.find(lrml(tag))
    return found.text if found is not None and found.text else None


def _nodes(node: "_Element") -> list["_Element"]:
    """Child elements other than Comment and Paraphrase."""
    return [c for c in node if isinstance(c.tag, str) and not _is(c, LRML, "Comment", "Paraphrase")]


def _atom_parts(atom: "_Element") -> tuple["_Element", list["_Element"], dict[str, "_Element"]]:
    """An atom's Rel, its positional arguments and its slots by key IRI."""
    nodes = _nodes(atom)
    slots = {
        _nodes(s)[0].get("iri"): _nodes(s)[1] for s in nodes if _is(s, RULEML, "slot")
    }  # fmt: skip
    rest = [n for n in nodes if not _is(n, RULEML, "slot")]
    return rest[0], rest[1:], slots


class _Reader:
    def __init__(self, root: "_Element"):
        self.root = root
        self.base = root.get(XML_BASE)
        if not self.base:
            raise ValueError("a profile document needs an xml:base")
        self.keyed: dict[str, _Element] = {}
        for node in root.iter():
            for attr in ("key", "refersTo"):
                if node.get(attr):
                    self.keyed[_key(node.get(attr))] = node
        self.links: dict[str, dict] = {}
        self.temporal: dict[str, list[str]] = {}
        self.jurisdiction: dict[str, str] = {}
        self._associations()
        self.facts = self._facts()
        stem = f"{self.base}#"
        self.judged = {
            subject.removeprefix(stem)
            for (predicate, subject), value in self.facts.items()
            if predicate == vocab.RDF_TYPE and value == vocab.JUDGEMENT
        }
        self.relations = _Relations(self).read()

    # --- associations: source links, times and jurisdictions ------------------------

    def _associations(self) -> None:
        for association in self.root.iter(lrml("Association")):
            applied = [_key(n.get("keyref")) for n in association.findall(lrml("appliesSource"))]
            targets = [_key(n.get("keyref")) for n in association.findall(lrml("toTarget"))]
            characteristics = association.findall(lrml("appliesTemporalCharacteristic"))
            jurisdictions = association.findall(lrml("appliesJurisdiction"))
            for target in targets:
                if applied:
                    if target in self.links:
                        raise ValueError(f"{target!r} has more than one source association")
                    self.links[target] = self._link(applied)
                for node in characteristics:
                    self.temporal.setdefault(target, []).append(_key(node.get("keyref")))
                for node in jurisdictions:
                    found = self.keyed[_key(node.get("keyref"))]
                    self.jurisdiction[target] = found.get("sameAs")

    def _link(self, keys: list[str]) -> dict:
        """The act, provision and quote an Association applies.

        A quote's selector names the provision's own IRI where the profile derives one
        (PROFILE.md 4), so its act comes from the LegalReference applied with it.
        """
        link: dict = {}
        cited = None
        for key in keys:
            node = self.keyed.get(key)
            if node is None:
                raise ValueError(f"appliesSource names {key!r}, which is not in the document")
            if _is(node, LRML, "LegalReference"):
                cited = node
                continue
            quote = parse_selector(node.get("sameAs") or "")
            link |= quote if quote else {"system_source": node.get("sameAs")}
        if cited is not None:
            link["system_source"] = cited.get("refIDSystemSource")
            link["ref_id"] = cited.get("refID")
        return {k: link[k] for k in ("system_source", "ref_id", "quote", "prefix") if k in link}

    # --- the register ------------------------------------------------------------

    def _facts(self) -> dict[tuple[str, str], str]:
        """Register facts as (predicate, subject) -> object, and the profile version."""
        facts: dict[tuple[str, str], str] = {}
        for statement in self.root.iter(lrml("FactualStatement")):
            for atom in statement.iter(ruleml("Atom")):
                rel, args, _ = _atom_parts(atom)
                subject, *value = (a.get("iri") or a.text or "" for a in args)
                facts[(rel.get("iri"), subject)] = value[0] if value else ""
        version = facts.get((vocab.CONFORMS_TO, self.base))
        if version != vocab.PROFILE_VERSION_IRI:
            raise ValueError(f"the document claims profile {version!r}, not this one")
        return facts

    def document(self) -> dict:
        doc: dict = {"profile_version": VERSION, "base": self.base}
        doc["primary_source"] = self._primary_source()
        doc["roles"] = [self._role(n) for n in self.root.iter(lrml("Role"))]
        doc["terms"] = [
            self._term(n)
            for n in self.root.iter(lrml("FactualStatement"))
            if n.get("key", "").startswith("te-")
        ]
        doc["statements"] = self._statements()
        return doc

    def _primary_source(self) -> dict:
        found = [
            n for n in self.root.iter(lrml("LegalSource")) if n.get("type") == vocab.PRIMARY_SOURCE
        ]
        if len(found) != 1:
            raise ValueError("a profile document has exactly one pf:PrimarySource")
        iri = found[0].get("sameAs")
        source = {"same_as": iri}
        for field, predicate in (
            ("title", vocab.TITLE),
            ("version_date", vocab.VERSION_DATE),
            ("language", vocab.LANGUAGE),
        ):
            source[field] = self.facts.get((predicate, iri))
        return source

    def _part(self, iri: str | None, prefix: str) -> str | None:
        """The model key a part IRI names: base, '#', prefix, key."""
        stem = f"{self.base}#{prefix}"
        return iri[len(stem) :] if iri and iri.startswith(stem) else None

    def _role(self, node: "_Element") -> dict:
        key = _key(node.get("key"))
        iri = f"{self.base}#{key}"
        label = self.facts.get((vocab.LABEL, iri))
        if label is None:
            raise ValueError(f"role {key!r} has no rdfs:label in the register")
        parent = self._part(self.facts.get((vocab.SUB_CLASS_OF, iri)), "pa-")
        role = {"key": key.removeprefix("pa-"), "label": label, "sub_class_of": parent}
        return role | {"source": self.links.get(key)}

    def _term(self, node: "_Element") -> dict:
        key = _key(node.get("key")).removeprefix("te-")
        iri = f"{self.base}#te-{key}"
        term: dict = {"key": key, "label": self.facts.get((vocab.LABEL, iri))}
        defined_by = self.facts.get((vocab.IS_DEFINED_BY, iri))
        term["is_defined_by"] = self.links.get(f"td-{key}")
        if term["is_defined_by"] is None and defined_by:
            term["is_defined_by"] = {"system_source": defined_by}
        term["source"] = self.links.get(f"tl-{key}")
        return term

    # --- statements -----------------------------------------------------------------

    def _statements(self) -> list[dict]:
        members = {
            _key(m.get("keyref"))
            for alternatives in self.root.iter(lrml("Alternatives"))
            for m in alternatives.findall(lrml("hasAlternative"))
        }
        out = []
        for node in self.root.iter():
            if _is(node, LRML, "Alternatives"):
                out.append(self._ambiguous(node))
            elif _is(node, LRML, *STATEMENTS) and _key(node.get("key")) not in members:
                out.append(self._single(node))
        return out

    def _source(self, key: str) -> dict:
        if key not in self.links:
            raise ValueError(f"{key!r} has no source association")
        return self.links[key]

    def _ambiguous(self, node: "_Element") -> dict:
        key = _key(node.get("key"))
        alternatives = []
        for member in node.findall(lrml("hasAlternative")):
            statement = self.keyed[_key(member.get("keyref"))]
            alternatives.append(
                {
                    "primary": statement.get("type") == vocab.PRIMARY_READING,
                    "answer": _words(statement, "Comment") or NOT_GIVEN,
                    "statement": self._single(statement),
                }
            )
        return {
            "key": key.removeprefix("al-"),
            "question": _words(node, "Comment") or NOT_GIVEN,
            "alternatives": alternatives,
            "source": self._source(key),
            "jurisdiction": self.jurisdiction.get(key),
        }

    def _single(self, node: "_Element") -> dict:
        key = _key(node.get("key"))
        sid = key.removeprefix("st-")
        rules = [n for n in _nodes(node) if _is(n, RULEML, "Rule")]
        if len(rules) != 1:
            raise ValueError(f"statement {key!r} needs exactly one ruleml:Rule")
        rule = rules[0]
        statement: dict = {"key": sid, "description": _words(rule, "Comment")}
        then = _nodes(rule.find(ruleml("then")))[0]
        statement |= self._head(then)
        condition = rule.find(ruleml("if"))
        scope, rest = _scoped(_nodes(condition)[0]) if condition is not None else (None, None)
        if scope is not None:
            statement["scope"] = self._condition(scope)
        own = _own_conditions(rest) if rest is not None else None
        if own is not None:
            statement["if"] = self._condition(own)
        statement["closed"] = rule.get("style") in (vocab.CLOSED, vocab.CLOSED_IN_SCOPE)
        times = statement.pop("times") + [self._temporal(k) for k in self.temporal.get(key, [])]
        statement["times"] = [item for _, item in sorted(times, key=lambda t: t[0])]
        statement["relations"] = self.relations.get(sid, [])
        statement["source"] = self._source(key)
        statement["jurisdiction"] = self.jurisdiction.get(key)
        return statement

    def _head(self, then: "_Element") -> dict:
        if _is(then, LRML, *MODALITIES):
            fields = {"modality": local_name(then).lower(), "bearer": None}
            fields["paraphrase"] = _words(then, "Paraphrase")
            content = None
            for child in _nodes(then):
                if _is(child, RULEML, "slot"):
                    role, filler = _nodes(child)
                    field = "bearer" if local_name(role) == "Bearer" else "auxiliary_party"
                    fields[field] = self._part(filler.get("iri"), "pa-")
                else:
                    content = child
            return fields | self._content(content)
        fields = {"modality": None, "bearer": None} | self._content(then)
        action = then
        while not _is(action, RULEML, "Atom"):
            action = _nodes(action)[-1 if _is(action, RULEML, "Exists") else 0]
        fields["paraphrase"] = _words(action, "Paraphrase")
        _, _, slots = _atom_parts(action)
        for field, iri in (("bearer", vocab.BEARER), ("auxiliary_party", vocab.AUXILIARY_PARTY)):
            if iri in slots:
                fields[field] = self._part(slots[iri].get("iri"), "pa-")
        if vocab.PRESUMPTION in slots:
            kind = slots[vocab.PRESUMPTION]
            fields["presumption"] = {"kind": PRESUMPTION_OF[kind.get("iri")]}
            fields["presumption"]["source"] = self.links.get(_key(kind.get("key")))
            if vocab.BURDEN in slots:
                burden = self._part(slots[vocab.BURDEN].get("iri"), "pa-")
                fields["presumption"]["burden"] = burden
        return fields

    def _content(self, content: "_Element") -> dict:
        """The action, then at most one requirements formula, then the time items.

        Content with time items is `Exists occurrence (...)` (PROFILE.md 7.2).
        """
        if _is(content, RULEML, "Exists"):
            content = _nodes(content)[-1]
        parts = _nodes(content) if _is(content, RULEML, "And") else [content]
        if not _is(content, RULEML, "And") or not parts or not _is(parts[0], RULEML, "Atom"):
            parts = [content]
        fields = self._action(parts[0])
        times = []
        for position, part in enumerate(parts[1:]):
            item = _Time.of(self, part)
            if item is not None:
                times.append(item)
            elif position == 0:
                fields["requirements"] = self._condition(part)
            else:
                raise ValueError("deontic content: requirements must come right after the action")
        return fields | {"times": times}

    def _action(self, atom: "_Element") -> dict:
        key = _key(atom.get("key"))
        rel, args, _ = _atom_parts(atom)
        args = [a for a in args if not _is(a, RULEML, "Var")]
        fields: dict = {"action": {"text": rel.text or "", "source": self.links.get(key)}}
        if args:
            obj = args[0]
            source = self.links.get(_key(obj.get("key")))
            fields["object"] = {"text": obj.text or "", "source": source}
        return fields

    def _condition(self, node: "_Element") -> dict:
        if _is(node, RULEML, "Operation"):
            if node.get("type") != vocab.JUDGEMENT:
                raise ValueError("a ruleml:Operation in a profile document is a pf:Judgement")
            return self._atom(_nodes(node)[0]) | {"kind": "judgement"}
        if _is(node, RULEML, "Atom"):
            return self._atom(node)
        if _is(node, RULEML, "Neg"):
            return {"op": "neg", "formulas": [self._condition(_nodes(node)[0])]}
        if _is(node, RULEML, "And") and node.get("style") == vocab.EXCLUSIVE_OR:
            children = _nodes(node)
            if not children or not _is(children[0], RULEML, "Or"):
                raise ValueError("a pf:exclusiveOr ruleml:And must start with a ruleml:Or")
            return {"op": "xor", "formulas": [self._condition(c) for c in _nodes(children[0])]}
        if _is(node, RULEML, "And", "Or"):
            formulas = [self._condition(c) for c in _nodes(node)]
            return {"op": local_name(node).lower(), "formulas": formulas}
        raise ValueError(f"a profile condition cannot hold ruleml:{local_name(node)}")

    def _atom(self, atom: "_Element") -> dict:
        rel, args, _ = _atom_parts(atom)
        source = self.links.get(_key(atom.get("key")))
        outcome = OUTCOME_OF.get(rel.get("iri"))
        if outcome or rel.get("iri") == vocab.HOLDS:
            target = args[0].get("iri")
            target = self._part(target, "st-") or self._part(target, "al-") or target
            words = _words(atom, "Paraphrase") or target
            node = {"op": "atom", "kind": "holds", "rel": words, "target": target}
            return node | {"outcome": outcome, "source": source}
        kind = "judgement" if _key(atom.get("key")) in self.judged else "fact"
        return {"op": "atom", "kind": kind, "rel": rel.text or "", "source": source}

    def _temporal(self, key: str) -> tuple[int, dict]:
        """A TemporalCharacteristic: a dated from_date or until."""
        tc = self.keyed[key]
        development = tc.find(lrml("hasStatusDevelopment")).get("iri")
        time = self.keyed[_key(tc.find(lrml("atTime")).get("keyref"))]
        data = [n for n in time.iter(ruleml("Data"))][0]
        item = {
            "kind": "until" if development == vocab.ENDS else "from_date",
            "paraphrase": _words(tc, "Comment") or NOT_GIVEN,
            "duration": None,
            "comment": _words(time, "Comment") or NOT_GIVEN,
            "date": data.text,
            "source": self.links.get(key),
        }
        return _position(key), item


def _position(key: str) -> int:
    match = TIME_KEY.match(key)
    return int(match.group(1)) if match else 1_000_000


class _Time:
    """A time item in the deontic content: a pf: time atom, or a judged pf:standard."""

    @staticmethod
    def of(reader: _Reader, node: "_Element") -> tuple[int, dict] | None:
        judged = _is(node, RULEML, "Operation") and node.get("type") == vocab.JUDGEMENT
        atom = _nodes(node)[0] if judged else node
        # In a constitutive `then` a time standard is a bare atom (PROFILE.md 7.3).
        standard = (
            judged
            or _is(atom, RULEML, "Atom")
            and _atom_parts(atom)[0].get("iri") == vocab.STANDARD
        )
        if not _is(atom, RULEML, "Atom"):
            return None
        rel, args, slots = _atom_parts(atom)
        args = [a for a in args if not _is(a, RULEML, "Var")]
        iri = rel.get("iri")
        if standard and iri != vocab.STANDARD or not standard and iri not in TIME_KIND_OF:
            return None
        key = _key(atom.get("key"))
        item: dict = {"kind": "standard" if standard else TIME_KIND_OF[iri]}
        item["paraphrase"] = args[0].text if standard else _words(atom, "Paraphrase")
        item["paraphrase"] = item["paraphrase"] or NOT_GIVEN
        item |= _Time.slots(slots)
        if item["duration"] is None:
            item["comment"] = _words(atom, "Comment") or NOT_GIVEN
        item["source"] = reader.links.get(key)
        return _position(key), item

    @staticmethod
    def slots(slots: dict[str, "_Element"]) -> dict:
        fields: dict = {"duration": None}
        expr = slots.get(vocab.HAS_DURATION)
        if expr is not None:
            _, _, parts = _atom_parts(expr)
            value = number(parts[vocab.NUMERIC_DURATION].text)
            fields["duration"] = {
                "numeric_duration": value,
                "unit_type": UNIT_OF[parts[vocab.UNIT_TYPE].get("iri")],
            }
        for field, iri in (
            ("comparator", vocab.COMPARATOR),
            ("has_beginning", vocab.HAS_BEGINNING),
            ("qualifier", vocab.QUALIFIER),
            ("date", vocab.IN_XSD_DATE),
        ):
            if iri in slots:
                fields[field] = slots[iri].text
        if vocab.BEGINNINGS in slots:
            fun, events, _ = _atom_parts(slots[vocab.BEGINNINGS])
            fields["beginnings"] = {
                "op": BEGINNING_OP_OF[fun.get("iri")],
                "events": [event.text for event in events],
            }
        if vocab.CONFORMS_TO in slots:
            fields["conforms_to"] = CONVENTION_OF[slots[vocab.CONFORMS_TO].get("iri")]
        return fields


class _Relations:
    """Override and Reparation elements, gathered into each owner's relations."""

    def __init__(self, reader: _Reader):
        self.reader = reader
        self.members = {
            tuple(_key(m.get("keyref")).removeprefix("st-") for m in node.findall(
                lrml("hasAlternative"))): _key(node.get("key")).removeprefix("al-")
            for node in reader.root.iter(lrml("Alternatives"))
        }  # fmt: skip

    def read(self) -> dict[str, list[dict]]:
        groups: dict[tuple[str, int], list[dict]] = {}
        for n, node in enumerate(self.reader.root.iter(lrml("Override"), lrml("Violation"))):
            owner, relation = self._relation(node)
            match = RELATION_KEY.match(_key(node.get("key")))
            position = int(match.group(1)) if match else 1_000_000 + n
            groups.setdefault((owner, position), []).append(relation)
        out: dict[str, list[dict]] = {}
        for (owner, _), relations in sorted(groups.items(), key=lambda g: g[0][1]):
            out.setdefault(owner, []).append(self._merge(relations))
        return out

    def _merge(self, relations: list[dict]) -> dict:
        """Elements written once per member of an ambiguous target are one relation."""
        if len(relations) == 1:
            return relations[0]
        targets = tuple(r["target"] for r in relations)
        if targets not in self.members:
            raise ValueError(f"relations to {targets} name no lrml:Alternatives' members")
        return relations[0] | {"target": self.members[targets]}

    def _relation(self, node: "_Element") -> tuple[str, dict]:
        """An Override, or a reparation: the Violation in the remedy's antecedent.

        A remedy's native Reparation elements (`rn-`, PROFILE.md 8.2) repeat what its
        Violations state, and the checker holds them to it, so they are not read.
        """
        if local_name(node) == "Override":
            owner, target, kind = node.get("over"), node.get("under"), "override"
        else:
            statement = next(a for a in node.iterancestors() if _is(a, LRML, *STATEMENTS))
            owner, kind = statement.get("key"), "reparation"
            target = node.get("keyref")
        relation = {
            "type": kind,
            "target": self._target(target),
            "inferred": node.get("type") == vocab.INFERRED,
            "source": self.reader.links.get(_key(node.get("key"))),
        }
        return _key(owner).removeprefix("st-"), relation

    def _target(self, keyref: str | None) -> str:
        node = self.reader.keyed.get(_key(keyref))
        if node is not None and _is(node, LRML, "Source"):
            return node.get("sameAs")
        if node is not None and _is(node, LRML, *STATEMENTS):
            return _key(keyref).removeprefix("st-")
        raise ValueError(f"relation target {keyref!r} names no statement and no source")


def _scoped(antecedent: "_Element") -> tuple["_Element | None", "_Element | None"]:
    """A rule's scope, and the rest of its antecedent.

    A scope is the first formula of an And keyed `cn-a-<s>`; the second, if any, is the
    rest (PROFILE.md 6.1). Without that And there is no scope.
    """
    if not _key(antecedent.get("key")).startswith("cn-a-"):
        return None, antecedent
    formulas = _nodes(antecedent)
    return formulas[0], (formulas[1] if len(formulas) > 1 else None)


def _own_conditions(antecedent: "_Element") -> "_Element | None":
    """A rule's own conditions, without the breach a remedy's antecedent adds.

    The breach is an lrml:Violation, or an Or of them keyed `cn-b-<s>`; with conditions
    of its own too, the antecedent is an And keyed `cn-r-<s>` of the two (PROFILE.md 8.2).
    """
    key = _key(antecedent.get("key"))
    if _is(antecedent, LRML, "Violation") or key.startswith("cn-b-"):
        return None
    if key.startswith("cn-r-"):
        return _nodes(antecedent)[0]
    return antecedent
