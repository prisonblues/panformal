"""The conformance rules of the panformal profile, C1 to C26 (docs/PROFILE.md, section 13).

`check(text)` returns every rule a document breaks, as model Issues whose message starts
with the rule's number. C1 validates the input against the OASIS XSD of its own
serialization. The other rules run on the compact form, so they read both
serializations the same way.
"""

import re
from functools import cache
from importlib.resources import files
from typing import TYPE_CHECKING

from ... import vocab
from ...model import Issue
from ._profile import (
    REGISTER_PREDICATES,
    RELATION_KEY,
    TIME_SLOTS,
    parse_selector,
    provision_iri,
)
from ._xml import (
    LRML,
    RULEML,
    XML_BASE,
    XSI,
    compactify,
    is_skippable,
    local_name,
    lrml,
    namespace,
    parse,
    ruleml,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from lxml.etree import XMLSchema, _Element

IRI = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:[^\s<>\"{}|\\^`]*$")
STATEMENTS = ("PrescriptiveStatement", "ConstitutiveStatement")
MODALITIES = ("Obligation", "Prohibition", "Permission", "Right")
TIME_RELS = frozenset(vocab.TIME_KINDS.values())
# The relations of a condition that another statement or provision decides.
REFERENCES = frozenset({vocab.HOLDS, *vocab.OUTCOMES.values()})
COMPARATORS = {"<=", "<", ">=", ">"}
ATTRIBUTE_NAMESPACES = {"", "http://www.w3.org/XML/1998/namespace", XSI}
LAST_RULE = 26
PARTY_SLOTS = (vocab.BEARER, vocab.AUXILIARY_PARTY, vocab.BURDEN)
SLOT_TERMS = {
    vocab.COMPARATOR,
    vocab.QUALIFIER,
    vocab.BEGINNINGS,
    vocab.BEARER,
    vocab.AUXILIARY_PARTY,
    vocab.PRESUMPTION,
    vocab.BURDEN,
}

# Qualified tags ({namespace}local), so a test of a node's kind compares element.tag.
STATEMENT_TAGS = tuple(lrml(name) for name in STATEMENTS)
MODALITY_TAGS = tuple(lrml(name) for name in MODALITIES)
DUTIES = (lrml("Obligation"), lrml("Prohibition"))
PARTIES = (lrml("Bearer"), lrml("AuxiliaryParty"))
TEXT_ONLY = (lrml("Comment"), lrml("Paraphrase"))
PRESCRIPTIVE = lrml("PrescriptiveStatement")
ALTERNATIVES = lrml("Alternatives")
LEGAL_REFERENCE = lrml("LegalReference")
LEGAL_SOURCE = lrml("LegalSource")
ROLE = lrml("Role")
SOURCE = lrml("Source")
VIOLATION = lrml("Violation")
AND, OR, IF, THEN = ruleml("And"), ruleml("Or"), ruleml("if"), ruleml("then")
ATOM, IND, SLOT, VAR = ruleml("Atom"), ruleml("Ind"), ruleml("slot"), ruleml("Var")
EXISTS, EXPR, OPERATION, TIME = (
    ruleml("Exists"),
    ruleml("Expr"),
    ruleml("Operation"),
    ruleml("Time"),
)


@cache
def schema(form: str) -> "XMLSchema":
    """The OASIS XSD for `normal` or `compact`, loaded without the network."""
    from lxml import etree

    folder = files("panformal.formats.legalruleml").joinpath("xsd")

    class Local(etree.Resolver):
        def resolve(self, url, pubid, context):
            if url == "http://www.w3.org/2009/01/xml.xsd":
                return self.resolve_filename(str(folder / "xml.xsd"), context)
            return None

    parser = etree.XMLParser(no_network=True)
    parser.resolvers.add(Local())
    path = folder / form / f"lrml-{form}.xsd"
    return etree.XMLSchema(etree.parse(str(path), parser))


def check(text: str) -> list[Issue]:
    """Every conformance rule `text` breaks. An empty list means it conforms."""
    return checked(parse(text))[0]


def checked(original: "_Element") -> tuple[list[Issue], "_Element"]:
    """Every conformance rule a parsed document breaks, and its compact form.

    The parts of C1 that concern the input as written (the XSD of its serialization,
    @index) are checked first; then `original` is made compact in place, which is the
    tree the other rules check and the reader reads, so a document is parsed and made
    compact once (D27).
    """
    issues = _as_written(original)
    checker = _Checker(compactify(original), issues)
    checker.c1()
    for n in range(2, LAST_RULE + 1):
        rule = getattr(checker, f"c{n}")
        try:
            rule()
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
            checker.add(n, None, f"cannot check this rule: {exc!r}")
    return checker.issues, checker.root


def _as_written(original: "_Element") -> list[Issue]:
    """C1 on the input as written: valid against the XSD of its serialization, and each
    @index its position among siblings of its tag."""
    issues = []
    form = "normal" if any(is_skippable(n) for n in original.iter()) else "compact"
    xsd = schema(form)
    if not xsd.validate(original):
        for error in list(xsd.error_log)[:5]:
            issues.append(
                Issue("error", f"line {error.line}", f"C1: not valid {form}: {error.message}")
            )
    for parent in original.iter():
        indexed = [c for c in parent if isinstance(c.tag, str) and c.get("index")]
        by_tag: dict[str, list] = {}
        for child in indexed:
            by_tag.setdefault(child.tag, []).append(child)
        for children in by_tag.values():
            for position, child in enumerate(children, 1):
                if child.get("index") != str(position):
                    message = f"@index {child.get('index')} at position {position}"
                    issues.append(_issue(1, child, message))
    return issues


def _issue(rule: int, node: "_Element | None", message: str) -> Issue:
    where = "" if node is None else f"line {node.sourceline}"
    key = None if node is None else (node.get("key") or node.get("refersTo"))
    where += f" ({_key(key)})" if key else ""
    return Issue("error", where, f"C{rule}: {message}")


def _term(rel: "_Element") -> str:
    """A profile relation as people write it: pf:holds."""
    return "pf:" + rel.get("iri").removeprefix(vocab.PROFILE_NS)


def _key(value: str | None) -> str:
    return (value or "").lstrip("#:")


def _is(node: "_Element", *tags: str) -> bool:
    """Whether the node is an element with one of these qualified tags."""
    return node.tag in tags


def _nodes(node: "_Element") -> list["_Element"]:
    """Child elements other than Comment and Paraphrase."""
    return [c for c in node if isinstance(c.tag, str) and not _is(c, *TEXT_ONLY)]


def _has(node: "_Element", tag: str) -> bool:
    return node.find(lrml(tag)) is not None


def _atom_parts(atom: "_Element") -> tuple["_Element | None", list["_Element"], list]:
    """An atom's Rel, its positional arguments, and its slots as (key IRI, filler)."""
    nodes = _nodes(atom)
    slots = [(_nodes(s)[0].get("iri"), _nodes(s)[1]) for s in nodes if _is(s, SLOT)]
    rest = [n for n in nodes if not _is(n, SLOT)]
    return (rest[0] if rest else None), rest[1:], slots


def _rel(atom: "_Element") -> str | None:
    rel = _atom_parts(atom)[0]
    return rel.get("iri") if rel is not None else None


def _is_time_item(node: "_Element") -> bool:
    if _is(node, OPERATION) and _nodes(node) and _is(_nodes(node)[0], ATOM):
        return _rel(_nodes(node)[0]) == vocab.STANDARD
    return _is(node, ATOM) and _rel(node) in (*TIME_RELS, vocab.STANDARD)


class _Checker:
    def __init__(self, root: "_Element", issues: list[Issue]):
        self.root = root
        self.base = root.get(XML_BASE) or ""
        self.issues = issues
        self.keyed: dict[str, _Element] = {}
        for node in root.iter():
            for attr in ("key", "refersTo"):
                if isinstance(node.tag, str) and node.get(attr):
                    self.keyed.setdefault(_key(node.get(attr)), node)
        self.facts = self._facts()
        self.associations = [self._association(a) for a in root.iter(lrml("Association"))]
        self.statements = list(root.iter(*STATEMENT_TAGS))
        # What _once has found: lists several rules share, each found once.
        self.found: dict[str, list[_Element]] = {}

    def add(self, rule: int, node: "_Element | None", message: str) -> None:
        self.issues.append(_issue(rule, node, message))

    def _facts(self) -> list[tuple[str | None, list[str], "_Element", "_Element"]]:
        """Register facts: (predicate, arguments, atom, FactualStatement)."""
        out = []
        for statement in self.root.iter(lrml("FactualStatement")):
            for atom in statement.iter(ATOM):
                _, args, _ = _atom_parts(atom)
                values = [a.get("iri") or a.text or "" for a in args]
                out.append((_rel(atom), values, atom, statement))
        return out

    def _association(self, node: "_Element") -> dict:
        def refs(tag: str) -> list[str]:
            return [_key(n.get("keyref")) for n in node.findall(lrml(tag))]

        return {
            "node": node,
            "sources": refs("appliesSource"),
            "jurisdictions": refs("appliesJurisdiction"),
            "targets": refs("toTarget"),
        }

    def _label(self, iri: str) -> list[str]:
        return [args[1] for p, args, _, _ in self.facts if p == vocab.LABEL and args[:1] == [iri]]

    def _once(self, name: str, find: "Callable[[], list[_Element]]") -> list["_Element"]:
        """`find()`, kept for the next rule that asks. A failure is not kept, so each rule
        that asks meets it again and reports it as before."""
        if name not in self.found:
            self.found[name] = find()
        return self.found[name]

    # --- document --------------------------------------------------------------------

    def c1(self) -> None:
        """IRIs and unique keys (7); the XSD and @index were checked on the input as
        written (`_as_written`)."""
        self._iris()
        seen: dict[str, _Element] = {}
        for node in self.root.iter():
            for attr in ("key", "refersTo"):
                if isinstance(node.tag, str) and node.get(attr):
                    key = _key(node.get(attr))
                    if key in seen:
                        self.add(1, node, f"the key {key!r} is not unique")
                    seen[key] = node

    def _iris(self) -> None:
        for node in self.root.iter():
            if not isinstance(node.tag, str):
                continue
            for attr in ("iri", "sameAs", "type", "style", "refIDSystemSource", XML_BASE):
                value = node.get(attr)
                if value is not None and not IRI.match(value):
                    self.add(1, node, f"@{attr} {value!r} is not an absolute IRI")

    def c2(self) -> None:
        if self.root.get("type") != vocab.DOCUMENT:
            self.add(2, self.root, "the root is not typed pf:Document")
        if not IRI.match(self.base) or "#" in self.base:
            self.add(2, self.root, "xml:base must be an absolute IRI with no fragment")
        claims = [
            args
            for p, args, _, _ in self.facts
            if p == vocab.CONFORMS_TO and args[:1] == [self.base]
        ]
        if len(claims) != 1 or claims[0][1:] != [vocab.PROFILE_VERSION_IRI]:
            message = (
                f"the register needs one dcterms:conformsTo(base, {vocab.PROFILE_VERSION_IRI})"
            )
            self.add(2, self.root, message)
        derived = [args for p, args, _, _ in self.facts if p == vocab.DERIVED_BASE]
        if derived and (derived != [[self.base]] or not self.base.startswith("ni:///sha-256;")):
            self.add(2, self.root, "pf:derivedBase is one fact about an ni:///sha-256; base")

    def c3(self) -> None:
        for node in self.root.iter():
            if namespace(node) not in (LRML, RULEML):
                self.add(3, node, f"{node.tag} is in neither the lrml nor the ruleml namespace")
            for attr in node.attrib:
                ns = attr[1:].split("}")[0] if attr.startswith("{") else ""
                if ns not in ATTRIBUTE_NAMESPACES:
                    self.add(3, node, f"the attribute {attr} is in a foreign namespace")
            if _is(node, *TEXT_ONLY) and len(node):
                self.add(3, node, f"lrml:{local_name(node)} holds text only, no elements")

    def c4(self) -> None:
        primary = [
            n for n in self.root.iter(lrml("LegalSource")) if n.get("type") == vocab.PRIMARY_SOURCE
        ]
        if len(primary) != 1:
            self.add(4, self.root, f"{len(primary)} LegalSources are pf:PrimarySource, not one")

    def c5(self) -> None:
        for node in self.root.iter():
            for attr in ("keyref", "over", "under"):
                value = node.get(attr) if isinstance(node.tag, str) else None
                if value is not None and _key(value) not in self.keyed:
                    self.add(5, node, f"@{attr} {value!r} names no key in the document")
        for node in self.root.iter(IND):
            iri = node.get("iri") or ""
            if iri.startswith(f"{self.base}#") and iri[len(self.base) + 1 :] not in self.keyed:
                self.add(5, node, f"{iri!r} names no key in the document")

    def c6(self) -> None:
        """Every pf: IRI is one of the profile's terms, in its place."""
        allowed = self._allowed_terms()
        for node in self.root.iter():
            if not isinstance(node.tag, str):
                continue
            for attr, value in node.attrib.items():
                if value.startswith(vocab.PROFILE_NS):
                    where = (local_name(node), attr)
                    if value not in allowed.get(where, ()) and not self._slot_term(node, value):
                        self.add(6, node, f"{value} is not allowed as @{attr} here")

    def _allowed_terms(self) -> dict[tuple[str, str], set[str]]:
        statement_types = {(name, "type"): {vocab.PRIMARY_READING} for name in STATEMENTS}
        return statement_types | {
            ("LegalRuleML", "type"): {vocab.DOCUMENT},
            ("LegalSource", "type"): {vocab.PRIMARY_SOURCE},
            ("Override", "type"): {vocab.INFERRED},
            ("Reparation", "type"): {vocab.INFERRED},
            ("Violation", "type"): {vocab.INFERRED},
            ("Operation", "type"): {vocab.JUDGEMENT},
            ("And", "style"): {vocab.EXCLUSIVE_OR},
            ("Rule", "style"): {vocab.CLOSED, vocab.CLOSED_IN_SCOPE},
            ("Rel", "iri"): {
                vocab.HOLDS,
                vocab.STANDARD,
                vocab.DERIVED_BASE,
                *vocab.OUTCOMES.values(),
                *TIME_RELS,
            },
            ("Ind", "iri"): {vocab.JUDGEMENT},
            ("Fun", "iri"): set(vocab.BEGINNING_OPS.values()),
            ("Jurisdiction", "sameAs"): set(vocab.EXTENTS.values()),
        }

    def _slot_term(self, node: "_Element", value: str) -> bool:
        """A slot key the profile defines, or pf:unitWorkingDay as a unitType value."""
        slot = node.getparent()
        if not _is(node, IND) or slot is None or not _is(slot, SLOT):
            return False
        first, filler = _nodes(slot)[:2]
        if node is first:
            return value in SLOT_TERMS
        if node is not filler:
            return False
        if first.get("iri") == vocab.PRESUMPTION:
            return value in vocab.PRESUMPTIONS.values()
        return first.get("iri") == vocab.UNIT_TYPE and value == vocab.UNIT_WORKING_DAY

    # --- provenance -------------------------------------------------------------------

    def _provenance(self) -> list[dict]:
        return [a for a in self.associations if a["sources"]]

    def c7(self) -> None:
        targets: dict[str, int] = {}
        for association in self._provenance():
            for target in association["targets"]:
                targets[target] = targets.get(target, 0) + 1
        nodes = self.statements + list(self.root.iter(ALTERNATIVES))
        for node in nodes:
            count = targets.get(_key(node.get("key")), 0)
            if count != 1:
                self.add(7, node, f"is the target of {count} source associations, not one")

    def c8(self) -> None:
        for association in self._provenance():
            applied = [self.keyed.get(k) for k in association["sources"]]
            references = [n for n in applied if n is not None and _is(n, LEGAL_REFERENCE)]
            sources = [n for n in applied if n is not None and _is(n, LEGAL_SOURCE)]
            quotes = [n for n in sources if parse_selector(n.get("sameAs") or "")]
            node = association["node"]
            if len(references) + len(sources) != len(applied):
                self.add(8, node, "appliesSource names something other than a legal source")
            if len(references) > 1 or len(quotes) > 1:
                self.add(8, node, "applies more than one LegalReference or quote")
            plain = len(sources) - len(quotes)
            if plain and (plain > 1 or references or quotes):
                self.add(8, node, "an act's own LegalSource is applied only on its own")
            for quote in quotes:
                scope = parse_selector(quote.get("sameAs"))["system_source"]
                if references and scope != _scope(references[0]):
                    self.add(
                        8,
                        node,
                        "the quote's selector is not on the provision's IRI, or on "
                        "the act where the profile derives none",
                    )
            for source in sources:
                iri = source.get("sameAs") or ""
                if "#selector(" in iri and source not in quotes:
                    self.add(8, source, "the quote is not a well-formed TextQuoteSelector IRI")

    # --- parties and register ----------------------------------------------------------

    def c9(self) -> None:
        for slot in self.root.iter(SLOT):
            first, filler = (_nodes(slot) + [None, None])[:2]
            party = _is(first, *PARTIES) or (_is(first, IND) and first.get("iri") in PARTY_SLOTS)
            if not party:
                continue
            iri = filler.get("iri") if filler is not None else None
            role = (
                self.keyed.get(iri[len(self.base) + 1 :])
                if iri and iri.startswith(f"{self.base}#pa-")
                else None
            )
            if role is None or not _is(role, ROLE):
                self.add(9, slot, "a party slot must be filled by the IRI of a Role pa-<key>")
            elif (filler.text or "") not in self._label(iri):
                self.add(9, slot, "the party's words are not its Role's rdfs:label")

    def c10(self) -> None:
        parents: dict[str, str] = {}
        roles = {f"{self.base}#{_key(r.get('key'))}": r for r in self.root.iter(ROLE)}
        for iri, role in roles.items():
            if len(self._label(iri)) != 1:
                self.add(10, role, "needs exactly one rdfs:label fact")
            supers = [
                args[1]
                for p, args, _, _ in self.facts
                if p == vocab.SUB_CLASS_OF and args[0] == iri
            ]
            if len(supers) > 1 or any(s not in roles for s in supers):
                self.add(10, role, "rdfs:subClassOf names at most one other Role")
            elif supers:
                parents[iri] = supers[0]
        for iri, role in roles.items():
            seen, current = {iri}, parents.get(iri)
            while current is not None:
                if current in seen:
                    self.add(10, role, "the rdfs:subClassOf facts form a cycle")
                    break
                seen.add(current)
                current = parents.get(current)

    def c11(self) -> None:
        for predicate, _, atom, _ in self.facts:
            if predicate not in REGISTER_PREDICATES:
                self.add(11, atom, f"the register cannot use the predicate {predicate!r}")
        for statement in self.statements:
            for atom in statement.iter(ATOM):
                if _rel(atom) in REGISTER_PREDICATES:
                    self.add(11, atom, "a rule uses a register predicate")

    # --- conditions ---------------------------------------------------------------------

    def _condition_atoms(self) -> list["_Element"]:
        roots = [n for s in self.statements for n in s.iter(IF)]
        roots += [r for content in self._contents() if (r := _requirements(content)) is not None]
        return [atom for root in roots for atom in root.iter(ATOM)]

    def _judged(self) -> set[str]:
        """Atoms the register types pf:Judgement: those in a constitutive conclusion."""
        stem = f"{self.base}#"
        return {
            args[0].removeprefix(stem)
            for p, args, _, _ in self.facts
            if p == vocab.RDF_TYPE and args[1:] == [vocab.JUDGEMENT]
        }

    def c12(self) -> None:
        typed = self._judged()
        for key in typed:
            atom = self.keyed.get(key)
            then = None if atom is None else next(atom.iterancestors(THEN), None)
            if then is None or not _is(atom, ATOM) or _is(_nodes(then)[0], *MODALITY_TAGS):
                self.add(
                    12, atom, "rdf:type pf:Judgement types only an atom in a constitutive then"
                )
        for atom in self._condition_atoms():
            rel, args, _ = _atom_parts(atom)
            parent = atom.getparent()
            judged = _is(parent, OPERATION) and parent.get("type") == vocab.JUDGEMENT
            judged = judged or _key(atom.get("key")) in typed
            fact = rel is not None and rel.get("iri") is None and bool(rel.text)
            holds = rel is not None and rel.get("iri") in REFERENCES
            if holds and not (
                len(args) == 1 and args[0].get("iri") and _has(atom, "Paraphrase") and not judged
            ):
                self.add(12, atom, f"{_term(rel)} takes one Ind @iri and a Paraphrase")
            elif not holds and not fact:
                self.add(
                    12, atom, "a condition atom is a fact, a judgement, a pf:holds or an outcome"
                )

    def c13(self) -> None:
        for node in self.root.iter(OPERATION):
            inner = _nodes(node)
            if node.get("type") != vocab.JUDGEMENT:
                self.add(13, node, "a ruleml:Operation must be typed pf:Judgement")
            if len(inner) != 1 or not _is(inner[0], ATOM):
                self.add(13, node, "a pf:Judgement holds exactly one ruleml:Atom")
        for name in ("Negation", "Naf", "Equivalent"):
            for node in self.root.iter(ruleml(name)):
                self.add(13, node, f"ruleml:{name} does not occur in a profile document")

    def c14(self) -> None:
        for node in self.root.iter(ruleml("Rule")):
            condition = node.find(IF)
            antecedent = _nodes(condition)[0] if condition is not None else None
            scoped = antecedent is not None and _key(antecedent.get("key")).startswith("cn-a-")
            style = node.get("style")
            if style not in (None, vocab.CLOSED, vocab.CLOSED_IN_SCOPE):
                self.add(14, node, "ruleml:Rule/@style is absent, pf:closed or pf:closedInScope")
            elif style == vocab.CLOSED and scoped:
                self.add(14, node, "a rule with a scope is closed only by pf:closedInScope")
            elif style == vocab.CLOSED_IN_SCOPE and not (scoped and len(_nodes(antecedent)) == 2):
                self.add(14, node, "pf:closedInScope needs an antecedent of a scope and more")
        for node in self.root.iter(AND):
            if _key(node.get("key")).startswith("cn-a-") and not (
                _is(node.getparent(), IF) and len(_nodes(node)) in (1, 2)
            ):
                self.add(14, node, "an And keyed cn-a- is a rule's whole antecedent, 1 or 2 long")
            style = node.get("style")
            if style is not None:
                if style != vocab.EXCLUSIVE_OR:
                    self.add(14, node, "ruleml:And/@style is absent or pf:exclusiveOr")
                else:
                    parts = _nodes(node)
                    ok = bool(parts) and _is(parts[0], OR) and bool(_nodes(parts[0]))
                    if ok:
                        n = len(_nodes(parts[0]))
                        expected = 1 + n * (n - 1) // 2
                        ok = len(parts) == expected and all(
                            _is(p, ruleml("Neg"))
                            and len(_nodes(p)) == 1
                            and _is(_nodes(p)[0], AND)
                            and len(_nodes(_nodes(p)[0])) == 2
                            for p in parts[1:]
                        )
                    if not ok:
                        self.add(
                            14,
                            node,
                            "pf:exclusiveOr holds one non-empty Or followed by pairwise Neg(And)",
                        )

    # --- content and time ----------------------------------------------------------------

    def _contents(self) -> list["_Element"]:
        """Each deontic's formula, and each constitutive statement's then-part, inside
        its `Exists occurrence` if it has one."""
        return self._once("contents", self._find_contents)

    def _find_contents(self) -> list["_Element"]:
        out = []
        for statement in self.statements:
            for then in statement.iter(THEN):
                head = _nodes(then)[0]
                if _is(head, *MODALITY_TAGS):
                    heads = [n for n in _nodes(head) if not _is(n, SLOT)]
                else:
                    heads = [head]
                out += [_nodes(h)[-1] if _is(h, EXISTS) else h for h in heads]
        return out

    def c15(self) -> None:
        placed = set()
        for content in self._contents():
            parts = _nodes(content) if _is(content, AND) else [content]
            if not parts or not _is(parts[0], ATOM) or _is_time_item(parts[0]):
                self.add(15, content, "the content starts with the action atom")
                continue
            self._occurrence(content, parts)
            for position, part in enumerate(parts[1:], 2):
                if _is_time_item(part):
                    placed.add(part)
                elif position != 2:
                    self.add(15, part, "only time items follow the requirements")
        for node in self.root.iter(ATOM, OPERATION):
            if _is_time_item(node) and node not in placed:
                owner = node.getparent()
                if not (_is(node, ATOM) and owner in placed):
                    self.add(15, node, "a time item occurs only in the deontic content")

    def _occurrence(self, content: "_Element", parts: list["_Element"]) -> None:
        """`Exists occurrence` wraps the content exactly when it has time items, and the
        action atom and each time item take that variable first (PROFILE.md 7.2)."""
        timed = any(_is_time_item(p) for p in parts[1:])
        exists = content.getparent()
        wrapped = _is(exists, EXISTS)
        declared = [n for n in _nodes(exists)[:-1]] if wrapped else []
        if timed != wrapped or wrapped and (len(declared) != 1 or not _is_occurrence(declared[0])):
            self.add(15, content, "content with time items is Exists over one Var occurrence")
            return
        atoms = [parts[0]] + [_nodes(p)[0] if _is(p, OPERATION) else p for p in parts[1:]]
        for atom in atoms if timed else []:
            if atom is parts[0] or _is_time_item(atom) or _rel(atom) == vocab.STANDARD:
                first = _atom_parts(atom)[1][:1]
                if not first or not _is_occurrence(first[0]):
                    self.add(15, atom, "the action and each time item take Var occurrence first")

    def _time_atoms(self) -> list["_Element"]:
        return self._once("time atoms", self._find_time_atoms)

    def _find_time_atoms(self) -> list["_Element"]:
        out = []
        for content in self._contents():
            parts = _nodes(content) if _is(content, AND) else []
            for part in parts[1:]:
                if _is_time_item(part):
                    out.append(_nodes(part)[0] if _is(part, OPERATION) else part)
        return out

    def c16(self) -> None:
        for atom in self._time_atoms():
            rel, args, slots = _atom_parts(atom)
            if not re.match(r"^ti-\d+-", _key(atom.get("key"))):
                self.add(16, atom, "a time item is keyed ti-<position>-<statement>")
            if rel.get("iri") == vocab.STANDARD:
                kind = args[1].get(f"{{{XSI}}}type") if len(args) == 2 else None
                if kind != "xs:string":
                    self.add(16, atom, "pf:standard takes the occurrence and one xs:string")
            elif not _has(atom, "Paraphrase") or len(args) != 1:
                self.add(16, atom, "a time atom has a Paraphrase and one argument, the occurrence")
            keys = [key for key, _ in slots]
            if any(k not in TIME_SLOTS for k in keys) or len(set(keys)) != len(keys):
                self.add(16, atom, "time slots are the profile's seven, each at most once")

    def c17(self) -> None:
        for atom in self._time_atoms():
            slots = dict(_atom_parts(atom)[2])
            duration = slots.get(vocab.HAS_DURATION)
            if (duration is None) != _has(atom, "Comment"):
                self.add(
                    17, atom, "a Comment says why there is no bound, exactly when there is none"
                )
            if duration is not None and not self._duration(duration):
                self.add(
                    17,
                    duration,
                    "time:hasDuration holds one time:Duration with a positive "
                    "numericDuration and an allowed unitType",
                )
            if vocab.BEGINNINGS in slots and not self._beginnings(slots):
                self.add(
                    17,
                    atom,
                    "pf:beginnings holds one pf:latest or pf:earliest over two or more different "
                    "events, beside a time:hasBeginning",
                )

    def _beginnings(self, slots: dict[str, "_Element"]) -> bool:
        """One latest or earliest over two or more events, beside the start in words."""
        expr = slots[vocab.BEGINNINGS]
        if vocab.HAS_BEGINNING not in slots or not _is(expr, EXPR):
            return False
        fun, args, others = _atom_parts(expr)
        words = [a.text for a in args if _is(a, IND) and not a.attrib and a.text]
        named = fun is not None and fun.get("iri") in vocab.BEGINNING_OPS.values()
        distinct = len(set(words)) == len(args) >= 2
        return named and distinct and not others

    def _duration(self, expr: "_Element") -> bool:
        if not _is(expr, EXPR):
            return False
        fun, args, slots = _atom_parts(expr)
        values = dict(slots)
        if fun is None or fun.get("iri") != vocab.DURATION or args or len(slots) != 2:
            return False
        amount, unit = values.get(vocab.NUMERIC_DURATION), values.get(vocab.UNIT_TYPE)
        if amount is None or unit is None or amount.get(f"{{{XSI}}}type") != "xs:decimal":
            return False
        try:
            positive = float(amount.text or "") > 0
        except ValueError:
            return False
        return positive and unit.get("iri") in vocab.UNITS.values()

    def c18(self) -> None:
        for atom in self._time_atoms():
            for key, filler in _atom_parts(atom)[2]:
                if key == vocab.COMPARATOR and filler.text not in COMPARATORS:
                    self.add(18, filler, "pf:comparator is one of <=, <, >=, >")
                if key == vocab.CONFORMS_TO and filler.get("iri") not in vocab.CONVENTIONS.values():
                    self.add(
                        18, filler, "dcterms:conformsTo names a counting act the profile lists"
                    )

    def c19(self) -> None:
        for tc in self.root.iter(lrml("TemporalCharacteristic")):
            status = tc.find(lrml("forStatus"))
            development = tc.find(lrml("hasStatusDevelopment"))
            at = tc.find(lrml("atTime"))
            time = self.keyed.get(_key(at.get("keyref"))) if at is not None else None
            dates = [] if time is None else list(time.iter(ruleml("Data")))
            ok = (
                status is not None
                and status.get("iri") == vocab.APPLICABLE
                and development is not None
                and development.get("iri") in (vocab.STARTS, vocab.ENDS)
                and time is not None
                and _is(time, TIME)
                and len(dates) == 1
                and dates[0].get(f"{{{XSI}}}type") == "xs:date"
            )
            if not ok:
                self.add(19, tc, "Applicable, Starts or Ends, at a ruleml:Time of one xs:date")
            if not re.match(r"^tc-\d+-", _key(tc.get("key"))):
                self.add(19, tc, "a TemporalCharacteristic is keyed tc-<position>-<statement>")

    # --- relations and readings ---------------------------------------------------------

    def _relations(self) -> list["_Element"]:
        """The elements that state a relation: Overrides, and the Violations in remedies."""
        return list(self.root.iter(lrml("Override"), VIOLATION))

    def c20(self) -> None:
        quoted = set()
        for association in self._provenance():
            applied = [self.keyed.get(k) for k in association["sources"]]
            if any(n is not None and parse_selector(n.get("sameAs") or "") for n in applied):
                quoted.update(association["targets"])
        for node in self._relations():
            if node.get("type") != vocab.INFERRED and _key(node.get("key")) not in quoted:
                self.add(20, node, "a stated relation needs a source association with a quote")

    def c21(self) -> None:
        """A remedy has native Reparations exactly when a PenaltyStatement can carry it
        whole, and they repeat its Violations (PROFILE.md 8.2)."""
        reparations = list(self.root.iter(lrml("Reparation")))
        for statement in self.statements:
            sid = _key(statement.get("key")).removeprefix("st-")
            violations = {
                _key(v.get("key")).removeprefix("re-"): v for v in statement.iter(VIOLATION)
            }
            native = {
                _key(r.get("key")).removeprefix("rn-"): r
                for r in reparations
                if _key(r.get("key")).endswith(f"-{sid}")
            }
            if bool(native) != (bool(violations) and self._whole(statement, violations)):
                self.add(
                    21, statement, "native Reparations exactly when a penalty carries it whole"
                )
                continue
            if native and set(native) != set(violations):
                self.add(21, statement, "one native Reparation for each Violation of the remedy")
            for path, reparation in native.items():
                self._mirror(reparation, violations.get(path), sid)

    def _whole(self, statement: "_Element", violations: dict) -> bool:
        """A deontic remedy with no conditions of its own, no date of application and no
        Override naming it, that repairs only obligations and prohibitions."""
        rule = statement.find(ruleml("Rule"))
        antecedent = _nodes(rule.find(IF))[0]
        own = not _is(antecedent, VIOLATION) and not _key(antecedent.get("key")).startswith("cn-b-")
        head = _nodes(rule.find(THEN))[0]
        key = _key(statement.get("key"))
        dated = any(key in a["targets"] for a in self.associations if self._temporal(a))
        under = any(_key(o.get("under")) == key for o in self.root.iter(lrml("Override")))
        targets = [self.keyed.get(_key(v.get("keyref"))) for v in violations.values()]
        breakable = all(t is not None and self._duty(t) for t in targets)
        return _is(head, *MODALITY_TAGS) and not own and not dated and not under and breakable

    def _temporal(self, association: dict) -> bool:
        return association["node"].find(lrml("appliesTemporalCharacteristic")) is not None

    def _duty(self, statement: "_Element") -> bool:
        if not _is(statement, PRESCRIPTIVE):
            return False
        heads = [n for r in statement.iter(THEN) for n in _nodes(r)]
        return bool(heads) and _is(heads[0], *DUTIES)

    def _mirror(self, reparation: "_Element", violation: "_Element | None", sid: str) -> None:
        penalty = self.keyed.get(_key(_attr(reparation, "appliesPenalty")))
        template = _nodes(penalty) if penalty is not None else []
        bare = (
            len(template) == 1 and list(template[0].attrib) == ["keyref"] and not len(template[0])
        )
        if not bare or _key(template[0].get("keyref")) != f"dn-{sid}":
            self.add(21, reparation, "appliesPenalty names pn-<s>, a bare keyref to dn-<s>")
        target = _attr(reparation, "toPrescriptiveStatement")
        if violation is None or (target, reparation.get("type")) != (
            violation.get("keyref"),
            violation.get("type"),
        ):
            self.add(21, reparation, "a native Reparation repeats the Violation keyed alike")

    def c22(self) -> None:
        groups: dict[tuple[str, str], list[tuple[str, _Element]]] = {}
        for node in self._relations():
            match = RELATION_KEY.match(_key(node.get("key")))
            if match is None:
                self.add(22, node, "a relation is keyed re-<position>[.<member>]-<statement>")
            else:
                groups.setdefault((match.group(3), match.group(1)), []).append(
                    (match.group(2), node)
                )
            for keyref in self._targets(node):
                if not self._names_rule(keyref):
                    self.add(22, node, f"{keyref!r} names neither a statement nor an lrml:Source")
        for members in groups.values():
            self._group(members)

    def _targets(self, node: "_Element") -> list[str]:
        if local_name(node) == "Override":
            return [node.get(a) for a in ("over", "under") if node.get(a)]
        return [node.get("keyref")] if node.get("keyref") else []

    def _names_rule(self, keyref: str) -> bool:
        node = self.keyed.get(_key(keyref))
        if node is None:
            return False
        return _is(node, *STATEMENT_TAGS) or (_is(node, SOURCE) and bool(node.get("sameAs")))

    def _group(self, members: list[tuple[str | None, "_Element"]]) -> None:
        """Elements that share a position are one relation to an ambiguous statement."""
        if len(members) == 1 and members[0][0] is None:
            return
        positions = [m for m, _ in members]
        if positions != [str(k) for k in range(len(members))]:
            self.add(22, members[0][1], "a split relation numbers its members 0, 1, ...")
            return
        targets = tuple(_key(self._targets(n)[-1]) for _, n in members)
        for alternatives in self.root.iter(ALTERNATIVES):
            names = tuple(
                _key(m.get("keyref")) for m in alternatives.findall(lrml("hasAlternative"))
            )
            if names == targets:
                return
        self.add(22, members[0][1], "a split relation names the members of one Alternatives")

    def c23(self) -> None:
        members = set()
        for node in self.root.iter(ALTERNATIVES):
            names = [_key(m.get("keyref")) for m in node.findall(lrml("hasAlternative"))]
            found = [self.keyed.get(n) for n in names]
            if len(found) < 2 or any(f is None or not _is(f, *STATEMENT_TAGS) for f in found):
                self.add(23, node, "an Alternatives has two or more statements as members")
                continue
            members.update(found)
            primaries = [f for f in found if f.get("type") == vocab.PRIMARY_READING]
            if len(primaries) != 1:
                self.add(23, node, f"{len(primaries)} members are pf:PrimaryReading, not one")
            if not _has(node, "Comment") or not all(_has(f, "Comment") for f in found):
                self.add(23, node, "the Alternatives and each member have a Comment")
        for statement in self.statements:
            if statement.get("type") == vocab.PRIMARY_READING and statement not in members:
                self.add(23, statement, "pf:PrimaryReading types only a member of an Alternatives")

    def c25(self) -> None:
        """A Violation is the breach in a remedy's antecedent (PROFILE.md 8.2)."""
        for node in self.root.iter(VIOLATION):
            parent = node.getparent()
            if _is(parent, OR) and _key(parent.get("key")).startswith("cn-b-"):
                parent = parent.getparent()
            if _is(parent, AND) and _key(parent.get("key")).startswith("cn-r-"):
                ok = _nodes(parent)[1:] == [node] or _nodes(parent)[1:] == [node.getparent()]
                node, parent = (parent, parent.getparent()) if ok else (node, parent)
            if _is(parent, AND) and _key(parent.get("key")).startswith("cn-a-"):
                ok = _nodes(parent)[1:] == [node] or _nodes(parent)[1:] == [node.getparent()]
                parent = parent.getparent() if ok else parent
            if not _is(parent, IF):
                self.add(25, node, "a Violation occurs only as the breach in a rule's antecedent")

    def c26(self) -> None:
        """A presumption is on a constitutive head atom (PROFILE.md 7.1)."""
        for atom in self.root.iter(ATOM):
            slots = dict(_atom_parts(atom)[2])
            if vocab.PRESUMPTION not in slots and vocab.BURDEN not in slots:
                continue
            kind = slots.get(vocab.PRESUMPTION)
            iri = kind.get("iri") if kind is not None else None
            if not _key(atom.get("key")).startswith("ac-") or any(
                _is(parent, *MODALITY_TAGS) for parent in atom.iterancestors()
            ):
                self.add(26, atom, "a presumption is on a constitutive statement's head atom")
            elif iri not in vocab.PRESUMPTIONS.values():
                self.add(26, atom, "pf:presumption names one pf: kind of presumption")
            elif iri != vocab.PRESUMPTIONS["rebuttable"] and vocab.BURDEN in slots:
                self.add(26, atom, "pf:burden is only beside pf:rebuttable")

    def c24(self) -> None:
        for association in self.associations:
            if not association["jurisdictions"]:
                continue
            for target in association["targets"]:
                node = self.keyed.get(target)
                if node is None or not _is(node, *STATEMENT_TAGS, ALTERNATIVES):
                    self.add(24, association["node"], "a Jurisdiction applies only to statements")


def _requirements(content: "_Element") -> "_Element | None":
    """The requirements formula of a deontic content, if it has one."""
    parts = _nodes(content) if _is(content, AND) else []
    if len(parts) > 1 and not _is_time_item(parts[1]) and _is(parts[0], ATOM):
        return parts[1]
    return None


def _attr(node: "_Element", tag: str) -> str | None:
    found = node.find(lrml(tag))
    return found.get("keyref") if found is not None else None


def _is_occurrence(node: "_Element") -> bool:
    return _is(node, VAR) and node.text == vocab.OCCURRENCE


def _scope(reference: "_Element") -> str:
    """The IRI a quote's selector names for a LegalReference: the provision, else the act."""
    act = reference.get("refIDSystemSource") or ""
    return provision_iri(act, reference.get("refID")) or act
