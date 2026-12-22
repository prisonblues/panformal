"""Write a model document as a panformal profile document (docs/PROFILE.md).

The writer always builds the normalized serialization. The compact one is made from
it by deleting the tags of skippable edges, which is how the specification defines it
(3.8, 5.7.2).

The document's top-level children come in the three tiers the schema requires:
metadata (legal references, sources, roles, jurisdictions, quotes, times), then
associations, then statements. Each statement's own elements form its fragment (D1).
"""

import base64
import hashlib
from typing import TYPE_CHECKING

from ... import _native, vocab
from ...model import canonical, dump, is_external
from .. import Written
from ._parts import Parts, edge, new, sub
from ._profile import decimal, part_iri, provision_iri, selector
from ._xml import NSMAP, XML_BASE, XSI, compactify, lrml, ruleml, serialize

if TYPE_CHECKING:
    from lxml.etree import _Element

DEONTIC = {
    "obligation": "Obligation",
    "prohibition": "Prohibition",
    "permission": "Permission",
    "right": "Right",
}
JUNCTION = {"and": "And", "or": "Or"}
TEMPORAL_FIELDS = {"kind", "paraphrase", "comment", "date", "source"}


def write_normalized(doc: dict) -> Written:
    if "ruleml" in doc:
        from ._structure import write_structure

        return write_structure(doc, compact=False)
    return _native.write(doc, "legalruleml") or _write(doc, compact=False)


def write_compact(doc: dict) -> Written:
    if "ruleml" in doc:
        from ._structure import write_structure

        return write_structure(doc, compact=True)
    return _native.write(doc, "legalruleml-compact") or _write(doc, compact=True)


def base_of(doc: dict) -> str:
    """The document's base IRI: its own, or one derived from its content (RFC 6920)."""
    if doc.get("base"):
        return doc["base"]
    raw = hashlib.sha256(dump(canonical(doc)).encode("utf-8")).digest()
    return "ni:///sha-256;" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _write(doc: dict, compact: bool) -> Written:
    from lxml import etree

    writer = _Writer(doc)
    register = writer.register()
    statements = {s["key"]: writer.statement(s) for s in doc["statements"]}
    writer.judged_in_conclusions()
    root = etree.Element(lrml("LegalRuleML"), nsmap=NSMAP)
    root.set(XML_BASE, writer.base)
    root.set("type", vocab.DOCUMENT)
    everything = [register, *statements.values()]
    root.extend(writer.header())
    for tier in ("meta", "associations", "text"):
        for parts in everything:
            root.extend(getattr(parts, tier))
    # Compacting unwraps each top-level edge, leaving its one child in place.
    tops = {
        sid: [e[0] if compact else e for e in parts.meta + parts.associations + parts.text]
        for sid, parts in statements.items()
    }
    if compact:
        compactify(root)
    fragments = {sid: _fragment(nodes) for sid, nodes in tops.items()}
    # Last, since it indents the document in place.
    text = serialize(root, declaration=True, in_place=True)
    return Written(text=text, fragments=fragments)


def _fragment(nodes: list["_Element"]) -> str:
    """One statement's top-level elements, each serialized on its own."""
    return "".join(serialize(n, declaration=False) for n in nodes)


