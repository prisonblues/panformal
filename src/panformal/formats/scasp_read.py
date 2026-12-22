"""panformal's s(CASP) reader (see docs/DECISIONS.md D17).

Two kinds of program are read. A program in panformal's own vocabulary (the writer's
facts `statement/2`, `input/3`, `reading_of/6` and the rest, D11) is read from its facts
and its condition clauses (`in_scope`, `met`, `cond`, `requirements_met`, `req`,
`-applies`, and `one_member` for a group of one), then written again and compared clause
by clause: a clause the writer would not make from what was read is refused, so nothing
in the program goes unread. Any other program is read as hand-written rules
(scasp_rules). Provenance comments in the writer's regular form are
read back too, as the coverage table's `partial` entries say.
"""

import re

from ..model import VERSION, canonical
from ..report import ImportLog
from .scasp_syntax import Atom, Clause, Compound, Num, ScaspError, Term, parse, show

_KINDS = ("obligation", "prohibition", "permission", "right", "constitutive")
_DEONTIC = ("must", "must_not", "may", "entitled")
_INPUTS = ("fact", "judgement", "reference")
_TIME_TEXT = {
    "time_comparator": "comparator",
    "time_runs_from": "has_beginning",
    "time_convention": "conforms_to",
    "time_qualifier": "qualifier",
    "time_bound_reason": "comment",
}
# Comments the writer adds that are notes, never provenance.
_NOTES = re.compile(
    r"^ (An exception to .*: see exception/1\.|The overrides form a cycle: .*"
    r"|.* is outside this document: no exception is made\.|Repairs .*, which is .*"
    r"|Choose a reading .*|Jurisdiction: .*)$"
)
_HEADER = re.compile(r"^ (\S+): (" + "|".join(_KINDS) + r"|ambiguous)\b")
_IRI = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:\S+$")


def read(text: str, log: ImportLog | None = None) -> dict:
    """A model document from an s(CASP) program."""
    log = log if log is not None else ImportLog("scasp", strict=True)
    clauses = parse(text)
    if any(_is_vocabulary(c.term) for c in clauses):
        return _Vocabulary(clauses).document()
    from .scasp_rules import read_rules

    return read_rules(text, clauses, log)


def _is_vocabulary(term: Term) -> bool:
    """Whether a clause is one only panformal's writer makes: a statement/2 fact with one
    of its kinds, a reading_of/6 fact or source(same_as, _)."""
    if not isinstance(term, Compound):
        return False
    if term.name == "statement" and len(term.args) == 2:
        return isinstance(term.args[1], Atom) and term.args[1].name in _KINDS
    if term.name == "source" and len(term.args) == 2:
        return term.args[0] == Atom("same_as")
    return term.name == "reading_of" and len(term.args) == 6


# Pieces of terms.


def text_of(term: Term) -> str:
    """The text a writer's string term holds: a quoted atom, or padded(' text ')."""
    if isinstance(term, Atom):
        return term.name
    if isinstance(term, Compound) and term.name == "padded" and len(term.args) == 1:
        inner = term.args[0]
        padded = isinstance(inner, Atom) and len(inner.name) > 2
        if padded and inner.name.startswith(" ") and inner.name.endswith(" "):
            return inner.name[1:-1]
    raise ScaspError(term.line, f"expected a text, found {show(term)}")


def number_of(term: Term) -> int | float:
    if not isinstance(term, Num):
        raise ScaspError(term.line, f"expected a number, found {show(term)}")
    text = term.text
    return float(text) if any(c in text for c in ".eE") else int(text)


def name_of(term: Term) -> str:
    if not isinstance(term, Atom):
        raise ScaspError(term.line, f"expected an atom, found {show(term)}")
    return term.name


def split(term: Term) -> tuple[Term, list[Term]]:
    """A clause's head and its body literals."""
    if isinstance(term, Compound) and term.name == ":-" and len(term.args) == 2:
        return term.args[0], conjuncts(term.args[1])
    return term, []


def conjuncts(term: Term) -> list[Term]:
    if isinstance(term, Compound) and term.name == "," and len(term.args) == 2:
        return conjuncts(term.args[0]) + conjuncts(term.args[1])
    return [term]


