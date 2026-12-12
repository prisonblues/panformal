"""Version 1 foreign LegalRuleML interchange.

Keep a namespace-expanded compact tree before reference resolution. The ordinary
model fields are a projection. Editable leaves refer to their owners by statement
key, so editing a projected action never replaces the expression beside it.
"""

import json
from collections import Counter
from copy import deepcopy

from ... import vocab
from ...model import canonical
from ...report import ImportLog
from .. import Written
from ._check import schema
from ._read_foreign import KINDS, STATEMENT_TAGS, read_foreign
from ._xml import (
    LRML,
    NSMAP,
    XSI,
    compactify,
    is_skippable,
    local_name,
    locations,
    lrml,
    namespace,
    parse,
    ruleml,
    serialize,
)

TYPE = f"{{{XSI}}}type"


def attached(root):
    form = "normal" if any(is_skippable(n) for n in root.iter()) else "compact"
    return any(
        slot.getparent().tag in (ruleml("Atom"), ruleml("Expr"))
        for slot in root.iter(ruleml("slot"))
    ) and schema(form).validate(root)


def _tree(node, bindings):
    attrs = {}
    for name, value in sorted(node.attrib.items()):
        if name == f"{{{XSI}}}schemaLocation":
            continue  # a serialization hint, different for the two forms
        if name == TYPE and ":" in value:
            prefix, local = value.split(":", 1)
            value = f"{{{node.nsmap[prefix]}}}{local}"
        attrs[name] = value
    out = {"name": node.tag}
    if attrs:
        out["attributes"] = attrs
    if node in bindings:
        out["binding"] = bindings[node]
    elif node.text and (not len(node) or node.text.strip()):
        out["text"] = node.text
    if len(node):
        out["children"] = [_tree(child, bindings) for child in node]
    if node.tail and node.tail.strip():
        out["tail"] = node.tail
    return out


def _statements(doc):
    for statement in doc["statements"]:
        yield statement
        for alt in statement.get("alternatives", []):
            yield alt["statement"]


def _bindings(root, doc):
    owners = {s["key"]: s for s in _statements(doc)}
    bindings = {}
    for node in root.iter(*(lrml(name) for name in STATEMENT_TAGS)):
        sid = node.get("key", "").removeprefix("st-")
        owner = owners.get(sid)
        if not owner or "action" not in owner:
            continue
        head = node.find(f"{ruleml('Rule')}/{ruleml('then')}")
        if head is None:
            continue
        # Only bind the outer action. Never descend into a slot, expression or sibling rule.
        while head.tag != ruleml("Atom"):
            candidates = [
                c
                for c in head
                if c.tag in (ruleml("And"), ruleml("Atom"))
                or (namespace(c) == LRML and local_name(c) in KINDS)
            ]
            if not candidates:
                break
            head = candidates[0]
        if head.tag == ruleml("Atom"):
            for name, field in (("Rel", "action"), ("Ind", "object")):
                leaves = head.findall(ruleml(name))
                if len(leaves) != 1 or field not in owner:
                    continue
                leaf = leaves[0]
                if leaf.text == owner[field]["text"] and not leaf.get("keyref"):
                    bindings[leaf] = {"statement": sid, "field": field}
    return bindings


def read_structure(text: str) -> dict:
    """Read foreign OASIS XML for structural interchange, without claiming execution."""
    root = parse(text)
    if root.get("type") == vocab.DOCUMENT:
        from ._read import read

        return read(text)
    return preserve(root)


def preserve(root):
    form = "normal" if any(is_skippable(n) for n in root.iter()) else "compact"
    _valid(root, form)
    # A compact tree encodes argument order positionally. Never lose a differing index.
    for parent in root.iter():
        positions = Counter()
        for child in parent:
            positions[child.tag] += 1
            if child.get("index") and int(child.get("index")) != positions[child.tag]:
                raise ValueError("cannot preserve out-of-order RuleML indices")
    compactify(root)
    copy = deepcopy(root)
    for term in copy.iter(ruleml("Rel"), ruleml("Fun"), ruleml("Ind")):
        if term.get("iri") and not term.text and not term.get("keyref"):
            term.text = term.get("iri")

    # Derive unnamed source identifiers from structure, independent of XML prefixes.
    identity = json.dumps(_tree(root, {}), sort_keys=True, ensure_ascii=False)
    try:
        doc = read_foreign(copy, identity, ImportLog("legalruleml"), locations(copy))
    except ValueError as exc:
        # Keep an unprojectable document inert. In particular a defeater never
        # becomes a statement that asserts its head.
        from ._read_foreign import _digest
        from ._xml import XML_BASE

        doc = {
            "profile_version": vocab.PROFILE_VERSION,
            "primary_source": {"same_as": root.get(XML_BASE) or _digest(identity)},
            "statements": [],
        }
        reason = str(exc)
    else:
        reason = None
    doc["ruleml"] = {"version": 1, "root": _tree(root, _bindings(root, doc))}
    if reason:
        doc["ruleml"]["unprojected"] = reason
    unresolved = sorted(set(_references(root)))
    if unresolved:
        doc["ruleml"]["unresolved"] = unresolved
    return doc


def _valid(root, form):
    validator = schema(form)
    if not validator.validate(root):
        raise ValueError(f"invalid {form} LegalRuleML: {validator.error_log.last_error}")