class _Writer:
    """Builds one document. Collects legal references, acts and jurisdictions as it goes."""

    def __init__(self, doc: dict):
        self.doc = doc
        self.base = base_of(doc)
        self.primary = doc["primary_source"]["same_as"]
        self.labels = {r["key"]: r["label"] for r in doc.get("roles", [])}
        self.references: dict[tuple[str, str], str] = {}
        self.acts: dict[str, str] = {self.primary: "ls-1"}
        self.jurisdictions: dict[str, str] = {}
        self.judged: list[str] = []  # judgement atoms in constitutive conclusions
        self.register_statements: _Element | None = None
        self.members = {
            s["key"]: [a["statement"]["key"] for a in s["alternatives"]]
            for s in doc["statements"]
            if "alternatives" in s
        }
        singles = [a["statement"] for s in doc["statements"] for a in s.get("alternatives", [])]
        singles += [s for s in doc["statements"] if "alternatives" not in s]
        self.modality = {s["key"]: s["modality"] for s in singles}
        self.overridden = {
            key
            for s in singles
            for r in s.get("relations", [])
            if r["type"] == "override"
            for key in self.members.get(r["target"], [r["target"]])
        }

    # --- the header, built last: what the statements cite --------------------------

    def header(self) -> list["_Element"]:
        edges = []
        if self.references:
            edges.append(self._references())
        edges.append(self._acts())
        if self.doc.get("roles"):
            edges.append(self._roles())
        if self.jurisdictions:
            edges.append(self._jurisdictions())
        return edges

    def _references(self) -> "_Element":
        collection = new(lrml("LegalReferences"), {"key": "legal-references"})
        for (source, ref_id), key in self.references.items():
            attrs = {"refersTo": key, "refID": ref_id, "refIDSystemSource": source}
            sub(sub(collection, lrml("hasLegalReference")), lrml("LegalReference"), attrs)
        return edge("hasLegalReferences", collection)

    def _acts(self) -> "_Element":
        collection = new(lrml("LegalSources"), {"key": "legal-sources"})
        for iri, key in self.acts.items():
            attrs = {"key": key, "sameAs": iri}
            if iri == self.primary:
                attrs["type"] = vocab.PRIMARY_SOURCE
            sub(sub(collection, lrml("hasLegalSource")), lrml("LegalSource"), attrs)
        return edge("hasLegalSources", collection)

    def _roles(self) -> "_Element":
        collection = new(lrml("Roles"), {"key": "roles"})
        for role in self.doc["roles"]:
            sub(sub(collection, lrml("hasRole")), lrml("Role"), {"key": f"pa-{role['key']}"})
        return edge("hasRoles", collection)

    def _jurisdictions(self) -> "_Element":
        collection = new(lrml("Jurisdictions"), {"key": "jurisdictions"})
        for iri, key in self.jurisdictions.items():
            member = sub(collection, lrml("hasJurisdiction"))
            sub(member, lrml("Jurisdiction"), {"key": key, "sameAs": iri})
        return edge("hasJurisdictions", collection)

    # --- source links ----------------------------------------------------------------

    def link(self, parts: Parts, link: dict | None, target: str) -> None:
        """One Association: the provision and the quote, applied to `target`."""
        if link is None:
            return
        source = link["system_source"]
        applied = []
        if link.get("ref_id"):
            key = (source, link["ref_id"])
            applied.append(self.references.setdefault(key, f"lr-{len(self.references) + 1}"))
        if "quote" in link:
            scope = provision_iri(source, link.get("ref_id")) or source
            applied.append(parts.quote(selector(scope, link["quote"], link.get("prefix"))))
        if not applied:
            applied.append(self.acts.setdefault(source, f"ls-{len(self.acts) + 1}"))
        association = parts.association()
        for key in applied:
            sub(association, lrml("appliesSource"), {"keyref": f"#{key}"})
        sub(association, lrml("toTarget"), {"keyref": f"#{target}"})

    def jurisdiction(self, parts: Parts, statement: dict, target: str) -> None:
        iri = statement.get("jurisdiction")
        if iri:
            key = self.jurisdictions.setdefault(iri, f"ju-{len(self.jurisdictions) + 1}")
            association = parts.association()
            sub(association, lrml("appliesJurisdiction"), {"keyref": f"#{key}"})
            sub(association, lrml("toTarget"), {"keyref": f"#{target}"})

    # --- the register: facts about the source, the roles and the terms ------------

    def register(self) -> Parts:
        parts = Parts(
            "register",
            quotes="register-quotes",
            associations="register-associations",
            quote_key="rq-{n}",
        )
        facts = [self._fact("fs-document", self._document_facts())]
        source = self._source_facts()
        if source:
            facts.append(self._fact("fs-source", source))
        for role in self.doc.get("roles", []):
            facts.append(self._fact(f"fs-pa-{role['key']}", self._role_facts(role)))
            self.link(parts, role.get("source"), f"pa-{role['key']}")
        for term in self.doc.get("terms", []):
            facts.append(self._fact(f"te-{term['key']}", self._term_facts(term)))
            self.link(parts, term.get("source"), f"tl-{term['key']}")
            self.link(parts, term.get("is_defined_by"), f"td-{term['key']}")
        collection = new(lrml("Statements"), {"key": "register"})
        for fact in facts:
            sub(collection, lrml("hasStatement")).append(fact)
        parts.text.append(edge("hasStatements", collection))
        self.register_statements = collection
        return parts

    def judged_in_conclusions(self) -> None:
        """Mark each judgement atom in a constitutive conclusion (PROFILE.md 7.2).

        LegalRuleML 1.0 allows only atoms in a conjunction in a rule's `then`, so such an
        atom cannot sit inside a pf:Judgement Operation; the register types it instead.
        """
        if not self.judged:
            return
        facts = [
            _fact_atom(vocab.RDF_TYPE, _ind(part_iri(self.base, key)), _ind(vocab.JUDGEMENT))
            for key in self.judged
        ]
        fact = self._fact("fs-judged", facts)
        sub(self.register_statements, lrml("hasStatement")).append(fact)

    def _fact(self, key: str, atoms: list["_Element"]) -> "_Element":
        statement = new(lrml("FactualStatement"), {"key": key})
        template = sub(statement, lrml("hasTemplate"))
        if len(atoms) == 1:
            template.append(atoms[0])
        else:
            template.append(_junction("And", atoms))
        return statement

    def _document_facts(self) -> list["_Element"]:
        """The profile version, and whether the base was derived from the content."""
        facts = [_fact_atom(vocab.CONFORMS_TO, _ind(self.base), _ind(vocab.PROFILE_VERSION_IRI))]
        if not self.doc.get("base"):
            facts.append(_fact_atom(vocab.DERIVED_BASE, _ind(self.base)))
        return facts

    def _source_facts(self) -> list["_Element"]:
        source = self.doc["primary_source"]
        facts = []
        for field, predicate, kind in (
            ("title", vocab.TITLE, "xs:string"),
            ("version_date", vocab.VERSION_DATE, "xs:date"),
            ("language", vocab.LANGUAGE, "xs:language"),
        ):
            if source.get(field):
                facts.append(_fact_atom(predicate, _ind(self.primary), _data(kind, source[field])))
        return facts

    def _role_facts(self, role: dict) -> list["_Element"]:
        iri = _ind(part_iri(self.base, f"pa-{role['key']}"))
        facts = [_fact_atom(vocab.LABEL, iri, _data("xs:string", role["label"]))]
        if role.get("sub_class_of"):
            parent = _ind(part_iri(self.base, f"pa-{role['sub_class_of']}"))
            child = _ind(part_iri(self.base, f"pa-{role['key']}"))
            facts.append(_fact_atom(vocab.SUB_CLASS_OF, child, parent))
        return facts

    def _term_facts(self, term: dict) -> list["_Element"]:
        iri = part_iri(self.base, f"te-{term['key']}")
        label = _data("xs:string", term["label"])
        facts = [_fact_atom(vocab.LABEL, _ind(iri), label, key=f":tl-{term['key']}")]
        defined_by = term.get("is_defined_by")
        if defined_by:
            act = _ind(defined_by["system_source"])
            atom = _fact_atom(vocab.IS_DEFINED_BY, _ind(iri), act, key=f":td-{term['key']}")
            facts.append(atom)
        return facts

    # --- statements --------------------------------------------------------------------

    def statement(self, statement: dict) -> Parts:
        parts = Parts(statement["key"])
        if "alternatives" in statement:
            self._ambiguous(parts, statement)
        else:
            self._single(parts, statement, None)
        return parts

    def _ambiguous(self, parts: Parts, statement: dict) -> None:
        sid = statement["key"]
        alternatives = new(lrml("Alternatives"), {"key": f"al-{sid}"})
        _comment(alternatives, statement["question"])
        for alternative in statement["alternatives"]:
            keyref = f"#st-{alternative['statement']['key']}"
            sub(alternatives, lrml("hasAlternative"), {"keyref": keyref})
        self.link(parts, statement["source"], f"al-{sid}")
        self.jurisdiction(parts, statement, f"al-{sid}")
        parts.text.append(edge("hasAlternatives", alternatives))
        parts.context(f"al-{sid}", "appliesAlternatives")
        for alternative in statement["alternatives"]:
            inner = Parts(alternative["statement"]["key"])
            self._single(inner, alternative["statement"], alternative)
            parts.absorb(inner)

    def _single(self, parts: Parts, statement: dict, alternative: dict | None) -> None:
        sid = statement["key"]
        constitutive = statement["modality"] is None
        tag = "ConstitutiveStatement" if constitutive else "PrescriptiveStatement"
        node = new(lrml(tag), {"key": f"st-{sid}"})
        if alternative is not None:
            if alternative["primary"]:
                node.set("type", vocab.PRIMARY_READING)
            _comment(node, alternative["answer"])
        self.link(parts, statement["source"], f"st-{sid}")
        self.jurisdiction(parts, statement, f"st-{sid}")
        rule = sub(sub(node, lrml("hasTemplate")), ruleml("Rule"), {"key": f":ru-{sid}"})
        _comment(rule, statement.get("description"))
        if statement.get("closed"):
            rule.set("style", vocab.CLOSED_IN_SCOPE if statement.get("scope") else vocab.CLOSED)
        relations = _Relations(self, parts, statement)
        antecedent = self._antecedent(parts, statement, relations.breach())
        if antecedent is not None:
            sub(rule, ruleml("if")).append(antecedent)
        sub(rule, ruleml("then")).append(self._head(parts, statement))
        collection = new(lrml("Statements"), {"key": f"ss-{sid}"})
        sub(collection, lrml("hasStatement")).append(node)
        for extra in relations.statements():
            sub(collection, lrml("hasStatement")).append(extra)
        parts.context(f"st-{sid}", "inScope")
        parts.text.append(edge("hasStatements", collection))

    def _antecedent(
        self, parts: Parts, statement: dict, breach: "_Element | None"
    ) -> "_Element | None":
        """The statement's scope, its own conditions, and for a remedy the breach it
        repairs.

        A remedy applies only when its own conditions hold and a statement it repairs
        is violated, so both are in its rule's antecedent (PROFILE.md 8.2). A scope
        comes first, in an And keyed `cn-a-<s>` around the rest (PROFILE.md 6.1).
        """
        sid = statement["key"]
        formulas = _Formulas(self, parts, sid)
        own = formulas.root(statement["if"], "c") if statement.get("if") else None
        rest = own if breach is None else breach
        if own is not None and breach is not None:
            rest = _junction("And", [own, breach], key=f":cn-r-{sid}")
        if not statement.get("scope"):
            return rest
        scope = formulas.root(statement["scope"], "s")
        formulas = [scope] if rest is None else [scope, rest]
        return _junction("And", formulas, key=f":cn-a-{sid}")

    def _head(self, parts: Parts, statement: dict) -> "_Element":
        sid = statement["key"]
        content = self._content(parts, statement)
        if statement["modality"] is None:
            return content
        deontic = new(lrml(DEONTIC[statement["modality"]]), {"key": f"dn-{sid}"})
        _paraphrase(deontic, statement.get("paraphrase"))
        for field, role in (("bearer", "Bearer"), ("auxiliary_party", "AuxiliaryParty")):
            if statement.get(field):
                slot = sub(deontic, ruleml("slot"))
                sub(slot, lrml(role))
                slot.append(self._party(statement[field]))
        sub(deontic, ruleml("formula")).append(content)
        return deontic

    def _party(self, key: str) -> "_Element":
        party = _ind(part_iri(self.base, f"pa-{key}"))
        party.text = self.labels[key]
        return party

    def _content(self, parts: Parts, statement: dict) -> "_Element":
        """The action, then the requirements, then the time items, as one formula.

        With time items in it, the content is `Exists occurrence (...)`: the action atom
        and every time item take the same variable as their first argument, so each
        time item speaks of the same occurrence of the action (PROFILE.md 7.2).
        """
        sid = statement["key"]
        times = _Times(self, parts, statement).content()
        formulas = [self._action(parts, statement, occurrence=bool(times))]
        if statement.get("requirements"):
            holder = new(ruleml("formula"))
            requirements = _Formulas(self, parts, sid, conclusion=statement["modality"] is None)
            requirements.condition(statement["requirements"], "q", holder)
            formulas.append(holder[0])
        formulas += times
        if len(formulas) == 1:
            return formulas[0]
        content = _junction("And", formulas, key=f":ct-{sid}")
        if not times:
            return content
        exists = new(ruleml("Exists"), {"key": f":ex-{sid}"})
        sub(sub(exists, ruleml("declare")), ruleml("Var")).text = vocab.OCCURRENCE
        sub(exists, ruleml("formula")).append(content)
        return exists

    def _action(self, parts: Parts, statement: dict, occurrence: bool) -> "_Element":
        sid = statement["key"]
        action, obj = statement["action"], statement.get("object")
        atom = new(ruleml("Atom"), {"key": f":ac-{sid}"})
        if statement["modality"] is None:
            _paraphrase(atom, statement.get("paraphrase"))
        sub(sub(atom, ruleml("op")), ruleml("Rel")).text = action["text"]
        self.link(parts, action.get("source"), f"ac-{sid}")
        if occurrence:
            sub(atom, ruleml("arg"), {"index": "1"}).append(_occurrence())
        if obj:
            arg = sub(atom, ruleml("arg"), {"index": str(1 + occurrence)})
            sub(arg, ruleml("Ind"), {"key": f":ob-{sid}"}).text = obj["text"]
            self.link(parts, obj.get("source"), f"ob-{sid}")
        if statement["modality"] is None:
            for field, key in (
                ("bearer", vocab.BEARER),
                ("auxiliary_party", vocab.AUXILIARY_PARTY),
            ):
                if statement.get(field):
                    _slot(atom, key, self._party(statement[field]))
            presumption = statement.get("presumption")
            if presumption:
                iri = vocab.PRESUMPTIONS[presumption["kind"]]
                kind = new(ruleml("Ind"), {"key": f":pr-{sid}", "iri": iri})
                self.link(parts, presumption.get("source"), f"pr-{sid}")
                _slot(atom, vocab.PRESUMPTION, kind)
                if presumption.get("burden"):
                    _slot(atom, vocab.BURDEN, self._party(presumption["burden"]))
        return atom

    def target_iri(self, key: str) -> str:
        """The IRI of a statement of this document, or of an ambiguous one."""
        prefix = "al" if key in self.members else "st"
        return part_iri(self.base, f"{prefix}-{key}")