def is_directive(term: Term) -> bool:
    return isinstance(term, Compound) and len(term.args) == 1 and term.name in ("#", ":-", "?-")


def unsigned(term: Term) -> tuple[bool, Term]:
    """(told false, the literal without its classical negation)."""
    if isinstance(term, Compound) and term.name == "-" and len(term.args) == 1:
        return True, term.args[0]
    return False, term


def parse_link(comment: str, doc_source: str) -> dict:
    """A source link from a writer's provenance comment: `ref_id[, system_source]: "quote"`,
    `"quote"`, either with ` (after "prefix")`, a citation alone, or the source's IRI."""
    text = comment[1:] if comment.startswith(" ") else comment
    quote = prefix = None
    after = re.search(r' \(after "(.*)"\)$', text)
    if after and text[: after.start()].endswith('"'):
        text, prefix = text[: after.start()], after.group(1)
    if text.startswith('"') and text.endswith('"') and len(text) > 1:
        head, quote = "", text[1:-1]
    elif text.endswith('"') and ': "' in text:
        head, _, rest = text.partition(': "')
        quote = rest[:-1]
    else:
        head = text
    link = {"system_source": doc_source}
    before, sep, last = head.rpartition(", ")
    if sep and _IRI.match(last):
        link["system_source"], head = last, before
    elif _IRI.match(head) and quote is None:
        link["system_source"], head = head, ""
    if head:
        link["ref_id"] = head
    if quote:
        link["quote"] = quote
        if prefix:
            link["prefix"] = prefix
    return link


def source_comment(clause: Clause) -> str | None:
    """The provenance comment just before a fact, if it has one."""
    if clause.comments and not _NOTES.match(clause.comments[-1]):
        return clause.comments[-1]
    return None


# panformal's own vocabulary.


