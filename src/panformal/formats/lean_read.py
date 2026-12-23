"""Lean 4 reader: a file of data on Panformal.Kernel to the model (DECISIONS D18, D30).

Each definition is checked against the kernel's types, as Lean would check it, and its
value is worked out: structure instances, constructors, lists, options, literals and
names of other definitions. The document's values then become the model. Provenance,
descriptions, jurisdictions and the reading's base IRI are read from the kernel's data
fields; in hand-written files that omit those fields, quotes and notes in comments are
still read. A quote or a doc comment on a part with no place for it, or displaced by data,
and a definition the document does not use, are logged as lost (DECISIONS D21), with their
place in the model where they have one.
"""

import base64
import hashlib
import math
import re
from dataclasses import dataclass, field, replace
from decimal import Decimal

from ..model import VERSION, canonical
from ..report import ImportLog
from .lean_syntax import Comment, Def, LeanError, Module, Node, Type, parse

S, B, N = "String", "Bool", "Nat"
REQUIRED = object()


def _opt(t: Type) -> Type:
    return ("Option", t)


def _list(t: Type) -> Type:
    return ("List", t)


# The kernel's structures: each field's name, type and default (REQUIRED for none).
# tests/test_lean_reader.py checks these against lean/Panformal/Kernel.lean.
STRUCTURES: dict[str, tuple[tuple[str, Type, object], ...]] = {
    "SourceLink": (("source", _opt(S), None), ("ref", _opt(S), None),
                   ("quote", _opt(S), None), ("quotePrefix", _opt(S), None)),
    "Source": (("id", S, REQUIRED), ("title", _opt(S), None), ("version", _opt(S), None),
               ("language", _opt(S), None)),
    "Term": (("id", S, REQUIRED), ("term", S, REQUIRED),
             ("definedBy", _opt("SourceLink"), None), ("source", _opt("SourceLink"), None)),
    "Decimal": (("digits", N, REQUIRED), ("places", N, 0)),
    "Bound": (("value", "Decimal", REQUIRED), ("unit", "TimeUnit", REQUIRED)),
    "Date": (("year", N, REQUIRED), ("month", N, REQUIRED), ("day", N, REQUIRED)),
    "TimeItem": (("kind", "TimeKind", REQUIRED), ("text", S, REQUIRED),
                 ("bound", _opt("Bound"), None), ("boundReason", _opt(S), None),
                 ("comparator", _opt("Comparator"), None), ("runsFrom", _opt(S), None),
                 ("beginnings", _opt("Beginnings"), None),
                 ("convention", _opt("Convention"), None), ("qualifier", _opt(S), None),
                 ("date", _opt("Date"), None), ("source", _opt("SourceLink"), None)),
    "Beginnings": (("pick", "Pick", REQUIRED), ("events", _list(S), REQUIRED)),
    "Relation": (("type", "RelationType", REQUIRED), ("target", S, REQUIRED),
                 ("basis", "Basis", REQUIRED), ("source", _opt("SourceLink"), None)),
    "Presumption": (("kind", "PresumptionKind", REQUIRED), ("burden", _opt("Party"), None),
                    ("source", _opt("SourceLink"), None)),
    "Statement": (("id", S, REQUIRED), ("description", _opt(S), None), ("kind", "Kind", REQUIRED),
                  ("asDrafted", _opt(S), None), ("presumption", _opt("Presumption"), None),
                  ("bearer", _opt("Party"), REQUIRED),
                  ("counterparty", _opt("Party"), None), ("action", S, REQUIRED),
                  ("actionSource", _opt("SourceLink"), None), ("object", _opt(S), None),
                  ("objectSource", _opt("SourceLink"), None), ("scope", _opt("Cond"), None),
                  ("conditions", _opt("Cond"), None),
                  ("conditionsClosed", B, False), ("requirements", _opt("Cond"), None),
                  ("timing", _list("TimeItem"), []), ("relations", _list("Relation"), []),
                  ("source", _opt("SourceLink"), None), ("jurisdiction", _opt(S), None)),
    "Reading": (("id", S, REQUIRED), ("primary", B, REQUIRED), ("question", S, REQUIRED),
                ("answer", S, REQUIRED), ("statement", "Statement", REQUIRED)),
    "Ambiguous": (("id", S, REQUIRED), ("readings", _list("Reading"), REQUIRED),
                  ("source", _opt("SourceLink"), None), ("jurisdiction", _opt(S), None)),
    "Document": (("base", _opt(S), None), ("source", "Source", REQUIRED),
                 ("parties", _list("Party"), []), ("terms", _list("Term"), []),
                 ("norms", _list("Norm"), [])),
}  # fmt: skip


def _enum(words: str) -> dict[str, tuple[Type, ...]]:
    return {word: () for word in words.split()}


# The kernel's inductive types: each constructor's argument types.
INDUCTIVES: dict[str, dict[str, tuple[Type, ...]]] = {
    "Cond": {"fact": (S,), "judgement": (S,), "reference": (S, S), "outcome": (S, S, "Outcome"),
             "sourced": ("SourceLink", "Cond"),
             "and": (_list("Cond"),), "or": (_list("Cond"),), "xor": (_list("Cond"),),
             "not": ("Cond",)},
    "Party": {"mk": (S, S, _opt("Party")), "sourced": ("Party", "SourceLink")},
    "Norm": {"single": ("Statement",), "ambiguous": ("Ambiguous",)},
    "Bool": _enum("true false"),
    "TimeKind": _enum("deadline standard period recurring fromDate until"),
    "TimeUnit": _enum("hour day workingDay week month year"),
    "Comparator": _enum("le lt ge gt"),
    "Convention": _enum("eu1182_71 ukInterpretationAct1978"),
    "Kind": _enum("obligation prohibition permission right constitutive"),
    "RelationType": _enum("overrides reparation"),
    "Basis": _enum("text inferred"),
    "PresumptionKind": _enum("rebuttable conclusive unstated"),
    "Pick": _enum("latest earliest"),
    "Outcome": _enum("performed expired breached"),
}  # fmt: skip