class _Formulas:
    """Condition trees: facts, judgements and references, with And, Or, Xor and Neg."""

    def __init__(self, writer: _Writer, parts: Parts, sid: str, conclusion: bool = False):
        self.writer, self.parts, self.sid = writer, parts, sid
        self.conclusion = conclusion  # in a constitutive statement's `then`

    def condition(self, node: dict, path: str, parent: "_Element") -> None:
        parent.append(self._node(node, path))

    def root(self, node: dict, path: str) -> "_Element":
        """A whole tree (the scope `s`, the conditions `c`) as one element."""
        return self._node(node, path)

    def _node(self, node: dict, path: str, *, link: bool = True) -> "_Element":
        sid = self.sid
        if node["op"] == "atom":
            return self._atom(node, path, link=link)
        if node["op"] == "neg":
            negation = new(ruleml("Neg"), {"key": f":cn-{path}-{sid}"})
            sub(negation, ruleml("strong")).append(
                self._node(node["formulas"][0], f"{path}.0", link=link)
            )
            return negation
        if node["op"] == "xor":
            return self._xor(node["formulas"], path, link=link)
        children = [self._node(c, f"{path}.{k}", link=link) for k, c in enumerate(node["formulas"])]
        return _junction(JUNCTION[node["op"]], children, key=f":cn-{path}-{sid}")

    def _xor(self, formulas: list[dict], path: str, *, link: bool = True) -> "_Element":
        """Lower exclusive OR to LegalRuleML 1.0: (Or c_0..c_n) And pairwise Neg(And c_i c_j).

        Marked with @style=pf:exclusiveOr on the outer ruleml:And so a profile reader
        recovers the xor node losslessly while any LegalRuleML 1.0 reasoner evaluates
        exact exclusive-OR semantics directly.
        """
        sid = self.sid
        primary = [self._node(c, f"{path}.{k}", link=link) for k, c in enumerate(formulas)]
        parts: list[_Element] = [_junction("Or", primary, key=f":cn-{path}.atleast-{sid}")]
        for i in range(len(formulas)):
            for j in range(i + 1, len(formulas)):
                pair = _junction(
                    "And",
                    [
                        self._node(formulas[i], f"{path}.pair-{i}-{j}.0", link=False),
                        self._node(formulas[j], f"{path}.pair-{i}-{j}.1", link=False),
                    ],
                    key=f":cn-{path}.pair-{i}-{j}-{sid}",
                )
                neg = new(ruleml("Neg"), {"key": f":cn-{path}.ex-{i}-{j}-{sid}"})
                sub(neg, ruleml("strong")).append(pair)
                parts.append(neg)
        outer = _junction("And", parts, key=f":cn-{path}-{sid}")
        outer.set("style", vocab.EXCLUSIVE_OR)
        return outer

    def _atom(self, node: dict, path: str, *, link: bool = True) -> "_Element":
        key = f"at-{path}-{self.sid}"
        atom = new(ruleml("Atom"), {"key": f":{key}"})
        if link:
            self.writer.link(self.parts, node.get("source"), key)
        if node["kind"] == "holds":
            _paraphrase(atom, node["rel"])
            relation = vocab.OUTCOMES[node["outcome"]] if "outcome" in node else vocab.HOLDS
            sub(sub(atom, ruleml("op")), ruleml("Rel"), {"iri": relation})
            target = node["target"]
            iri = target if is_external(target) else self.writer.target_iri(target)
            sub(atom, ruleml("arg"), {"index": "1"}).append(_ind(iri))
            return atom
        sub(sub(atom, ruleml("op")), ruleml("Rel")).text = node["rel"]
        if node["kind"] != "judgement":
            return atom
        if self.conclusion:
            self.writer.judged.append(key)
            return atom
        return _judgement(atom)


