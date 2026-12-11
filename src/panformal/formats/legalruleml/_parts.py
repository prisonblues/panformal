"""The top-level elements one statement contributes, gathered by tier.

The schema wants a document's metadata first, then its associations, then its
statements (LegalRuleML 5.16), so each statement's elements are kept in three lists
and the writer interleaves them. A statement's fragment is its three lists in order.
"""

from typing import TYPE_CHECKING

from ._xml import lrml

if TYPE_CHECKING:
    from lxml.etree import _Element


def sub(parent: "_Element", tag: str, attrs: dict | None = None) -> "_Element":
    """A child element; lxml sets `attrs` in their order."""
    from lxml.etree import SubElement

    return SubElement(parent, tag, attrs) if attrs else SubElement(parent, tag)


def new(tag: str, attrs: dict | None = None) -> "_Element":
    from lxml.etree import Element

    return Element(tag, attrs) if attrs else Element(tag)


def edge(name: str, child: "_Element") -> "_Element":
    wrapper = new(lrml(name))
    wrapper.append(child)
    return wrapper


class Parts:
    """One statement's metadata, associations and statements, created as needed."""

    def __init__(
        self, sid: str, quotes: str = "", associations: str = "", quote_key: str = "lq-{n}-{sid}"
    ):
        self.sid = sid
        self.meta: list[_Element] = []
        self.associations: list[_Element] = []
        self.text: list[_Element] = []
        self._names = {"quotes": quotes or f"lq-{sid}", "associations": associations}
        self._collections: dict[str, _Element] = {}
        self._quotes: dict[str, str] = {}  # selector IRI -> key
        self._quote_key = quote_key

    def _collection(self, name: str, tag: str, key: str, tier: list) -> "_Element":
        if name not in self._collections:
            collection = new(lrml(tag), {"key": key})
            self._collections[name] = collection
            tier.append(edge(f"has{tag}", collection))
        return self._collections[name]

    def quote(self, iri: str) -> str:
        """The key of a LegalSource for a quote selector, one per distinct selector."""
        if iri not in self._quotes:
            collection = self._collection(
                "quotes", "LegalSources", self._names["quotes"], self.meta
            )
            key = self._quote_key.format(n=len(self._quotes) + 1, sid=self.sid)
            member = sub(collection, lrml("hasLegalSource"))
            sub(member, lrml("LegalSource"), {"key": key, "sameAs": iri})
            self._quotes[iri] = key
        return self._quotes[iri]

    def source(self, key: str, iri: str) -> None:
        """An lrml:Source aliasing a rule in another document (4.3.1, 5.5.2.1)."""
        collection = self._collection("sources", "Sources", f"sx-{self.sid}", self.meta)
        sub(sub(collection, lrml("hasSource")), lrml("Source"), {"key": key, "sameAs": iri})

    def time(self, key: str) -> "_Element":
        from ._xml import ruleml

        collection = self._collection("times", "Times", f"ts-{self.sid}", self.meta)
        return sub(sub(collection, lrml("hasTime")), ruleml("Time"), {"key": key})

    def temporal_characteristic(self, key: str) -> "_Element":
        collection = self._collection(
            "temporal", "TemporalCharacteristics", f"cs-{self.sid}", self.meta
        )
        member = sub(collection, lrml("hasTemporalCharacteristic"))
        return sub(member, lrml("TemporalCharacteristic"), {"key": key})

    def association(self) -> "_Element":
        key = self._names["associations"] or f"as-{self.sid}"
        collection = self._collection("associations", "Associations", key, self.associations)
        return sub(sub(collection, lrml("hasAssociation")), lrml("Association"))

    def context(self, target: str, applies: str) -> None:
        """A Context that puts the statement's associations in scope of `target`."""
        context = new(lrml("Context"), {"key": f"cx-{self.sid}"})
        sub(context, lrml("appliesAssociations"), {"keyref": f"#as-{self.sid}"})
        sub(context, lrml(applies), {"keyref": f"#{target}"})
        self.text.append(edge("hasContext", context))

    def absorb(self, other: "Parts") -> None:
        self.meta += other.meta
        self.associations += other.associations
        self.text += other.text