KNOWN_TYPES = frozenset(STRUCTURES) | frozenset(INDUCTIVES) | {S, N}
WRITER_MARK = re.compile(r"Generated by panformal's Lean 4 writer \(output version (\S+)\)\.")
ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*")
IRI = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:\S+")
DESCRIBED = "Description: "
READING_NOTE = re.compile(r"Reading r[0-9]+ of \S+, (the primary|an alternative) reading\.")


@dataclass(frozen=True)
class Obj:
    """A structure instance or a constructor applied to its arguments."""

    type: str
    ctor: str  # "" for a structure
    fields: dict  # a structure's fields by name, or a constructor's arguments by position
    line: int
    comments: tuple[Comment, ...] = ()
    notes: dict = field(default_factory=dict)  # a structure field's comments
    loose: dict = field(default_factory=dict)  # a field's comments its value does not hold


def show(t: Type) -> str:
    if isinstance(t, tuple):
        inner = show(t[1])
        return f"{t[0]} ({inner})" if " " in inner else f"{t[0]} {inner}"
    return t


def _found(node: Node) -> str:
    return {
        "string": "a string",
        "number": "a number",
        "list": "a list",
        "struct": "a structure instance",
        "anon": "⟨…⟩",
        "ctor": f"`.{node.text}`",
        "name": f"`{node.text}`",
    }.get(node.kind, "an application")


class Elaborator:
    """Works out the value of each definition against the kernel's types."""

    def __init__(self, module: Module) -> None:
        self.defs = {d.name: d for d in module.defs}
        self.index = {d.name: i for i, d in enumerate(module.defs)}
        self.values: dict[str, object] = {}
        self.busy: list[str] = []
        self.scope: tuple[str, ...] = ("",)
        self.uses: dict[str, set[str]] = {}  # each definition's names of other definitions

    def value(self, d: Def) -> object:
        if d.name in self.values:
            return self.values[d.name]
        self.busy.append(d.name)
        saved, self.scope = self.scope, d.scope
        try:
            result = self.elab(d.body, d.type)
        finally:
            self.scope = saved
            self.busy.pop()
        if isinstance(result, Obj):
            result = replace(result, comments=d.comments + result.comments)
        self.values[d.name] = result
        return result

    def lookup(self, name: str, line: int) -> Def | None:
        """The definition a name refers to. As in Lean, it must come earlier in the file."""
        for prefix in self.scope:
            found = self.defs.get(f"{prefix}.{name}" if prefix else name)
            if found is not None and self.index[found.name] >= self.index[self.busy[-1]]:
                raise LeanError(line, f"`{name}` is used before it is defined, as Lean forbids")
            if found is not None:
                self.uses.setdefault(self.busy[-1], set()).add(found.name)
                return found
        return None

    def elab(self, node: Node, t: Type) -> object:
        if node.kind == "typed":
            if node.type not in (t, _unwrap(t)):
                raise LeanError(node.line, f"expected {show(t)}, found {show(node.type)}")
            return self.elab(node.items[0], node.type)
        if isinstance(t, tuple):
            return (self.option if t[0] == "Option" else self.list_)(node, t)
        if node.kind == "name" and (d := self.lookup(node.text, node.line)) is not None:
            return self.named(node, d, t)
        if t in STRUCTURES and node.kind in ("struct", "anon"):
            return self.struct(node, t) if node.kind == "struct" else self.anon(node, t)
        if t in INDUCTIVES and node.kind in ("name", "ctor", "app", "anon"):
            return self.inductive(node, t)
        if (t, node.kind) in ((S, "string"), (N, "number")):
            return node.text if t == S else int(node.text)
        if t == "Decimal" and node.kind == "number":
            return Obj("Decimal", "", {"digits": int(node.text), "places": 0}, node.line)
        if node.kind == "name":
            raise LeanError(node.line, f"`{node.text}` is not defined in this file")
        raise LeanError(node.line, f"expected {show(t)}, found {_found(node)}")

    def named(self, node: Node, d: Def, t: Type) -> object:
        if d.type == t:
            return self.value(d)
        if isinstance(t, tuple) and t[0] == "Option" and d.type == t[1]:
            return self.value(d)  # Lean's coercion from a value to `some` of it
        raise LeanError(node.line, f"`{node.text}` is a {show(d.type)}, not a {show(t)}")

    def option(self, node: Node, t: Type) -> object:
        head, args = _head(node)
        ctor = _ctor_name(head, "Option")
        if ctor == "none" and not args:
            return None
        if ctor == "some" and len(args) == 1:
            return self.elab(args[0], t[1])
        if ctor in ("none", "some"):
            raise LeanError(node.line, f"`{ctor}` takes {0 if ctor == 'none' else 1} argument")
        if node.kind == "name" and (d := self.lookup(node.text, node.line)) is not None:
            return self.named(node, d, t)
        if node.kind in ("name", "string", "typed") or (node.kind, head.kind) == ("app", "name"):
            return self.elab(node, t[1])  # Lean's coercion from a value to `some` of it
        message = f"Lean does not coerce {_found(head)} to {show(t)}; write `some (…)`"
        raise LeanError(node.line, message)

    def list_(self, node: Node, t: Type) -> list:
        if node.kind == "list":
            return [self.elab(item, t[1]) for item in node.items]
        if node.kind == "name" and (d := self.lookup(node.text, node.line)) is not None:
            return self.named(node, d, t)  # type: ignore[return-value]
        raise LeanError(node.line, f"expected {show(t)}, found {_found(node)}")

    def struct(self, node: Node, t: str) -> Obj:
        fields: dict = {}
        notes: dict = {}
        loose: dict = {}
        if node.base:
            base = self.lookup(node.base, node.line)
            if base is None or base.type != t:
                raise LeanError(node.line, f"`{node.base}` is not a {t} defined in this file")
            based = self.value(base)
            assert isinstance(based, Obj)
            fields, notes = dict(based.fields), dict(based.notes)
        known = {name: ft for name, ft, _ in STRUCTURES[t]}
        given: set[str] = set()
        for f in node.fields:
            if f.name not in known:
                raise LeanError(f.line, f"{t} has no field `{f.name}`")
            if f.name in given:
                raise LeanError(f.line, f"the field `{f.name}` is given twice")
            given.add(f.name)
            fields[f.name] = value = self.elab(f.value, known[f.name])
            notes[f.name] = f.comments + f.value.comments
            held = value.comments if isinstance(value, Obj) and f.value.kind != "name" else ()
            loose[f.name] = tuple(c for c in notes[f.name] if c not in held)
        fields = self.defaults(t, fields, node.line)
        return Obj(t, "", fields, node.line, node.comments, notes, loose)

    def defaults(self, t: str, fields: dict, line: int) -> dict:
        out = {}
        for name, _, default in STRUCTURES[t]:
            if name in fields:
                out[name] = fields[name]
            elif default is REQUIRED:
                raise LeanError(line, f"{t} needs the field `{name}`")
            else:
                out[name] = list(default) if isinstance(default, list) else default
        return out

    def anon(self, node: Node, t: str) -> Obj:
        names = [(name, ft) for name, ft, _ in STRUCTURES[t]]
        if len(node.items) != len(names):
            raise LeanError(node.line, f"⟨…⟩ for a {t} needs {len(names)} values")
        fields = {
            name: self.elab(item, ft) for (name, ft), item in zip(names, node.items, strict=True)
        }
        return Obj(t, "", fields, node.line, node.comments)

    def inductive(self, node: Node, t: str) -> object:
        ctors = INDUCTIVES[t]
        if node.kind == "anon" and len(ctors) == 1:
            ctor, args = next(iter(ctors)), node.items
        else:
            head, args = _head(node)
            ctor = _ctor_name(head, t)
            if ctor not in ctors and head.kind == "name":
                message = f"`{head.text}` is neither defined in this file nor a {t}"
                raise LeanError(node.line, message)
            if ctor not in ctors:
                raise LeanError(node.line, f"expected {t}, found {_found(head)}")
        types = ctors[ctor]
        if len(args) != len(types):
            raise LeanError(node.line, f"`.{ctor}` takes {len(types)} argument(s), not {len(args)}")
        if t == B:
            return ctor == "true"
        values = {
            k: self.elab(arg, at) for k, (arg, at) in enumerate(zip(args, types, strict=True))
        }
        return Obj(t, ctor, values, node.line, node.comments)