class _Times:
    """A statement's time items: conjuncts of its content, or TemporalCharacteristics."""

    def __init__(self, writer: _Writer, parts: Parts, statement: dict):
        self.writer, self.parts, self.statement = writer, parts, statement

    def content(self) -> list["_Element"]:
        out = []
        for j, item in enumerate(self.statement.get("times", [])):
            if is_temporal(item):
                self._temporal(j, item)
            else:
                out.append(self._item(j, item))
        return out

    def _item(self, j: int, item: dict) -> "_Element":
        key = f"ti-{j}-{self.statement['key']}"
        atom = new(ruleml("Atom"), {"key": f":{key}"})
        self.writer.link(self.parts, item.get("source"), key)
        standard = item["kind"] == "standard"
        _comment(atom, item.get("comment"))
        if not standard:
            _paraphrase(atom, item["paraphrase"])
        kind = vocab.STANDARD if standard else vocab.TIME_KINDS[item["kind"]]
        sub(sub(atom, ruleml("op")), ruleml("Rel"), {"iri": kind})
        sub(atom, ruleml("arg"), {"index": "1"}).append(_occurrence())
        if standard:
            sub(atom, ruleml("arg"), {"index": "2"}).append(_data("xs:string", item["paraphrase"]))
        for key, value in _time_slots(item):
            _slot(atom, key, value)
        conclusion = self.statement["modality"] is None  # only atoms in a `then` (7.3)
        return _judgement(atom) if standard and not conclusion else atom

    def _temporal(self, j: int, item: dict) -> None:
        """A dated from_date or until: when the norm applies (4.3.5)."""
        sid = self.statement["key"]
        time = self.parts.time(f":tm-{j}-{sid}")
        _comment(time, item["comment"])
        sub(time, ruleml("arg"), {"index": "1"}).append(_data("xs:date", item["date"]))
        tc = self.parts.temporal_characteristic(f"tc-{j}-{sid}")
        _comment(tc, item["paraphrase"])
        sub(tc, lrml("forStatus"), {"iri": vocab.APPLICABLE})
        development = vocab.STARTS if item["kind"] == "from_date" else vocab.ENDS
        sub(tc, lrml("hasStatusDevelopment"), {"iri": development})
        sub(tc, lrml("atTime"), {"keyref": f"#tm-{j}-{sid}"})
        self.writer.link(self.parts, item.get("source"), f"tc-{j}-{sid}")
        association = self.parts.association()
        sub(association, lrml("appliesTemporalCharacteristic"), {"keyref": f"#tc-{j}-{sid}"})
        sub(association, lrml("toTarget"), {"keyref": f"#st-{sid}"})