class _Vocabulary:
    def __init__(self, clauses: list[Clause]) -> None:
        self.clauses = clauses
        self.facts: dict[str, list[tuple[tuple[Term, ...], Clause]]] = {}
        self.bodies: dict[tuple[bool, str], list[list[Term]]] = {}
        self.bearers: dict[tuple[str, str], str] = {}
        for clause in clauses:
            if not is_directive(clause.term):
                self._index(clause)
        self.doc_source = self._source().get("same_as", "")
        self.roles = {name_of(args[0]): text_of(args[1]) for args, _ in self.fact("party", 3)}
        self.inputs = {name_of(a[1]): (a, c) for a, c in self.fact("input", 3)}
        groups = self.fact("one_member", 2)
        self.one_member = {show(args[0]): name_of(args[1]) for args, _ in groups}
        self.keys = self._keys()

    def _index(self, clause: Clause) -> None:
        head, body = split(clause.term)
        negative, positive = unsigned(head)
        if not body and not negative and isinstance(positive, Compound):
            self.facts.setdefault(f"{positive.name}/{len(positive.args)}", []).append(
                (positive.args, clause)
            )
        self.bodies.setdefault((negative, show(positive)), []).append(body)
        deontic = isinstance(positive, Compound) and positive.name in _DEONTIC
        if body and not negative and deontic and len(positive.args) == 2:
            statement, party = name_of(positive.args[1]), name_of(positive.args[0])
            self.bearers[statement, positive.name] = party

    def fact(self, name: str, arity: int) -> list[tuple[tuple[Term, ...], Clause]]:
        return self.facts.get(f"{name}/{arity}", [])

    def facts_about(self, name: str, arity: int, a: str) -> list[tuple[tuple, Clause]]:
        return [(args, c) for args, c in self.fact(name, arity) if name_of(args[0]) == a]

    def link(self, clause: Clause) -> dict | None:
        comment = source_comment(clause)
        return None if comment is None else parse_link(comment, self.doc_source)

    def _source(self) -> dict:
        return {name_of(args[0]): text_of(args[1]) for args, _ in self.fact("source", 2)}

    def _keys(self) -> dict[str, str]:
        """Each statement atom's key. The atom is the key with `_` made `-` (and a number
        after it where two keys would clash), so the exact key comes from the header
        comment before the statement's `statement/2` fact, or else from a relation or
        reference target."""
        keys: dict[str, str] = {}
        for args, clause in self.fact("statement", 2):
            for comment in clause.comments:
                match = _HEADER.match(comment)
                if match:
                    keys[name_of(args[0])] = match.group(1)
        targets = [args[2] for args, _ in self.fact("relation", 4)]
        targets += [args[1] for args, _ in self.fact("refers_to", 2)]
        known = set(keys.values())
        for target in targets:
            key = text_of(target)
            if key not in known:
                keys.setdefault(key.replace("_", "-"), key)
        return keys

    def key(self, a: str) -> str:
        return self.keys.get(a, a)

    def document(self) -> dict:
        doc: dict = {"profile_version": VERSION, "primary_source": self._source()}
        doc["roles"] = self._roles()
        doc["terms"] = self._terms()
        doc["statements"] = [self._top(a) for a in self._order()]
        doc = canonical(doc)
        self._compare(doc)
        return doc

    def _order(self) -> list[str]:
        readings = {name_of(args[1]) for args, _ in self.fact("reading_of", 6)}
        order: list[str] = []
        for clause in self.clauses:
            head, body = split(clause.term)
            if body or not isinstance(head, Compound):
                continue
            if (head.name, len(head.args)) not in (("statement", 2), ("reading_of", 6)):
                continue
            a = name_of(head.args[0])
            if a not in readings and a not in order:
                order.append(a)
        return order

    def _roles(self) -> list[dict]:
        parents = {name_of(a[0]): name_of(a[1]) for a, _ in self.fact("kind_of", 2)}
        keys = {name_of(args[0]): text_of(args[1]) for args, _ in self.fact("party", 3)}
        roles = []
        for args, clause in self.fact("party", 3):
            role = {"key": text_of(args[1]), "label": text_of(args[2])}
            parent = parents.get(name_of(args[0]))
            if parent is not None:
                if parent not in keys:
                    raise ScaspError(clause.line, f"kind_of/2 names no party: {parent}")
                role["sub_class_of"] = keys[parent]
            role["source"] = self.link(clause)
            roles.append(role)
        return roles

    def _terms(self) -> list[dict]:
        terms = []
        for args, clause in self.fact("term", 3):
            term = {"key": text_of(args[1]), "label": text_of(args[2])}
            for comment in clause.comments:
                for field, words in (("is_defined_by", " Defined in "), ("source", " Used in ")):
                    if comment.startswith(words):
                        term[field] = parse_link(comment[len(words) :], self.doc_source)
            terms.append(term)
        return terms

    # Statements.

    def _top(self, a: str) -> dict:
        readings = self.facts_about("reading_of", 6, a)
        if not readings:
            return self._statement(a)
        first = min(c.line for _, c in readings)
        header = next((c for c in self.clauses if c.line < first and _owns(c, a)), None)
        alternatives = []
        for args, _ in sorted(readings, key=lambda r: int(text_of(r[0][3])[1:] or 0)):
            alternatives.append(
                {
                    "primary": name_of(args[2]) == "primary",
                    "answer": text_of(args[5]),
                    "statement": self._statement(name_of(args[1])),
                }
            )
        statement = {"key": self.key(a), "question": text_of(readings[0][0][4])}
        statement["alternatives"] = alternatives
        if header is None:
            return statement | {"source": {"system_source": self.doc_source}}
        return statement | self._provenance(header)

    def _statement(self, a: str) -> dict:
        found = self.facts_about("statement", 2, a)
        if not found:
            raise ScaspError(1, f"no statement/2 fact for {a}")
        args, clause = found[0]
        kind = name_of(args[1])
        statement = {"key": self.key(a), "modality": None if kind == "constitutive" else kind}
        statement["bearer"] = self._bearer(a, kind, clause)
        statement |= self._words(a)
        statement |= self._conditions(a)
        statement["times"] = self._times(a)
        statement["relations"] = self._relations(a)
        return statement | self._provenance(clause)

    def _provenance(self, clause: Clause) -> dict:
        """A statement's source and jurisdiction, from the comments after its header."""
        comments = list(clause.comments)
        out: dict = {"source": {"system_source": self.doc_source}}
        start = next((i for i, c in enumerate(comments) if _HEADER.match(c)), None)
        if start is None:
            return out
        for comment in comments[start + 1 :]:
            if comment.startswith(" Jurisdiction: "):
                out["jurisdiction"] = comment[len(" Jurisdiction: ") :]
            elif not _NOTES.match(comment) and out["source"] == {"system_source": self.doc_source}:
                out["source"] = parse_link(comment, self.doc_source)
        return out

    def _bearer(self, a: str, kind: str, clause: Clause) -> str | None:
        if kind == "constitutive":
            return self._constitutive_bearer(a)
        name = _DEONTIC[_KINDS.index(kind)]
        if (a, name) not in self.bearers:
            raise ScaspError(clause.line, f"no {name}/2 rule for {a}")
        party = self.bearers[a, name]
        if party == "unstated":
            return None
        if party not in self.roles:
            raise ScaspError(clause.line, f"{name}/2 names no party: {party}")
        return self.roles[party]

    def _constitutive_bearer(self, a: str) -> str | None:
        """A constitutive statement has no deontic rule; a bearer/2 fact names its bearer."""
        for args, clause in self.facts_about("bearer", 2, a):
            return self._party("bearer", args, clause)
        return None

    def _party(self, predicate: str, args: tuple, clause: Clause) -> str:
        party = name_of(args[1])
        if party not in self.roles:
            raise ScaspError(clause.line, f"{predicate}/2 names no party: {party}")
        return self.roles[party]

    def _words(self, a: str) -> dict:
        out: dict = {}
        for args, _ in self.facts_about("description", 2, a):
            out["description"] = text_of(args[1])
        for args, _ in self.facts_about("as_drafted", 2, a):
            out["paraphrase"] = text_of(args[1])
        for args, clause in self.facts_about("owed_to", 2, a):
            out["auxiliary_party"] = self._party("owed_to", args, clause)
        for args, clause in self.facts_about("presumption", 2, a):
            out["presumption"] = {"kind": name_of(args[1]), "source": self.link(clause)}
        for args, clause in self.facts_about("burden", 2, a):
            if "presumption" not in out:
                raise ScaspError(clause.line, f"burden/2 needs a presumption/2 fact for {a}")
            out["presumption"]["burden"] = self._party("burden", args, clause)
        for field in ("action", "object"):
            for args, clause in self.facts_about(field, 2, a):
                out[field] = {"text": text_of(args[1]), "source": self.link(clause)}
        return out

    def _conditions(self, a: str) -> dict:
        atom = show(Atom(a))
        out: dict = {}
        if (False, f"in_scope({atom})") in self.bodies:
            out["scope"] = self._node(f"in_scope({atom})")
        if (False, f"met({atom})") in self.bodies:
            out["if"] = self._strip_breaches(self._node(f"met({atom})"))
        closing = [f"-(met({atom}))"]
        if "scope" in out:
            closing.insert(0, f"in_scope({atom})")
        out["closed"] = any(
            [show(lit) for lit in body if not _guard(lit, a)] == closing
            for body in self.bodies.get((True, f"applies({atom})"), [])
        )
        if (False, f"requirements_met({atom})") in self.bodies:
            out["requirements"] = self._node(f"requirements_met({atom})")
        return out

    def _node(self, head: str) -> dict:
        """The condition tree whose clauses have this head: told-true clauses if there are
        any, else told-false ones, which are their dual. A `one_member` fact says the
        head is a group of one, whose clauses are its member's."""
        node = self._clauses(head)
        group = self.one_member.get(head)
        return {"op": group, "formulas": [node]} if group else node

    def _clauses(self, head: str) -> dict:
        positive = self.bodies.get((False, head))
        if positive:
            if len(positive) == 1:
                children = [self._literal(lit) for lit in positive[0]]
                return children[0] if len(children) == 1 else _junction("and", children)
            if _is_xor_positive(positive):
                limbs = [self._literal(positive[i][i]) for i in range(len(positive))]
                return _junction("xor", limbs)
            return _junction("or", [self._only(body, head) for body in positive])
        negative = self.bodies.get((True, head))
        if not negative:
            raise ScaspError(1, f"nothing defines {head}")
        if len(negative) == 1:
            children = [self._dual(lit) for lit in negative[0]]
            return children[0] if len(children) == 1 else _junction("or", children)
        if _is_xor_negative(negative):
            return _junction("xor", [self._dual(lit) for lit in negative[0]])
        return _junction("and", [self._dual(self._only_term(body, head)) for body in negative])

    def _dual(self, term: Term) -> dict:
        """The formula a told-false clause's literal is the negation of."""
        node = self._literal(term)
        return node["formulas"][0] if unsigned(term)[0] else {"op": "neg", "formulas": [node]}

    def _only(self, body: list[Term], head: str) -> dict:
        return self._literal(self._only_term(body, head))

    def _only_term(self, body: list[Term], head: str) -> Term:
        if len(body) != 1:
            line = body[0].line if body else 1
            raise ScaspError(line, f"a clause for {head} must have one condition here")
        return body[0]

    def _literal(self, term: Term) -> dict:
        negative, inner = unsigned(term)
        if not isinstance(inner, Compound) or len(inner.args) not in (1, 2):
            raise ScaspError(term.line, f"not a condition in panformal's vocabulary: {show(term)}")
        if inner.name in _INPUTS and len(inner.args) == 1:
            node = self._input(inner)
        elif inner.name in ("cond", "req") and len(inner.args) == 2:
            node = self._node(show(inner))
        elif inner.name == "breached" and len(inner.args) == 1:
            node = {"op": "breach", "target": name_of(inner.args[0])}
        else:
            raise ScaspError(term.line, f"not a condition in panformal's vocabulary: {show(term)}")
        return {"op": "neg", "formulas": [node]} if negative else node

    def _input(self, literal: Compound) -> dict:
        name = name_of(literal.args[0])
        if name not in self.inputs:
            raise ScaspError(literal.line, f"no input/3 fact for {name}")
        args, clause = self.inputs[name]
        kind = name_of(args[0])
        if kind != literal.name:
            raise ScaspError(literal.line, f"{name} is a {kind} input, not a {literal.name}")
        node = {"op": "atom", "kind": "holds" if kind == "reference" else kind}
        node["rel"] = text_of(args[2])
        if kind == "reference":
            refers = self.facts_about("refers_to", 2, name)
            if not refers:
                raise ScaspError(clause.line, f"no refers_to/2 fact for {name}")
            node["target"] = text_of(refers[0][0][1])
            for ended, _ in self.facts_about("refers_to_outcome", 2, name):
                node["outcome"] = name_of(ended[1])
        node["source"] = self.link(clause)
        return node

    def _strip_breaches(self, node: dict) -> dict | None:
        """The conditions without the breach a reparation's trigger adds to them."""
        if _breaches(node):
            return None
        if node["op"] == "and" and len(node["formulas"]) == 2 and _breaches(node["formulas"][1]):
            node = node["formulas"][0]
        if _has_breach(node):
            raise ScaspError(1, "a breach in the conditions is not where the writer puts it")
        return node

    def _times(self, a: str) -> list[dict]:
        items: dict[int, dict] = {}
        for args, clause in self.facts_about("time", 4, a):
            item = {"kind": name_of(args[2]), "paraphrase": text_of(args[3]), "duration": None}
            item["source"] = self.link(clause)
            items[number_of(args[1])] = item
        for args, clause in self.facts_about("time_bound", 5, a):
            item = self._time_item(items, args, clause)
            item["duration"] = {
                "numeric_duration": number_of(args[2]),
                "unit_type": name_of(args[3]),
            }
            if name_of(args[4]) != "none":
                item["comparator"] = text_of(args[4])
        for name, field in _TIME_TEXT.items():
            for args, clause in self.facts_about(name, 3, a):
                self._time_item(items, args, clause)[field] = text_of(args[2])
        for args, clause in self.facts_about("time_beginning", 5, a):
            item = self._time_item(items, args, clause)
            op = name_of(args[2])
            found = item.setdefault("beginnings", {"op": op, "events": []})
            if found["op"] != op or number_of(args[3]) != len(found["events"]) + 1:
                raise ScaspError(clause.line, "one item's beginnings share a word and count from 1")
            found["events"].append(text_of(args[4]))
        for args, clause in self.facts_about("time_date", 3, a):
            self._time_item(items, args, clause)["date"] = _date(args[2])
        return [items[i] for i in sorted(items)]

    def _time_item(self, items: dict[int, dict], args: tuple, clause: Clause) -> dict:
        index = number_of(args[1])
        if index not in items:
            raise ScaspError(clause.line, f"no time/4 fact for item {index}")
        return items[index]

    def _relations(self, a: str) -> list[dict]:
        relations = []
        for args, clause in self.facts_about("relation", 4, a):
            relation = {"type": name_of(args[1]), "target": text_of(args[2])}
            relation["inferred"] = name_of(args[3]) == "inferred"
            relation["source"] = self.link(clause)
            relations.append(relation)
        return relations

    def _compare(self, doc: dict) -> None:
        """Refuse a program whose code is not what the writer makes of what was read."""
        from .scasp import OUTPUT_VERSION, write

        try:
            again = parse(write(doc).text)
        except (KeyError, StopIteration, ValueError) as error:
            raise ScaspError(1, f"the facts do not make a consistent model ({error})") from None
        mine = [(c.line, show(c.term)) for c in self.clauses if not _is_pred(c.term)]
        theirs = [show(c.term) for c in again if not _is_pred(c.term)]
        for k, (line, text) in enumerate(mine):
            if k >= len(theirs) or theirs[k] != text:
                raise ScaspError(line, _edited(self.clauses, OUTPUT_VERSION))
        if len(theirs) > len(mine):
            line = self.clauses[-1].line if self.clauses else 1
            raise ScaspError(line, "clauses the writer makes from these facts are missing")