def _unwrap(t: Type) -> Type:
    return t[1] if isinstance(t, tuple) and t[0] == "Option" else t


def _head(node: Node) -> tuple[Node, tuple[Node, ...]]:
    if node.kind == "app":
        return node.items[0], node.items[1:]
    return node, ()


def _ctor_name(head: Node, t: str) -> str:
    """The constructor a head names: `.c`, `T.c`, `Panformal.T.c`, or a bare `some`,
    `none`, `true` or `false`. Empty when it names no constructor of `t`."""
    if head.kind == "ctor":
        return head.text
    if head.kind != "name":
        return ""
    if head.text in ("some", "none", "true", "false"):
        return head.text
    prefix, _, ctor = head.text.removeprefix("Panformal.").rpartition(".")
    return ctor if prefix == t else ""


# --- provenance comments ----------------------------------------------------------------


@dataclass
class Notes:
    """Reads source links from comments: any comment in the writer's form in a file the
    writer made, only quotes (`… : "…"`) in a file a person wrote."""

    source: str
    generated: bool

    def link(self, text: str, line: int, keyword: bool = False) -> dict | None:
        text = text.strip()
        if text.startswith('"') and text.endswith('"') and len(text) > 1:
            head, quote = "", text[1:-1]
        elif match := re.fullmatch(r'(.*?): "(.*)"', text, re.S):
            head, quote = match.group(1), match.group(2)
        elif self.generated or keyword:
            head, quote = text, None
        else:
            return None
        link = self.head(head)
        if quote is not None:
            if not quote:
                raise LeanError(line, "a quote in a comment is empty")
            link["quote"] = quote
        return link

    def head(self, head: str) -> dict:
        if not head:
            return {"system_source": self.source}
        ref_id, _, last = head.rpartition(", ")
        if IRI.fullmatch(last):
            return {"system_source": last, **({"ref_id": ref_id} if ref_id else {})}
        return {"system_source": self.source, "ref_id": head}

    def one(self, comments: tuple[Comment, ...]) -> dict | None:
        """The source link in the block comments before a part, if there is one."""
        links = [
            (link, c.line)
            for c in comments
            if c.kind != "module" and (link := self.link(c.text, c.line)) is not None
        ]
        if len(links) > 1:
            raise LeanError(links[1][1], "a part has more than one source comment")
        return links[0][0] if links else None

    def paragraphs(self, comments: tuple[Comment, ...]) -> list[tuple[str, int]]:
        return [
            (p.strip(), c.line)
            for c in comments
            if c.kind in ("doc", "block")
            for p in c.text.split("\n\n")
            if p.strip()
        ]


def digest(text: str) -> str:
    """A named-information URI (RFC 6920) of the text, for a file that names no source."""
    raw = hashlib.sha256(text.encode("utf-8")).digest()
    return "ni:///sha-256;" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


# --- the model ---------------------------------------------------------------------------