def is_temporal(item: dict) -> bool:
    """A from_date or until that is a calendar date and nothing more: no duration either."""
    if item["kind"] not in ("from_date", "until") or not item.get("date"):
        return False
    return all(value is None or key in TEMPORAL_FIELDS for key, value in item.items())


def _time_slots(item: dict) -> list[tuple[str, "_Element"]]:
    slots = []
    duration = item.get("duration")
    if duration:
        expr = new(ruleml("Expr"))
        sub(sub(expr, ruleml("op")), ruleml("Fun"), {"iri": vocab.DURATION})
        _slot(
            expr, vocab.NUMERIC_DURATION, _data("xs:decimal", decimal(duration["numeric_duration"]))
        )
        _slot(expr, vocab.UNIT_TYPE, _ind(vocab.UNITS[duration["unit_type"]]))
        slots.append((vocab.HAS_DURATION, expr))
    if item.get("comparator"):
        slots.append((vocab.COMPARATOR, _data("xs:string", item["comparator"])))
    if item.get("has_beginning"):
        begins = new(ruleml("Ind"))
        begins.text = item["has_beginning"]
        slots.append((vocab.HAS_BEGINNING, begins))
    if item.get("beginnings"):
        slots.append((vocab.BEGINNINGS, _beginnings(item["beginnings"])))
    if item.get("conforms_to"):
        slots.append((vocab.CONFORMS_TO, _ind(vocab.CONVENTIONS[item["conforms_to"]])))
    if item.get("qualifier"):
        slots.append((vocab.QUALIFIER, _data("xs:string", item["qualifier"])))
    if item.get("date"):
        slots.append((vocab.IN_XSD_DATE, _data("xs:date", item["date"])))
    return slots