def _references(root):
    keys = {
        value.lstrip(":#")
        for node in root.iter()
        for name in ("key", "refersTo")
        if (value := node.get(name))
    }
    for node in root.iter():
        for name in ("keyref", "over", "under"):
            value = node.get(name, "")
            if value.startswith(("#", ":")) and value[1:] not in keys:
                yield value


def _edge(parent, node):
    """Reconstruct skippable edges from the metamodel, never from vocabulary IRIs."""
    p, c = local_name(parent), local_name(node)
    if node.tag in (lrml("Comment"), lrml("Paraphrase")):
        return lrml("has" + c), False
    if p == "Statements" and c.endswith("Statement"):
        return lrml("hasStatement"), False
    if (
        p
        in {
            "LegalRuleML",
            "Statements",
            "LegalSources",
            "LegalReferences",
            "Roles",
            "Sources",
            "Associations",
            "Jurisdictions",
            "Times",
            "TemporalCharacteristics",
            "Authorities",
            "Agents",
            "Figures",
            "References",
            "Contexts",
        }
        and c[0].isupper()
    ):
        return lrml("has" + c), False
    if p.endswith("Statement") and p != "FactualStatement" and c[0].isupper():
        return lrml("hasTemplate"), False
    if not c[0].isupper():
        return None, False
    if p in ("Atom", "Expr", "Time"):
        if c in ("Rel", "Fun"):
            return ruleml("op"), False
        return ruleml("arg"), True
    if p in ("And", "Or", "Operation", "SuborderList"):
        return ruleml("formula"), True
    if p in KINDS:
        return ruleml("formula"), False
    if p in ("Exists", "Forall"):
        return ruleml("declare" if c == "Var" else "formula"), False
    if p in ("Neg", "Naf"):
        return ruleml("strong" if p == "Neg" else "weak"), False
    if p == "Equal":
        return ruleml("left" if len(parent) == 0 else "right"), False
    return None, False


def _element(tree, owners, compact, root=False):
    from lxml import etree

    attrs = dict(tree.get("attributes", {}))
    namespaces = NSMAP.copy() if root else {}
    if TYPE in attrs and attrs[TYPE].startswith("{"):
        name = etree.QName(attrs[TYPE])
        prefix = next((k for k, ns in NSMAP.items() if ns == name.namespace), "dt")
        namespaces[prefix] = name.namespace
        attrs[TYPE] = f"{prefix}:{name.localname}"
    node = etree.Element(tree["name"], attrs, nsmap=namespaces)
    if binding := tree.get("binding"):
        sid, field = binding["statement"], binding["field"]
        if sid not in owners or field not in owners[sid]:
            raise ValueError(f"dangling RuleML binding to {sid!r}.{field}")
        node.text = owners[sid][field]["text"]
    else:
        node.text = tree.get("text")
    node.tail = tree.get("tail")
    indexes = Counter()
    for child in tree.get("children", []):
        inner = _element(child, owners, compact)
        edge, indexed = (None, False) if compact else _edge(node, inner)
        if edge:
            wrapper = etree.SubElement(node, edge)
            if indexed:
                indexes[edge] += 1
                wrapper.set("index", str(indexes[edge]))
            wrapper.append(inner)
        else:
            node.append(inner)
    return node


def materialize(doc, compact=True):
    owners = {s["key"]: s for s in _statements(doc)}
    root = _element(doc["ruleml"]["root"], owners, compact, True)
    if root.tag != lrml("LegalRuleML") or root.get("type") == vocab.DOCUMENT:
        raise ValueError("foreign RuleML requires an unclaimed LegalRuleML root")
    _valid(root, "compact" if compact else "normal")
    missing = set(_references(root)) - set(doc["ruleml"].get("unresolved", []))
    if missing:
        raise ValueError(f"dangling RuleML references: {sorted(missing)}")
    return root


def check_structure(doc):
    """Refuse stale projections and edits for which there is no reversible binding."""
    from ...verify import differences

    root = materialize(doc)
    back = preserve(root)
    changed = differences(canonical(doc), back)
    if changed:
        raise ValueError(f"RuleML binding differs at {changed[0]}")


def write_structure(doc, compact):
    root = materialize(doc, compact)
    fragments = {
        node.get("key").removeprefix("st-"): serialize(node, False)
        for node in root.iter(*(lrml(name) for name in STATEMENT_TAGS))
        if node.get("key")
    }
    return Written(serialize(root, True, in_place=True), fragments)


def unsupported(doc, target):
    """A path to each attached constraint, including its owner and nested terms."""
    from ...report import ImportEntry, ImportRefused

    def slots(node, path):
        if node["name"] == ruleml("slot"):
            yield path
        for i, child in enumerate(node.get("children", [])):
            yield from slots(child, f"{path}.children[{i}]")

    paths = list(slots(doc["ruleml"]["root"], "ruleml.root")) or ["ruleml.root"]
    consequence = f"{target} cannot execute this structure without omitting a constraint"
    refusal = ImportRefused(
        "foreign LegalRuleML",
        [("lost", ImportEntry("ruleml", path, consequence)) for path in paths],
    )
    refusal.args = (f"Cannot write {target} safely. {refusal.issues[0]}",)
    return refusal
