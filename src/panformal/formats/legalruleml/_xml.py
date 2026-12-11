"""XML plumbing shared by the LegalRuleML reader and writer.

lxml is imported inside functions, never at module level, so `import panformal`
stays cheap (DECISIONS D1).
"""

from functools import cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lxml.etree import _Element

LRML = "http://docs.oasis-open.org/legalruleml/ns/v1.0/"
RULEML = "http://ruleml.org/spec"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
XS = "http://www.w3.org/2001/XMLSchema"
XML_BASE = "{http://www.w3.org/XML/1998/namespace}base"
NSMAP = {"lrml": LRML, "ruleml": RULEML, "xs": XS, "xsi": XSI}

# Section 3.8 of the specification: the RuleML edges whose tags the compact
# serialization deletes.
RULEML_SKIPPABLE = frozenset(
    {"arg", "op", "torso", "left", "right", "formula", "declare", "weak", "strong"}
)
# LegalRuleML edges that start with "has" but are not skippable (the OASIS
# compactifier, xslt/lrml-xml/compactifier/lrml_compactifier_module.xslt).
LRML_KEPT = frozenset({"hasQualification", "hasStrength", "hasTemplate"})


def lrml(local: str) -> str:
    return f"{{{LRML}}}{local}"


def ruleml(local: str) -> str:
    return f"{{{RULEML}}}{local}"


RULEML_EDGES = frozenset(ruleml(name) for name in RULEML_SKIPPABLE)
LRML_KEPT_EDGES = frozenset(lrml(name) for name in LRML_KEPT)
LRML_HAS = lrml("has")
HAS_TEMPLATE = lrml("hasTemplate")


def local_name(element: "_Element") -> str:
    return _split(element)[1]


def namespace(element: "_Element") -> str:
    return _split(element)[0]


def _split(element: "_Element") -> tuple[str, str]:
    """An element's namespace ("" for none) and local name, as lxml's QName gives them.

    A document has few distinct tags, so each is split once (`_split_tag`)."""
    if isinstance(element.tag, str):
        return _split_tag(element.tag)
    from lxml import etree

    name = etree.QName(element)
    return name.namespace or "", name.localname


@cache
def _split_tag(tag: str) -> tuple[str, str]:
    from lxml import etree

    name = etree.QName(tag)
    return name.namespace or "", name.localname


def is_skippable(element: "_Element") -> bool:
    """True for an edge whose tags the compact serialization deletes (spec 3.8, 5.7.2).

    Only an edge with a child element is skipped; a leaf edge (keyref or iri only)
    stays in both serializations. A LegalRuleML edge starts with "has".
    """
    tag = element.tag
    if not isinstance(tag, str) or len(element) == 0:
        return False
    if tag == HAS_TEMPLATE:
        parent = element.getparent()
        return parent is not None and local_name(parent) != "FactualStatement"
    if tag.startswith(LRML_HAS):
        return tag not in LRML_KEPT_EDGES
    return tag in RULEML_EDGES


def compactify(root: "_Element") -> "_Element":
    """Delete the tags of skippable edges, in place: normalized becomes compact.

    This is the specification's own definition of the compact serialization (3.8,
    5.7.2), so it is a no-op on a document that is already compact. Comments and
    Paraphrases are inside annotation edges, so they are not touched beyond losing
    their `hasComment` or `hasParaphrase` wrapper.
    """
    for element in list(root.iter()):
        if element is not root and is_skippable(element):
            _unwrap(element)
    return root


def _unwrap(element: "_Element") -> None:
    parent = element.getparent()
    index = parent.index(element)
    children = list(element)
    tail = element.tail
    parent.remove(element)
    for offset, child in enumerate(children):
        parent.insert(index + offset, child)
    if children:
        children[-1].tail = tail


def parse(text: str) -> "_Element":
    """Parse LegalRuleML safely: no network, no external entities, no comments."""
    from lxml import etree

    parser = etree.XMLParser(
        no_network=True,
        resolve_entities="internal",
        load_dtd=False,
        remove_comments=True,
        remove_pis=True,
        remove_blank_text=True,
    )
    try:
        root = etree.fromstring(text.encode("utf-8"), parser)
    except etree.XMLSyntaxError as exc:
        raise ValueError(f"not well-formed XML: {exc}") from None
    if root.tag != lrml("LegalRuleML"):
        raise ValueError(f"the root element is {root.tag}, not lrml:LegalRuleML")
    return root


def serialize(element: "_Element", declaration: bool, in_place: bool = False) -> str:
    """Indent a copy of `element` and serialize it, deterministically.

    A copy of an element declares only the namespaces it uses, which is what a
    statement's fragment holds. A whole document (`in_place`, for its root) needs no
    copy: it is indented where it is, once nothing else will be taken from it (D27)."""
    from copy import deepcopy

    from lxml import etree

    copy = element if in_place else deepcopy(element)
    etree.indent(copy, space="  ")
    text = etree.tostring(copy, encoding="unicode", with_tail=False)
    head = '<?xml version="1.0" encoding="UTF-8"?>\n' if declaration else ""
    return head + text + "\n"


PREFIXES = {LRML: "lrml", RULEML: "ruleml"}


def locations(root: "_Element") -> dict["_Element", str]:
    """Each element's place in the input as written: its line and an XPath.

    Taken before compactify changes the tree, so the XPath names the elements of the
    input, edges included. Prefixes are lrml: and ruleml:; positions count siblings with
    the same tag, from 1.
    """
    places = {root: f"line {root.sourceline}, /{_step(root, 1)}"}
    paths = {root: f"/{_step(root, 1)}"}
    for parent in root.iter():
        counts: dict[str, int] = {}
        for child in parent:
            if not isinstance(child.tag, str):
                continue
            counts[child.tag] = counts.get(child.tag, 0) + 1
            paths[child] = f"{paths[parent]}/{_step(child, counts[child.tag])}"
            places[child] = f"line {child.sourceline}, {paths[child]}"
    return places


def _step(element: "_Element", position: int) -> str:
    prefix = PREFIXES.get(namespace(element))
    name = f"{prefix}:{local_name(element)}" if prefix else element.tag
    return f"{name}[{position}]"