def _beginnings(value: dict) -> "_Element":
    """`latest(event, event, ...)`, a term whose arguments are the events' words."""
    expr = new(ruleml("Expr"))
    sub(sub(expr, ruleml("op")), ruleml("Fun"), {"iri": vocab.BEGINNING_OPS[value["op"]]})
    for i, words in enumerate(value["events"], 1):
        sub(sub(expr, ruleml("arg"), {"index": str(i)}), ruleml("Ind")).text = words
    return expr


class _Relations:
    """Override and Reparation statements for one statement's relations (4.2.1, 4.2.3)."""

    def __init__(self, writer: _Writer, parts: Parts, statement: dict):
        self.writer, self.parts, self.statement = writer, parts, statement
        self.sid = statement["key"]

    def statements(self) -> list["_Element"]:
        """OverrideStatements, and for a remedy that a PenaltyStatement carries whole,
        its ReparationStatements and that PenaltyStatement."""
        out = []
        for j, relation in self._of("override"):
            for path, target in self._targets(j, relation):
                out.append(self._override(path, relation, target))
        if not self._native():
            return out
        for j, relation in self._of("reparation"):
            for path, target in self._targets(j, relation):
                out.append(self._reparation(path, relation, target))
        return out + [self._penalty()]

    def breach(self) -> "_Element | None":
        """The violation of each statement this one repairs, as one formula, or None.

        One lrml:Violation per Legal Rule a reparation names (each member of an
        ambiguous target), keyed as the relation; more than one are joined by Or.
        """
        violations = []
        for j, relation in self._of("reparation"):
            for path, target in self._targets(j, relation):
                key = f"re-{path}-{self.sid}"
                node = new(lrml("Violation"), {"key": key, "keyref": target})
                if relation["inferred"]:
                    node.set("type", vocab.INFERRED)
                self.writer.link(self.parts, relation.get("source"), key)
                violations.append(node)
        if len(violations) < 2:
            return violations[0] if violations else None
        return _junction("Or", violations, key=f":cn-b-{self.sid}")

    def _of(self, kind: str) -> list[tuple[int, dict]]:
        relations = self.statement.get("relations", [])
        return [(j, r) for j, r in enumerate(relations) if r["type"] == kind]

    def _native(self) -> bool:
        """Whether a PenaltyStatement can carry this remedy whole (PROFILE.md 8.2).

        Only a deontic with no conditions of its own, no date of application and no
        statement overriding it, repairing obligations and prohibitions of this
        document: then a consumer that follows the Reparation sees the whole remedy.
        """
        statement, writer = self.statement, self.writer
        if not self._of("reparation") or statement["modality"] is None:
            return False
        if statement.get("if") or statement.get("scope"):
            return False
        if any(is_temporal(t) for t in statement.get("times", [])):
            return False
        if self.sid in writer.overridden:
            return False
        targets = [
            key
            for _, r in self._of("reparation")
            for key in writer.members.get(r["target"], [r["target"]])
        ]
        return all(writer.modality.get(t) in ("obligation", "prohibition") for t in targets)

    def _targets(self, j: int, relation: dict) -> list[tuple[str, str]]:
        """One element per Legal Rule the relation names: an ambiguous target's members."""
        target = relation["target"]
        if is_external(target):
            key = f"sr-{j}-{self.sid}"
            self.parts.source(key, target)
            return [(f"{j}", f"#{key}")]
        members = self.writer.members.get(target)
        if members is None:
            return [(f"{j}", f"#st-{target}")]
        return [(f"{j}.{k}", f"#st-{member}") for k, member in enumerate(members)]

    def _override(self, path: str, relation: dict, target: str) -> "_Element":
        key = f"re-{path}-{self.sid}"
        node = new(lrml("Override"), {"key": key, "over": f"#st-{self.sid}", "under": target})
        if relation["inferred"]:
            node.set("type", vocab.INFERRED)
        self.writer.link(self.parts, relation.get("source"), key)
        return _wrap("OverrideStatement", f"rs-{path}-{self.sid}", node)

    def _reparation(self, path: str, relation: dict, target: str) -> "_Element":
        """The native form of a reparation the Violation `re-<path>` already states."""
        node = new(lrml("Reparation"), {"key": f"rn-{path}-{self.sid}"})
        sub(node, lrml("appliesPenalty"), {"keyref": f"#pn-{self.sid}"})
        sub(node, lrml("toPrescriptiveStatement"), {"keyref": target})
        if relation["inferred"]:
            node.set("type", vocab.INFERRED)
        return _wrap("ReparationStatement", f"rs-{path}-{self.sid}", node)

    def _penalty(self) -> "_Element":
        """The remedy is this statement's own deontic, named by a bare keyref."""
        tag = DEONTIC[self.statement["modality"]]
        template = new(lrml(tag), {"keyref": f"#dn-{self.sid}"})
        penalty = new(lrml("PenaltyStatement"), {"key": f"pn-{self.sid}"})
        sub(penalty, lrml("hasTemplate")).append(template)
        return penalty