_KINDS = {"obligation", "prohibition", "permission", "right"}
_COMPARATORS = {"le": "<=", "lt": "<", "ge": ">=", "gt": ">"}
_CONVENTIONS = {"eu1182_71": "eu-1182-71", "ukInterpretationAct1978": "uk-interpretation-act-1978"}
_SNAKE = {"fromDate": "from_date", "workingDay": "working_day"}
_ATOMS = {"fact": "fact", "judgement": "judgement", "reference": "holds", "outcome": "holds"}
# A Statement field's construct and place, for comments on it that nothing reads.
_FIELD_PLACES = {
    "description": ("description", ".description"),
    "asDrafted": ("paraphrase", ".paraphrase"),
    "presumption": ("presumption", ".presumption"),
    "counterparty": ("auxiliary_party", ".auxiliary_party"),
    "actionSource": ("association", ".action.source"),
    "objectSource": ("association", ".object.source"),
    "scope": ("rule.scope", ".scope"),
    "conditions": ("rule.if", ".if"),
    "conditionsClosed": ("rule.closed", ".closed"),
    "requirements": ("requirements", ".requirements"),
    "source": ("association", ".source"),
    "jurisdiction": ("jurisdiction", ".jurisdiction"),
}
_UNREAD = {
    "Lean comment": "a quote or source on a part of the model that holds none; not carried",
    "Lean doc comment": "prose on a part of the model that has no description; not carried",
}
Model = tuple[str, str] | None


def _check_id(value: str, line: int, what: str) -> str:
    if not ID.fullmatch(value):
        raise LeanError(line, f"{what} {value!r} is not a model key ([A-Za-z][A-Za-z0-9_.-]*)")
    return value