def _edited(clauses: list[Clause], version: str) -> str:
    message = (
        "this clause is not what panformal's s(CASP) writer makes of the facts and "
        "conditions read, so the program was edited after it was written"
    )
    header = " ".join(clauses[0].comments) if clauses else ""
    match = re.search(r"\(output version (\S+)\)", header)
    if match and match.group(1) != version:
        message += f" (it names output version {match.group(1)}; this reader reads {version})"
    return message


def _owns(clause: Clause, a: str) -> bool:
    match = next((_HEADER.match(c) for c in clause.comments if _HEADER.match(c)), None)
    return match is not None and match.group(1).replace("_", "-") == a


def _is_pred(term: Term) -> bool:
    """A `#pred` directive: words, made from the model's words and provenance."""
    return (
        isinstance(term, Compound)
        and term.name == "#"
        and isinstance(term.args[0], Compound)
        and term.args[0].name == "pred"
    )


def _guard(literal: Term, a: str) -> bool:
    return (
        isinstance(literal, Compound)
        and literal.name == "reading"
        and len(literal.args) == 2
        and literal.args[1] == Atom(a)
    )


def _junction(op: str, children: list[dict]) -> dict:
    return {"op": op, "formulas": children}


def _is_dual(a: Term, b: Term) -> bool:
    neg_a, inner_a = unsigned(a)
    neg_b, inner_b = unsigned(b)
    return neg_a != neg_b and show(inner_a) == show(inner_b)