# --- small builders ------------------------------------------------------------------


def _wrap(tag: str, key: str, node: "_Element") -> "_Element":
    statement = new(lrml(tag), {"key": key})
    sub(statement, lrml("hasTemplate")).append(node)
    return statement


def _occurrence() -> "_Element":
    var = new(ruleml("Var"))
    var.text = vocab.OCCURRENCE
    return var


def _ind(iri: str) -> "_Element":
    return new(ruleml("Ind"), {"iri": iri})


def _data(kind: str, text: str) -> "_Element":
    data = new(ruleml("Data"))
    data.set(f"{{{XSI}}}type", kind)
    data.text = text
    return data


def _slot(parent: "_Element", key: str, filler: "_Element") -> None:
    slot = sub(parent, ruleml("slot"))
    slot.append(_ind(key))
    slot.append(filler)


def _fact_atom(predicate: str, *args: "_Element", key: str | None = None) -> "_Element":
    atom = new(ruleml("Atom"), {"key": key} if key else None)
    sub(sub(atom, ruleml("op")), ruleml("Rel"), {"iri": predicate})
    for index, arg in enumerate(args, 1):
        sub(atom, ruleml("arg"), {"index": str(index)}).append(arg)
    return atom


def _junction(tag: str, children: list["_Element"], key: str | None = None) -> "_Element":
    node = new(ruleml(tag), {"key": key} if key else None)
    for index, child in enumerate(children, 1):
        sub(node, ruleml("formula"), {"index": str(index)}).append(child)
    return node


def _judgement(atom: "_Element") -> "_Element":
    """The generic Operation (5.6) typed pf:Judgement: a person decides the atom."""
    operation = new(ruleml("Operation"), {"type": vocab.JUDGEMENT})
    sub(operation, ruleml("formula"), {"index": "1"}).append(atom)
    return operation


def _comment(node: "_Element", text: str | None) -> None:
    if text:
        sub(sub(node, lrml("hasComment")), lrml("Comment")).text = text


def _paraphrase(node: "_Element", text: str | None) -> None:
    if text:
        sub(sub(node, lrml("hasParaphrase")), lrml("Paraphrase")).text = text