class Builder:
    """Turns the kernel values of one document into the model."""

    def __init__(self, notes: Notes) -> None:
        self.notes = notes
        self.roles: dict[str, dict] = {}
        self.role_index: dict[str, int] = {}
        self.seen_parties: dict[int, str] = {}
        self.keys: dict[str, int] = {}
        self.term_keys: set[str] = set()
        self.targets: list[tuple[str, int]] = []
        self.unread_at: dict[tuple[int, str], tuple[str, Model]] = {}

    def _record_unread(self, line: int, construct: str, detail: str, model: Model) -> None:
        self.unread_at.setdefault((line, construct), (detail, model))

    def unread_loose(self, obj: Obj, model: Model) -> None:
        for comments in obj.loose.values():
            self.unread(comments, model, linked=False)

    def unread(
        self, comments: tuple[Comment, ...], model: Model, keep: tuple = (), linked: bool = True
    ) -> None:
        """Note what nothing reads in a part's comments: a quote where the model holds no
        source, or a doc comment's prose where it holds no description. A person's other
        prose is words for people, as D21 says, and is not noted. `linked`: a comment
        that is one source link is read by the part; `keep`: paragraphs read elsewhere."""
        for c in comments:
            if c.kind == "module" or (linked and self.notes.link(c.text, c.line) is not None):
                continue
            for paragraph in (p.strip() for p in c.text.split("\n\n")):
                if not paragraph or (keep and paragraph.startswith(keep)):
                    continue
                if self.notes.link(paragraph, c.line) is not None:
                    self._record_unread(c.line, "Lean comment", _UNREAD["Lean comment"], model)
                elif c.kind == "doc":
                    self._record_unread(
                        c.line, "Lean doc comment", _UNREAD["Lean doc comment"], model
                    )

    def source_link(self, obj: Obj, where: Model) -> dict:
        f = obj.fields
        self.unread(obj.comments, where, linked=False)
        self.unread_loose(obj, where)
        src = f["source"]
        if src is not None and not src:
            raise LeanError(obj.line, "a SourceLink source cannot be empty")
        out: dict = {"system_source": self.notes.source if src is None else src}
        if f["ref"] is not None:
            out["ref_id"] = f["ref"]
        if f["quote"] is not None:
            if not f["quote"]:
                raise LeanError(obj.line, "a SourceLink quote cannot be empty")
            out["quote"] = f["quote"]
        if f["quotePrefix"] is not None:
            if not f["quotePrefix"]:
                raise LeanError(obj.line, "a SourceLink quotePrefix cannot be empty")
            if "quote" not in out:
                raise LeanError(obj.line, "a SourceLink quotePrefix needs a quote")
            out["prefix"] = f["quotePrefix"]
        return out

    @staticmethod
    def _unwrap_party(party: Obj) -> tuple[Obj, Obj | None, tuple[Comment, ...]]:
        if party.ctor == "sourced":
            inner, src_obj = party.fields[0], party.fields[1]
            if inner.ctor == "sourced":
                raise LeanError(party.line, "a Party cannot be wrapped in `.sourced` twice")
            return inner, src_obj, party.comments + inner.comments
        return party, None, party.comments

    def role(self, party: Obj) -> str:
        if id(party) in self.seen_parties:
            return self.seen_parties[id(party)]
        chain: list[tuple[Obj, Obj, Obj | None, tuple[Comment, ...]]] = []
        current: Obj | None = party
        parent_key: str | None = None
        while current is not None:
            if id(current) in self.seen_parties:
                parent_key = self.seen_parties[id(current)]
                break
            inner, src_obj, comments = self._unwrap_party(current)
            chain.append((current, inner, src_obj, comments))
            current = inner.fields[2]
        # Reserve keys in top-down order so roles keep the order they are listed in.
        for _, inner, _, _ in chain:
            key = _check_id(inner.fields[0], inner.line, "the party id")
            if key not in self.role_index:
                self.role_index[key] = len(self.roles)
                self.roles[key] = {}
        for node, inner, src_obj, comments in reversed(chain):
            key = inner.fields[0]
            where = f"roles[{self.role_index[key]}]"
            role: dict = {"key": key, "label": inner.fields[1], "sub_class_of": parent_key}
            if src_obj is not None:
                role["source"] = self.source_link(src_obj, ("role.source", f"{where}.source"))
                self.unread(comments, ("role", where), (), linked=False)
            else:
                self.unread(comments, ("role", where), ("Defined in ",), linked=False)
                if link := self.defined_in(comments, "Defined in "):
                    role["source"] = link
            known = self.roles[key]
            if not known:
                known.update(role)
            elif known != role:
                raise LeanError(node.line, f"two different parties have the id {key!r}")
            self.seen_parties[id(node)] = key
            parent_key = key
        assert parent_key is not None
        return parent_key

    def defined_in(self, comments: tuple[Comment, ...], keyword: str) -> dict | None:
        found = [
            (self.notes.link(p.removeprefix(keyword), line, keyword=True), line)
            for p, line in self.notes.paragraphs(comments)
            if p.startswith(keyword)
        ]
        if len(found) > 1:
            raise LeanError(found[1][1], f"more than one `{keyword.strip()}` paragraph")
        return found[0][0] if found else None

    def term(self, term: Obj) -> dict:
        where = f"terms[{len(self.term_keys)}]"
        f = term.fields
        out = {"key": _check_id(f["id"], term.line, "the term id")}
        if out["key"] in self.term_keys:
            raise LeanError(term.line, f"two terms have the id {out['key']!r}")
        self.term_keys.add(out["key"])
        out["label"] = f["term"]
        keep: list[str] = []
        if f["definedBy"] is not None:
            out["is_defined_by"] = self.source_link(
                f["definedBy"], ("term.defined_by", f"{where}.is_defined_by")
            )
        else:
            keep.append("Defined in ")
            if link := self.defined_in(term.comments, "Defined in "):
                out["is_defined_by"] = link
        if f["source"] is not None:
            out["source"] = self.source_link(f["source"], ("association", f"{where}.source"))
        else:
            keep.append("Used in ")
            if link := self.defined_in(term.comments, "Used in "):
                out["source"] = link
        self.unread(term.comments, ("term", where), tuple(keep), linked=False)
        self.unread_loose(term, ("term", where))
        return out

    def statement_notes(
        self,
        obj: Obj,
        where: str,
        describe: bool = False,
        *,
        has_source: bool = False,
        has_jurisdiction: bool = False,
        has_description: bool = False,
    ) -> dict:
        out: dict = {}
        links, described = [], []
        paragraphs = self.notes.paragraphs(obj.comments)
        if self.notes.generated and not has_description:
            start = next((i for i, p in enumerate(paragraphs) if p[0].startswith(DESCRIBED)), None)
            if start is not None:
                described = paragraphs[start:]
                described[0] = (described[0][0].removeprefix(DESCRIBED), described[0][1])
                paragraphs = paragraphs[:start]
        for text, line in paragraphs:
            if match := re.fullmatch(r"Jurisdiction: (.+)", text, re.S):
                if has_jurisdiction:
                    self._record_unread(
                        line,
                        "Lean comment",
                        "jurisdiction in a comment ignored because `jurisdiction` is set as data",
                        ("jurisdiction", f"{where}.jurisdiction"),
                    )
                elif "jurisdiction" in out:
                    raise LeanError(line, "a statement has more than one jurisdiction paragraph")
                else:
                    out["jurisdiction"] = match.group(1)
            elif not READING_NOTE.fullmatch(text):
                link = self.notes.link(text, line)
                if link is not None:
                    if has_source:
                        self._record_unread(
                            line,
                            "Lean comment",
                            "source in a comment ignored because `source` is set as data",
                            ("association", f"{where}.source"),
                        )
                    else:
                        links.append((link, line))
                elif self._in_doc(obj, line):  # a person's prose about the statement
                    described.append((text, line))
        if describe and not has_description and described:
            out["description"] = "\n\n".join(text for text, _ in described)
        elif described:
            if describe:
                detail = "doc comment prose ignored because `description` is set as data"
                model = ("description", f"{where}.description")
            else:
                detail = _UNREAD["Lean doc comment"]
                model = ("alternatives", where)
            for _, line in described:
                self._record_unread(line, "Lean doc comment", detail, model)
        if len(links) > 1:
            raise LeanError(links[1][1], "a statement has more than one source paragraph")
        if not has_source:
            out["source"] = links[0][0] if links else {"system_source": self.notes.source}
        return out

    @staticmethod
    def _in_doc(obj: Obj, line: int) -> bool:
        return any(c.kind == "doc" and c.line == line for c in obj.comments)

    def claim(self, key: str, line: int) -> None:
        if key in self.keys:
            raise LeanError(line, f"the statement id {key!r} is used twice")
        self.keys[key] = line

    def statement(self, obj: Obj, where: str) -> dict:
        f = obj.fields
        key = _check_id(f["id"], obj.line, "the statement id")
        self.claim(key, obj.line)
        out: dict = {"key": key, "modality": f["kind"].ctor if f["kind"].ctor in _KINDS else None}
        if f["description"] is not None:
            if not f["description"]:
                raise LeanError(obj.line, "a Statement description cannot be empty")
            out["description"] = f["description"]
        out["paraphrase"] = f["asDrafted"]
        if f["presumption"] is not None:
            out["presumption"] = self.presumption(f["presumption"], f"{where}.presumption")
        out["bearer"] = None if f["bearer"] is None else self.role(f["bearer"])
        if f["counterparty"] is not None:
            out["auxiliary_party"] = self.role(f["counterparty"])
        if f["actionSource"] is not None:
            action_link = self.source_link(
                f["actionSource"], ("association", f"{where}.action.source")
            )
            out["action"] = {"text": f["action"], "source": action_link}
            self.unread(
                obj.notes.get("action", ()), ("action", f"{where}.action.text"), linked=False
            )
        else:
            out["action"] = self.text(
                f["action"], obj.notes.get("action", ()), ("action", f"{where}.action.text")
            )
        if f["object"] is None:
            if f["objectSource"] is not None:
                raise LeanError(obj.line, "objectSource needs object")
        elif f["objectSource"] is not None:
            obj_link = self.source_link(
                f["objectSource"], ("association", f"{where}.object.source")
            )
            out["object"] = {"text": f["object"], "source": obj_link}
            self.unread(obj.notes.get("object", ()), ("object", f"{where}.object"), linked=False)
        else:
            out["object"] = self.text(
                f["object"], obj.notes.get("object", ()), ("object", f"{where}.object")
            )
        out["if"] = None
        for name, (construct, place) in _FIELD_PLACES.items():
            if name in ("scope", "conditions", "requirements") and f[name] is not None:
                out[place[1:]] = self.formula(f[name], where + place, construct)
        out["closed"] = f["conditionsClosed"]
        if out["closed"] and out["if"] is None:
            raise LeanError(obj.line, "conditionsClosed := true needs conditions")
        out["times"] = [self.time(t, f"{where}.times[{j}]") for j, t in enumerate(f["timing"])]
        out["relations"] = [
            self.relation(r, f"{where}.relations[{j}]") for j, r in enumerate(f["relations"])
        ]
        if f["source"] is not None:
            out["source"] = self.source_link(f["source"], ("association", f"{where}.source"))
        if f["jurisdiction"] is not None:
            if not f["jurisdiction"]:
                raise LeanError(obj.line, "a Statement jurisdiction cannot be empty")
            out["jurisdiction"] = f["jurisdiction"]
        self.loose_fields(obj, out, where)
        notes = self.statement_notes(
            obj,
            where,
            describe=True,
            has_source=f["source"] is not None,
            has_jurisdiction=f["jurisdiction"] is not None,
            has_description=f["description"] is not None,
        )
        return out | notes

    def presumption(self, obj: Obj, where: str) -> dict:
        self.unread(obj.comments, ("presumption", where), linked=False)
        self.unread_loose(obj, ("presumption", where))
        out = {"kind": obj.fields["kind"].ctor}
        if obj.fields["burden"] is not None:
            out["burden"] = self.role(obj.fields["burden"])
        if obj.fields["source"] is not None:
            out["source"] = self.source_link(
                obj.fields["source"], ("association", f"{where}.source")
            )
        return out

    def loose_fields(self, obj: Obj, out: dict, where: str) -> None:
        """Comments before a Statement's field that its value does not hold."""
        bearer = "bearer" if out["bearer"] is not None else "no_bearer"
        places = {**_FIELD_PLACES, "bearer": (bearer, ".bearer")}
        modality = (out["modality"] or "constitutive_statement", f"{where}.modality")
        for name, comments in obj.loose.items():
            if name in ("action", "object"):
                continue
            construct, place = places.get(name, (None, ""))
            model = (construct, where + place) if construct else modality
            self.unread(comments, None if name in ("timing", "relations") else model, linked=False)

    def text(self, value: str, comments: tuple[Comment, ...], model: Model) -> dict:
        link = self.notes.one(comments)
        self.unread(comments, model)
        return {"text": value} if link is None else {"text": value, "source": link}

    def atom(self, node: Obj) -> dict:
        """A condition atom without its source."""
        out = {"op": "atom", "kind": _ATOMS[node.ctor], "rel": node.fields[0]}
        if node.ctor in ("reference", "outcome"):
            out["target"] = node.fields[1]
            self.targets.append((node.fields[1], node.line))
        if node.ctor == "outcome":
            out["outcome"] = node.fields[2].ctor
        return out

    def formula(self, node: Obj, where: str, tree: str) -> dict:
        if node.ctor == "sourced":
            src_obj, inner = node.fields[0], node.fields[1]
            if inner.ctor not in _ATOMS:
                raise LeanError(
                    node.line,
                    "`.sourced` wraps a condition atom (`.fact`, `.judgement`, `.reference` or "
                    "`.outcome`)",
                )
            out = self.atom(inner)
            out["source"] = self.source_link(src_obj, ("association", f"{where}.source"))
            self.unread(node.comments + inner.comments, (out["kind"], where), linked=False)
            return out
        args = node.fields
        if node.ctor in _ATOMS:
            out = self.atom(node)
            link = self.notes.one(node.comments)
            self.unread(node.comments, (out["kind"], where))
            return out if link is None else out | {"source": link}
        children = [args[0]] if node.ctor == "not" else args[0]
        if not children:
            raise LeanError(node.line, f"an empty `.{node.ctor} []` has no model form")
        op = "neg" if node.ctor == "not" else node.ctor
        self.unread(node.comments, ("neg" if op == "neg" else tree, where), linked=False)
        formulas = [
            self.formula(child, f"{where}.formulas[{k}]", tree) for k, child in enumerate(children)
        ]
        return {"op": op, "formulas": formulas}

    def time(self, item: Obj, where: str) -> dict:
        f = item.fields
        out: dict = {"kind": _SNAKE.get(f["kind"].ctor, f["kind"].ctor), "paraphrase": f["text"]}
        if f["bound"] is None and f["boundReason"] is None:
            raise LeanError(item.line, "a time item with no bound needs a boundReason")
        if f["bound"] is not None and f["boundReason"] is not None:
            raise LeanError(item.line, "a time item has a bound or a boundReason, not both")
        out["duration"] = None if f["bound"] is None else _duration(f["bound"])
        out["comment"] = f["boundReason"]
        out["comparator"] = f["comparator"] and _COMPARATORS[f["comparator"].ctor]
        out["has_beginning"] = f["runsFrom"]
        if f["beginnings"] is not None:
            events = f["beginnings"].fields
            out["beginnings"] = {"op": events["pick"].ctor, "events": events["events"]}
        out["conforms_to"] = f["convention"] and _CONVENTIONS[f["convention"].ctor]
        out["qualifier"] = f["qualifier"]
        if f["date"] is not None:
            d = f["date"].fields
            out["date"] = f"{d['year']:04d}-{d['month']:02d}-{d['day']:02d}"
        self.unread_loose(item, (f"time.{out['kind']}", where))
        if f["source"] is not None:
            out["source"] = self.source_link(f["source"], ("association", f"{where}.source"))
            self.unread(item.comments, (f"time.{out['kind']}", where), linked=False)
            return out
        link = self.notes.one(item.comments)
        self.unread(item.comments, (f"time.{out['kind']}", where))
        return out if link is None else out | {"source": link}

    def relation(self, item: Obj, where: str) -> dict:
        f = item.fields
        out = {"type": "override" if f["type"].ctor == "overrides" else "reparation"}
        out |= {"target": f["target"], "inferred": f["basis"].ctor == "inferred"}
        self.targets.append((f["target"], item.line))
        self.unread_loose(item, (out["type"], where))
        if f["source"] is not None:
            out["source"] = self.source_link(f["source"], ("association", f"{where}.source"))
            self.unread(item.comments, (out["type"], where), linked=False)
        else:
            if link := self.notes.one(item.comments):
                out["source"] = link
            self.unread(item.comments, (out["type"], where))
        if not out["inferred"] and "quote" not in out.get("source", {}):
            message = "basis := .text needs a quote in `source` (or a comment); or use .inferred"
            raise LeanError(item.line, message)
        return out

    def ambiguous(self, obj: Obj, where: str) -> dict:
        f = obj.fields
        key = _check_id(f["id"], obj.line, "the statement id")
        self.claim(key, obj.line)
        readings = f["readings"]
        if len(readings) < 2:
            raise LeanError(obj.line, "an Ambiguous needs at least two readings")
        questions = {r.fields["question"] for r in readings}
        if len(questions) > 1:
            raise LeanError(obj.line, "the readings of one Ambiguous must share their question")
        alternatives = []
        for k, reading in enumerate(readings, 1):
            if reading.fields["id"] != f"r{k}":
                message = f'reading {k} must have the id "r{k}": the model numbers readings'
                raise LeanError(reading.line, message)
            alternatives.append(self.alternative(reading, f"{where}.alternatives[{k - 1}]"))
        self.unread_loose(obj, ("alternatives", where))
        out: dict = {"key": key, "question": questions.pop(), "alternatives": alternatives}
        if f["source"] is not None:
            out["source"] = self.source_link(f["source"], ("association", f"{where}.source"))
        if f["jurisdiction"] is not None:
            if not f["jurisdiction"]:
                raise LeanError(obj.line, "an Ambiguous jurisdiction cannot be empty")
            out["jurisdiction"] = f["jurisdiction"]
        notes = self.statement_notes(
            obj,
            where,
            has_source=f["source"] is not None,
            has_jurisdiction=f["jurisdiction"] is not None,
        )
        return out | notes

    def alternative(self, reading: Obj, where: str) -> dict:
        f = reading.fields
        self.unread(reading.comments, ("alternatives", where), linked=False)
        self.unread_loose(reading, ("alternatives", where))
        statement = self.statement(f["statement"], f"{where}.statement")
        return {"primary": f["primary"], "answer": f["answer"], "statement": statement}