def _is_xor_positive(bodies: list[list[Term]]) -> bool:
    n = len(bodies)
    if n < 2 or any(len(body) != n for body in bodies):
        return False
    return all(_is_dual(bodies[i][j], bodies[j][j]) for i in range(n) for j in range(n) if j != i)


def _is_xor_negative(bodies: list[list[Term]]) -> bool:
    if len(bodies) < 2:
        return False
    base = bodies[0]
    n = len(base)
    if n < 2 or len(bodies) != 1 + n * (n - 1) // 2:
        return False
    idx = 1
    for i in range(n):
        for j in range(i + 1, n):
            pair = bodies[idx]
            if len(pair) != 2 or not (_is_dual(pair[0], base[i]) and _is_dual(pair[1], base[j])):
                return False
            idx += 1
    return True


def _breaches(node: dict) -> bool:
    if node["op"] == "breach":
        return True
    return node["op"] == "or" and all(child["op"] == "breach" for child in node["formulas"])


def _has_breach(node: dict) -> bool:
    return node["op"] == "breach" or any(_has_breach(c) for c in node.get("formulas", []))


def _date(term: Term) -> str:
    if not (isinstance(term, Compound) and term.name == "date" and len(term.args) == 3):
        raise ScaspError(term.line, f"expected date(Y, M, D), found {show(term)}")
    year, month, day = (number_of(t) for t in term.args)
    return f"{year:04d}-{month:02d}-{day:02d}"