def _duration(bound: Obj) -> dict:
    value = bound.fields["value"].fields
    digits, places = value["digits"], value["places"]
    if places == 0:
        number: int | float = digits
    else:
        exact = Decimal(digits).scaleb(-places)
        as_float = float(exact)
        if not math.isfinite(as_float) or Decimal(repr(as_float)) != exact:
            raise LeanError(
                bound.line,
                f"decimal {exact} cannot be represented without loss as a JSON number",
            )
        number = int(exact) if exact == exact.to_integral_value() else as_float
    unit = bound.fields["unit"].ctor
    return {"numeric_duration": number, "unit_type": _SNAKE.get(unit, unit)}


# --- the file ----------------------------------------------------------------------------


@dataclass
class _Contents:
    source: Obj | None
    parties: list
    terms: list
    norms: list  # (kind, Obj) with kind "single" or "ambiguous"
    document: Obj | None = None


class Reader:
    def __init__(self, text: str) -> None:
        self.text = text
        self.module = parse(text)
        self.elaborator = Elaborator(self.module)

    def check_imports(self) -> None:
        if not self.module.imports:
            raise LeanError(1, "a file on the kernel starts with `import Panformal.Kernel`")
        for name, line in self.module.imports:
            if name not in ("Panformal.Kernel", "Panformal"):
                raise LeanError(line, f"`import {name}`: only Panformal.Kernel is read")

    def generated(self) -> bool:
        for comment in self.module.comments:
            if comment.kind == "module" and (mark := WRITER_MARK.search(comment.text)):
                from .lean import OUTPUT_VERSION

                if mark.group(1) != OUTPUT_VERSION:
                    message = (
                        f"written by output version {mark.group(1)} of panformal's Lean "
                        f"writer; this reader reads version {OUTPUT_VERSION}. Delete that "
                        "line to read the file as one a person wrote"
                    )
                    raise LeanError(comment.line, message)
                return True
        return False

    def values(self) -> dict[str, tuple[Def, object]]:
        out = {}
        for d in self.module.defs:
            if _unwrap_all(d.type) not in KNOWN_TYPES:
                message = f"a definition of type {show(d.type)} is not data the reader reads"
                raise LeanError(d.line, message)
            out[d.name] = (d, self.elaborator.value(d))
        return out

    def unreached(self) -> list[Def]:
        """The definitions nothing the document holds uses. With a Document, that is
        everything the Document does not reach; with none, everything no Statement,
        Ambiguous, Party, Term or Source reaches."""
        defs = self.module.defs
        roots = [d.name for d in defs if d.type == "Document"] or [
            d.name for d in defs if d.type in ("Statement", "Ambiguous", "Party", "Term", "Source")
        ]
        seen: set[str] = set()
        while roots:
            name = roots.pop()
            if name not in seen:
                seen.add(name)
                roots += self.elaborator.uses.get(name, ())
        return [d for d in defs if d.name not in seen]

    def contents(self, values: dict[str, tuple[Def, object]]) -> _Contents:
        documents = [(d, v) for d, v in values.values() if d.type == "Document"]
        if len(documents) > 1:
            raise LeanError(documents[1][0].line, "a file holds one Document")
        if documents:
            doc = documents[0][1]
            assert isinstance(doc, Obj)
            f = doc.fields
            norms = [(n.ctor, n.fields[0]) for n in f["norms"]]
            return _Contents(f["source"], f["parties"], f["terms"], norms, doc)
        sources = [(d, v) for d, v in values.values() if d.type == "Source"]
        if len(sources) > 1:
            raise LeanError(sources[1][0].line, "with no Document, a file holds one Source")
        kinds = {"Statement": "single", "Ambiguous": "ambiguous"}
        norms = [(kinds[d.type], v) for d, v in values.values() if d.type in kinds]
        parties = [v for d, v in values.values() if d.type == "Party"]
        terms = [v for d, v in values.values() if d.type == "Term"]
        return _Contents(sources[0][1] if sources else None, parties, terms, norms)


def _unwrap_all(t: Type) -> Type:
    while isinstance(t, tuple):
        t = t[1]
    return t


def _primary_source(source: Obj | None, text: str) -> dict:
    if source is None:
        return {"same_as": digest(text)}
    f = source.fields
    if ":" not in f["id"]:
        raise LeanError(source.line, f"the Source id {f['id']!r} is not an absolute IRI")
    if f["version"] is not None and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", f["version"]):
        raise LeanError(source.line, "a Source version is a date, YYYY-MM-DD")
    out = {"same_as": f["id"], "title": f["title"], "version_date": f["version"]}
    return out | {"language": f["language"]}


def _statements(builder: Builder, norms: list, *, has_document: bool) -> list[dict]:
    ambiguous = [obj for kind, obj in norms if kind == "ambiguous"]
    readings = {id(r.fields["statement"]) for a in ambiguous for r in a.fields["readings"]}
    out = []
    for kind, obj in norms:
        if not has_document and kind == "single" and id(obj) in readings:
            continue  # with no Document, a reading's statement is not a norm of its own
        where = f"statements[{len(out)}]"
        read = builder.statement if kind == "single" else builder.ambiguous
        out.append(read(obj, where))
    for target, line in builder.targets:
        if ":" not in target and target not in builder.keys:
            raise LeanError(line, f"{target!r} is not a statement id in this file nor a URI")
    return out


def _party_key(value: Obj) -> str:
    while value.ctor == "sourced":
        value = value.fields[0]
    return value.fields[0]


def _unlisted(values: dict[str, tuple[Def, object]], builder: Builder) -> None:
    """With a Document, every statement, party and term defined must be in it."""
    for d, value in values.values():
        if not isinstance(value, Obj):
            continue
        listed = {"Party": builder.roles, "Term": builder.term_keys}.get(d.type, builder.keys)
        key = _party_key(value) if d.type == "Party" else value.fields.get("id")
        if d.type in ("Statement", "Ambiguous", "Party", "Term") and key not in listed:
            raise LeanError(d.line, f"`{d.name}` is defined but is not in the Document")


def read(text: str, log: ImportLog | None = None) -> dict:
    """The model of a Lean file of data on Panformal.Kernel; LeanError if it is outside
    the subset this reader reads."""
    log = log if log is not None else ImportLog("lean", strict=True)
    reader = Reader(text)
    reader.check_imports()
    for command, line in reader.module.skipped:
        log.lose(
            f"Lean {command}",
            f"line {line}",
            "a proof or a check, not data: the model holds the rules only (DECISIONS D21)",
        )
    generated = reader.generated()
    values = reader.values()
    contents = reader.contents(values)
    primary = _primary_source(contents.source, text)
    builder = Builder(Notes(primary["same_as"], generated))
    for party in contents.parties:
        builder.role(party)
    terms = [builder.term(t) for t in contents.terms]
    statements = _statements(builder, contents.norms, has_document=contents.document is not None)
    if any(d.type == "Document" for d in reader.module.defs):
        _unlisted(values, builder)
    for part in (contents.source, contents.document):
        if part is not None:
            builder.unread(part.comments, None, linked=False)
            builder.unread_loose(part, None)
    _log_unread(log, builder, reader.unreached())
    doc: dict = {"profile_version": VERSION}
    if contents.document is not None and contents.document.fields["base"] is not None:
        base = contents.document.fields["base"]
        if not base:
            raise LeanError(contents.document.line, "a Document base cannot be empty")
        doc["base"] = base
    doc["primary_source"] = primary
    doc |= {"roles": list(builder.roles.values()), "terms": terms, "statements": statements}
    return canonical(doc)


def _log_unread(log: ImportLog, builder: Builder, unreached: list[Def]) -> None:
    """What the reader read past, in line order, once the document is read (so a
    refusal comes first)."""
    found = [(line, c, detail, model) for (line, c), (detail, model) in builder.unread_at.items()]
    found += [
        (d.line, "Lean def", f"`{d.name}` is defined but the document does not use it", None)
        for d in unreached
    ]
    for line, construct, detail, model in sorted(found, key=lambda x: (x[0], x[1])):
        log.lose(construct, f"line {line}", detail, model)
