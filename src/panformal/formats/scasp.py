"""s(CASP): the reading as an executable answer set program with explanations.

One program per model document, for the `scasp` pack of SWI-Prolog (see DECISIONS D11
and D24). Every condition atom is an input. A person supplies it as a finding,
`finding(judgement(x)).` or `finding(-judgement(x)).`, or leaves it unknown. Nothing
defaults an input. Findings that contradict each other are not used, and
`conflicting_input/1` names them. With `choose(abduction).` the solver may assume the
inputs a conclusion needs; such an answer holds `hypothetical` and lists what it
assumed, and `findings_only` excludes it. A statement's `applies` holds when its scope
(`in_scope`, if it has one) and its conditions are told true; closed conditions also
derive `-applies` when they are told false and the scope true. An overridden statement
applies only when each exception to it is told not to apply (`-ab(...)`), and a
reparation applies on a breach. A reading of an ambiguous statement is used only when it
is chosen, and at most one is. `#pred` gives each literal in the words of the reading,
and source links go in comments.

The four Belnap values are read off two queries: `applies(s)` proved and `-applies(s)`
not is true, the reverse is false, and neither proved is neither. `both` has no value
of its own: a conflict between findings is reported by `conflicting_input/1`, and one
between overrides in a cycle by `conflict/2` (see docs/SEMANTICS.md).

The reader is in scasp_read (D17), imported when first used.
"""

import re
import unicodedata
from collections import deque
from dataclasses import dataclass, field

from .. import _native
from ..model import cycles
from ..report import ImportLog
from . import Format, Support, Written

OUTPUT_VERSION = "7"
SCASP_VERSION = "2.0.2"

_BREACHABLE = ("obligation", "prohibition", "right")
_DEONTIC = {"obligation": "must", "prohibition": "must_not", "permission": "may"}
_DEONTIC["right"] = "entitled"
_MODAL_WORDS = {
    "obligation": "is obliged to",
    "prohibition": "is forbidden to",
    "permission": "is permitted to",
    "right": "is entitled to",
}
_NO_BEARER = "unstated"

# Lexical helpers: every piece of model text reaches the program through one of these.


def _invisible(ch: str) -> bool:
    """Control and format characters, and every space other than the plain one."""
    return ch != " " and unicodedata.category(ch)[0] in "CZ"


def quoted(text: str) -> str:
    """A term for `text`, exact: a quoted atom, with escapes for quotes, backslashes and
    invisible characters (such as the no-break spaces of the Official Journal).

    s(CASP) changes some atoms wherever they appear (see `mangled`). Such a text is
    written `padded(' text ')`: the text with one space added at each end."""
    if mangled(text):
        return f"padded({_atom(f' {text} ')})"
    return _atom(text)


def mangled(text: str) -> bool:
    """Whether s(CASP) 2.0.2 would read the atom `text` as something else. It reads a
    last `_` part that SWI-Prolog takes for a number as an arity and drops it, and it
    reads a leading `c_`, `d_`, `n_` or `_` as one of its own prefixes and strips it."""
    if re.match(r"[cdn]?_", text):
        return True
    _, underscore, tail = text.rpartition("_")
    return bool(underscore) and re.match(r"[+-]?\d", tail) is not None


def _atom(text: str) -> str:
    # Each distinct character is classified once: unicodedata per character was the
    # writer's hot spot, and most texts need no escape at all.
    special = {ch for ch in set(text) if ch in "\\'" or _invisible(ch)}
    if not special:
        return f"'{text}'"
    out = ["'"]
    for ch in text:
        if ch not in special:
            out.append(ch)
        elif ch in "\\'":
            out.append("\\" + ch)
        else:
            out.append(f"\\x{ord(ch):X}\\")
    out.append("'")
    return "".join(out)


def description(text: str) -> str:
    """A `#pred` template for `text`. s(CASP) reads `@(Var)` and `{{Var}}` as
    placeholders and cannot print `~`, so those are broken up or spelt out. The exact
    words are kept elsewhere (in a fact) wherever this changes them."""
    return _atom(spelt_out(text))


def spelt_out(text: str) -> str:
    """`text` with what `#pred` would read as a placeholder, or cannot print, spelt out,
    and with a space at each end if s(CASP) would otherwise change it (see `mangled`)."""
    text = text.replace("~", "(tilde)")
    text = re.sub(r"@\((?=[A-Z_])", "@ (", text)
    text = re.sub(r"\{\{(?=\s*[A-Z_])", "{ {", text)
    return f" {text} " if mangled(text) else text


def comment(text: str) -> str:
    """One `%` comment line; line and paragraph separators become spaces."""
    breaks = {c for c in set(text) if unicodedata.category(c) in ("Zl", "Zp", "Cc")}
    flat = "".join(" " if c in breaks else c for c in text) if breaks else text
    return f"% {flat}".rstrip()


def slug(text: str, limit: int = 48) -> str:
    """An atom for a condition's words: lower-case ASCII words joined by underscores,
    cut at a word boundary near `limit`, and safe in s(CASP) (see `safe`)."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    words = re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).split()
    out = ""
    for word in words:
        if out and len(out) + 1 + len(word) > limit:
            break
        out = f"{out}_{word}" if out else word[:limit]
    return safe(out)


def safe(name: str) -> str:
    """An underscored atom that s(CASP) keeps as it is.

    s(CASP) reads a trailing `_<number>` on an atom as an arity and drops it, so `a_1`
    and `a_2` would be one atom, and it reads a leading `n_` as classical negation. So
    each trailing number joins the word before it until the last part does not start
    with a digit (SWI-Prolog reads no other part as a number), and an atom never starts
    `c_`, `d_`, `n_` or `o_` (its prefixes) or with anything but a letter."""
    while re.search(r"_[0-9][^_]*$", name):
        name = re.sub(r"_(?=[0-9][^_]*$)", "", name)
    if not re.match(r"^[a-z]", name) or re.match(r"^[cdno]_", name):
        name = f"c{name}" if name else "condition"
    return name


def atom_text(text: str) -> str:
    """An atom for `text`: bare where Prolog allows it, quoted otherwise."""
    return text if re.fullmatch(r"[a-z][A-Za-z0-9_]*", text) else _atom(text)


class Names:
    """Gives each key a unique atom, in the order keys are first seen.

    Ids become atoms of their own text with each `_` made `-`, since s(CASP) mangles
    some underscored atoms (see `safe`); conditions become underscored slugs. A clash
    adds `-2` to an id and `_v2` to a slug, and so on."""

    def __init__(self) -> None:
        self.taken: set[str] = {_NO_BEARER}
        self.by_key: dict[tuple[str, str], str] = {}

    def add(self, space: str, key: str, base: str, sep: str = "-") -> str:
        if (space, key) in self.by_key:
            return self.by_key[space, key]
        name, n = base, 1
        while name in self.taken:
            n += 1
            name = f"{base}{sep}{n}"
        self.taken.add(name)
        self.by_key[space, key] = atom_text(name)
        return self.by_key[space, key]


def atom_for_id(ident: str) -> str:
    """The text of the atom for a model key: the key, with each underscore made a hyphen."""
    return ident.replace("_", "-")


# The shape of the document: names, who overrides and repairs whom, and the readings.


@dataclass
class _Input:
    kind: str
    text: str
    name: str
    source: dict | None
    target: str | None
    outcome: str | None


@dataclass
class _Context:
    doc: dict
    names: Names = field(default_factory=Names)
    body: dict[str, dict] = field(default_factory=dict)
    parent: dict[str, str] = field(default_factory=dict)
    overridden_by: dict[str, list[str]] = field(default_factory=dict)
    conflicts: dict[str, list[str]] = field(default_factory=dict)
    excepting: set[str] = field(default_factory=set)
    inputs: dict[tuple[str, str, str | None], _Input] = field(default_factory=dict)

    def atom(self, sid: str) -> str:
        return self.names.by_key["statement", sid]

    def party(self, pid: str | None) -> str:
        return _NO_BEARER if pid is None else self.names.by_key["role", pid]

    def label(self, sid: str) -> str:
        """How a statement is named in words: its id and, where known, its provision."""
        provision = self.body[sid]["source"].get("ref_id")
        return f"{sid} ({provision})" if provision else sid

    def party_words(self, pid: str | None) -> str:
        if pid is None:
            return "no stated party"
        return next(p["label"] for p in self.doc.get("roles", []) if p["key"] == pid)

    def breachable(self, sid: str) -> bool:
        statement = self.body.get(sid)
        if statement is None:
            return False
        if "alternatives" in statement:
            return any(self.breachable(r["statement"]["key"]) for r in statement["alternatives"])
        return statement["modality"] in _BREACHABLE


def _context(doc: dict) -> _Context:
    ctx = _Context(doc)
    for role in doc.get("roles", []):
        ctx.names.add("role", role["key"], atom_for_id(role["key"]))
    for term in doc.get("terms", []):
        ctx.names.add("term", term["key"], atom_for_id(term["key"]))
    for statement in doc["statements"]:
        _claim_statement(ctx, statement)
    _overrides(ctx)
    return ctx


def _claim_statement(ctx: _Context, statement: dict) -> None:
    ctx.names.add("statement", statement["key"], atom_for_id(statement["key"]))
    ctx.body[statement["key"]] = statement
    for alternative in statement.get("alternatives", []):
        inner = alternative["statement"]
        ctx.parent[inner["key"]] = statement["key"]
        _claim_statement(ctx, inner)
    if "alternatives" not in statement:
        for key in ("scope", "if", "requirements"):
            if statement.get(key):
                _claim_inputs(ctx, statement[key])


def _claim_inputs(ctx: _Context, node: dict) -> None:
    if node["op"] != "atom":
        for child in node["formulas"]:
            _claim_inputs(ctx, child)
        return
    key = _input_key(node)
    if key not in ctx.inputs:
        key_text = "\n".join(part or "" for part in key)
        name = ctx.names.add("input", key_text, slug(node["rel"]), "_v")
        rest = (node.get(field) for field in ("source", "target", "outcome"))
        ctx.inputs[key] = _Input(_input_kind(node), node["rel"], name, *rest)


def _input_key(node: dict) -> tuple[str | None, ...]:
    """What makes an input one input: its kind, its words and, for a `holds` atom, its target
    and how that ended."""
    key = node["kind"], node["rel"], node.get("target")
    return (*key, node["outcome"]) if node.get("outcome") else key


def _input_kind(node: dict) -> str:
    """The program's name for an atom's kind: a `holds` atom is a `reference` input."""
    return "reference" if node["kind"] == "holds" else node["kind"]


def _overrides(ctx: _Context) -> None:
    """Who overrides whom. An override inside a dependency cycle is a conflict, not an
    exception. The graph has an edge for each override (from each statement it blocks
    to the overrider), each reparation (from the repairing statement to the one it
    repairs) and each alternative (from the ambiguous statement to the alternative)."""
    edges: dict[str, list[str]] = {sid: [] for sid in ctx.body}
    made: list[tuple[str, str]] = []
    for sid, statement in ctx.body.items():
        edges[sid] += [r["statement"]["key"] for r in statement.get("alternatives", [])]
        for relation in statement.get("relations", []):
            target = relation["target"]
            if relation["type"] == "override" and target in ctx.body:
                made.append((sid, target))
                for blocked in _blocked(ctx, target):
                    edges[blocked].append(sid)
            elif relation["type"] == "reparation" and ctx.breachable(target):
                edges[sid].append(target)
    group = {member: n for n, members in enumerate(cycles(edges)) for member in members}
    for sid, target in made:
        looped = any(
            b == sid or group.get(b, -1) == group.get(sid, -2) for b in _blocked(ctx, target)
        )
        (ctx.conflicts if looped else ctx.overridden_by).setdefault(target, []).append(sid)
        if not looped:
            ctx.excepting.add(sid)
            alternatives = ctx.body[sid].get("alternatives", [])
            ctx.excepting.update(r["statement"]["key"] for r in alternatives)


def _blocked(ctx: _Context, sid: str) -> list[str]:
    """The statements an override of `sid` blocks: it, and each of its alternatives."""
    return [sid] + [r["statement"]["key"] for r in ctx.body[sid].get("alternatives", [])]


def _source(link: dict | None, doc_source: str) -> list[str]:
    """A source link as a comment line, or none."""
    if not link:
        return []
    parts = []
    if link.get("ref_id"):
        parts.append(link["ref_id"])
    if link["system_source"] != doc_source:
        parts.append(link["system_source"])
    head = ", ".join(parts)
    if "quote" in link:
        quote = f'"{link["quote"]}"'
        if "prefix" in link:
            quote += f' (after "{link["prefix"]}")'
        head = f"{head}: {quote}" if head else quote
    return [comment(head or link["system_source"])]


# Condition trees. Each node is told true by one set of clauses and told false by
# another, as in Belnap's logic: a positive literal for "told true", the classical
# negation for "told false". Clauses are made only for the signs that are used.


class _Tree:
    """Compiles condition trees for one statement into clauses, breadth first."""

    def __init__(self, ctx: _Context, sid: str) -> None:
        self.ctx = ctx
        self.atom = ctx.atom(sid)
        self.numbers: dict[int, str] = {}
        self.counts: dict[str, int] = {}
        self.queue: deque[tuple[str, dict, bool, str]] = deque()
        self.done: set[tuple[str, bool]] = set()
        self.marked: set[str] = set()
        self.lines: list[str] = []

    def literal(self, node: dict, positive: bool, aux: str) -> str:
        op = node["op"]
        if op == "atom":
            item = self.ctx.inputs[_input_key(node)]
            return f"{'' if positive else '-'}{item.kind}({item.name})"
        if op == "literal":
            return node["true" if positive else "false"]
        if op == "neg" and node["formulas"][0]["op"] != "neg":
            return self.literal(node["formulas"][0], not positive, aux)
        # A junction, or a negation of a negation: a head of its own, so that the reader
        # can tell `not not x` from `x`.
        inner = node["formulas"][0] if op == "neg" else node
        sign = positive if op != "neg" else not positive
        head = self._head(inner, aux)
        self.want(head, inner, sign, aux)
        return head if sign else f"-{head}"

    def _head(self, node: dict, aux: str) -> str:
        if id(node) not in self.numbers:
            self.counts[aux] = self.counts.get(aux, 0) + 1
            self.numbers[id(node)] = f"{aux}({self.atom}, {self.counts[aux]})"
        return self.numbers[id(node)]

    def want(self, head: str, node: dict, positive: bool, aux: str = "cond") -> None:
        if (head, positive) not in self.done:
            self.done.add((head, positive))
            self.queue.append((head, node, positive, aux))

    def compile(self) -> list[str]:
        while self.queue:
            head, node, positive, aux = self.queue.popleft()
            signed = head if positive else f"-{head}"
            # A group of one has the same clauses as its member; say which it is.
            one = node["op"] in ("and", "or", "xor") and len(node["formulas"]) == 1
            if one and head not in self.marked:
                self.marked.add(head)
                self.lines.append(f"one_member({head}, {node['op']}).")
            for body in self._bodies(node, positive, aux):
                self.lines.append(f"{signed} :- {', '.join(body)}.")
        lines, self.lines = self.lines, []
        return lines

    def _bodies(self, node: dict, positive: bool, aux: str) -> list[list[str]]:
        if node["op"] in ("atom", "literal", "neg"):
            return [[self.literal(node, positive, aux)]]
        children = node["formulas"]
        if node["op"] == "xor":
            if positive:
                return [
                    [self.literal(c, j == i, aux) for j, c in enumerate(children)]
                    for i in range(len(children))
                ]
            bodies = [[self.literal(c, False, aux) for c in children]]
            for i in range(len(children)):
                for j in range(i + 1, len(children)):
                    bodies.append(
                        [self.literal(children[i], True, aux), self.literal(children[j], True, aux)]
                    )
            return bodies
        if (node["op"] == "and") == positive:
            return [[self.literal(c, positive, aux) for c in children]]
        return [[self.literal(c, positive, aux)] for c in children]


def _trigger(ctx: _Context, statement: dict) -> tuple[dict | None, list[str]]:
    """The conditions of a statement as one tree: its own conditions, and for a
    reparation the breach of a rule it repairs. Also the comments on reparations that
    cannot be rules."""
    breaches, notes = [], []
    for relation in statement.get("relations", []):
        if relation["type"] != "reparation":
            continue
        target = relation["target"]
        if ctx.breachable(target):
            t = ctx.atom(target)
            breaches.append({"op": "literal", "true": f"breached({t})", "false": f"-breached({t})"})
        else:
            why = "outside this document" if target not in ctx.body else "not a duty or right"
            notes.append(comment(f"Repairs {target}, which is {why}: no breach to apply on."))
    parts = [statement["if"]] if statement.get("if") else []
    if breaches:
        parts.append(breaches[0] if len(breaches) == 1 else {"op": "or", "formulas": breaches})
    if not parts:
        return None, notes
    return (parts[0] if len(parts) == 1 else {"op": "and", "formulas": parts}), notes


# A statement's clauses.


def _guard(ctx: _Context, sid: str) -> list[str]:
    """A reading's clauses hold only when that reading is the one chosen."""
    if sid not in ctx.parent:
        return []
    return [f"reading({ctx.atom(ctx.parent[sid])}, {ctx.atom(sid)})"]


def _pred(head: str, words: str) -> str:
    return f"#pred {head} :: {description(words)}."


def _clause(head: str, body: list[str]) -> str:
    return f"{head} :- {', '.join(body)}." if body else f"{head}."


def _applies(ctx: _Context, sid: str, tree: _Tree, root: dict | None) -> list[str]:
    statement, a = ctx.body[sid], ctx.atom(sid)
    guard = _guard(ctx, sid)
    scope = [f"in_scope({a})"] if statement.get("scope") else []
    body = guard + scope + ([f"met({a})"] if root else [])
    if statement["modality"] is None and statement.get("requirements"):
        body.append(f"requirements_met({a})")
    blockers = _blockers(ctx, sid)
    body += [f"-ab({b})" for b in blockers]
    lines = [_clause(f"applies({a})", body)]
    lines += [_clause(f"-applies({a})", guard + [f"ab({b})"]) for b in blockers]
    if statement.get("closed") and root:
        # Closed within the scope: told false only where the scope is told true.
        lines.append(_clause(f"-applies({a})", guard + scope + [f"-met({a})"]))
        if statement["modality"] is None and statement.get("requirements"):
            lines.append(_clause(f"-applies({a})", guard + scope + [f"-requirements_met({a})"]))
    if scope:
        tree.want(f"in_scope({a})", statement["scope"], True)
        if sid in ctx.excepting:
            tree.want(f"in_scope({a})", statement["scope"], False)
    if root:
        tree.want(f"met({a})", root, True)
        if statement.get("closed") or sid in ctx.excepting:
            tree.want(f"met({a})", root, False)
    return lines


def _exception(ctx: _Context, sid: str, root: dict | None) -> list[str]:
    """Whether the exception a statement makes applies: its trigger (its conditions,
    and for a reparation the breach) is told true and nothing overrides it in turn. It
    is told false when its trigger is, when an override of it applies, or when another
    reading is chosen. Its `applies` is not used: open conditions never make that false.

    A reading's clauses all carry its guard. Without it on the told-false clauses,
    s(CASP) 2.0.2 finds no model for some queries under abduction (its default
    `forall`), although `--forall=prev` finds one."""
    if sid not in ctx.excepting:
        return []
    a, blockers, guard = ctx.atom(sid), _blockers(ctx, sid), _guard(ctx, sid)
    scoped = bool(ctx.body[sid].get("scope"))
    trigger = ([f"in_scope({a})"] if scoped else []) + ([f"met({a})"] if root else [])
    lines = [_clause(f"exception({a})", guard + trigger + [f"-ab({b})" for b in blockers])]
    if scoped:
        lines.append(_clause(f"-exception({a})", guard + [f"-in_scope({a})"]))
    if root:
        lines.append(_clause(f"-exception({a})", guard + [f"-met({a})"]))
    lines += [_clause(f"-exception({a})", guard + [f"ab({b})"]) for b in blockers]
    if sid in ctx.parent:
        p = ctx.parent[sid]
        for alternative in ctx.body[p]["alternatives"]:
            if alternative["statement"]["key"] != sid:
                r = ctx.atom(alternative["statement"]["key"])
                lines.append(f"-exception({a}) :- reading({ctx.atom(p)}, {r}).")
    return lines


def _exceptions_to(ctx: _Context, sid: str) -> list[str]:
    """An exception to a statement applies when any overrider's does, and every
    overrider's must be told false for none to apply."""
    if sid not in ctx.overridden_by:
        return []
    t, overriders = ctx.atom(sid), [ctx.atom(o) for o in ctx.overridden_by[sid]]
    lines = [f"ab({t}) :- exception({o})." for o in overriders]
    lines.append(_clause(f"-ab({t})", [f"-exception({o})" for o in overriders]))
    return lines


def _blockers(ctx: _Context, sid: str) -> list[str]:
    """The statements whose exceptions block this one: itself, and for a reading, the
    ambiguous statement it belongs to."""
    ids = [sid] + ([ctx.parent[sid]] if sid in ctx.parent else [])
    return [ctx.atom(i) for i in ids if i in ctx.overridden_by]


def _negative_applies(ctx: _Context, sid: str) -> bool:
    """Whether `-applies` has a clause for this statement."""
    statement = ctx.body[sid]
    if "alternatives" in statement:
        alternatives = statement["alternatives"]
        return any(_negative_applies(ctx, r["statement"]["key"]) for r in alternatives)
    closed = statement.get("closed") and (statement.get("if") or _trigger(ctx, statement)[0])
    return bool(closed) or bool(_blockers(ctx, sid))


def _breach(ctx: _Context, sid: str) -> list[str]:
    statement, a = ctx.body[sid], ctx.atom(sid)
    kind = statement["modality"]
    if kind not in _BREACHABLE:
        return []
    done, undone = f"performed({a})", f"-performed({a})"
    if kind == "prohibition":
        done, undone = undone, done
    lines = [f"breached({a}) :- applies({a}), {undone}."]
    if kind != "prohibition" and statement.get("requirements"):
        lines.append(f"breached({a}) :- applies({a}), -requirements_met({a}).")
        lines.append(f"-breached({a}) :- {done}, requirements_met({a}).")
    else:
        lines.append(f"-breached({a}) :- {done}.")
    if _negative_applies(ctx, sid):
        lines.append(f"-breached({a}) :- -applies({a}).")
    return lines


def _requirements(ctx: _Context, sid: str, tree: _Tree) -> None:
    a, node = ctx.atom(sid), ctx.body[sid].get("requirements")
    if node:
        tree.want(f"requirements_met({a})", node, True, "req")
        tree.want(f"requirements_met({a})", node, False, "req")


def _relations(ctx: _Context, sid: str) -> list[str]:
    """The relations this statement makes, in the model's order, as relation/4 facts;
    an override is also an exception, or a conflict in a cycle."""
    a, lines = ctx.atom(sid), []
    for relation in ctx.body[sid].get("relations", []):
        target, kind = relation["target"], relation["type"]
        lines += _source(relation.get("source"), _doc_source(ctx.doc))
        lines.append(f"relation({a}, {kind}, {quoted(target)}, {_basis(relation)}).")
        if kind == "override":
            lines += _override_note(ctx, sid, target)
    return lines


def _override_note(ctx: _Context, sid: str, target: str) -> list[str]:
    if target not in ctx.body:
        return [comment(f"{target} is outside this document: no exception is made.")]
    if sid in ctx.conflicts.get(target, []):
        t, a = ctx.atom(target), ctx.atom(sid)
        note = comment("The overrides form a cycle: a conflict, left unresolved.")
        return [note, f"conflict({t}, {a}) :- applies({t}), applies({a})."]
    return [comment(f"An exception to {target}: see exception/1.")]


def _basis(relation: dict) -> str:
    """The last argument of relation/4: whether the text states the relation."""
    return "inferred" if relation["inferred"] else "text"


# Time items: program fact name, then model key.
_TIME_FACTS = (
    ("runs_from", "has_beginning"),
    ("convention", "conforms_to"),
    ("qualifier", "qualifier"),
)


def _time_lines(a: str, index: int, item: dict, source: str) -> list[str]:
    lines = _source(item.get("source"), source)
    lines.append(f"time({a}, {index}, {item['kind']}, {quoted(item['paraphrase'])}).")
    bound = item.get("duration")
    if bound:
        comparator = quoted(item["comparator"]) if item.get("comparator") else "none"
        value = repr(bound["numeric_duration"])
        lines.append(f"time_bound({a}, {index}, {value}, {bound['unit_type']}, {comparator}).")
    elif item.get("comparator"):
        lines.append(f"time_comparator({a}, {index}, {quoted(item['comparator'])}).")
    for name, key in _TIME_FACTS:
        if item.get(key):
            lines.append(f"time_{name}({a}, {index}, {quoted(item[key])}).")
    if item.get("beginnings"):
        op, events = item["beginnings"]["op"], item["beginnings"]["events"]
        for k, event in enumerate(events, 1):
            lines.append(f"time_beginning({a}, {index}, {op}, {k}, {quoted(event)}).")
    if item.get("date"):
        year, month, day = (int(x) for x in item["date"].split("-"))
        lines.append(f"time_date({a}, {index}, date({year}, {month}, {day})).")
    if item.get("comment"):
        lines.append(f"time_bound_reason({a}, {index}, {quoted(item['comment'])}).")
    return lines


def _statement_header(ctx: _Context, sid: str, role: str) -> list[str]:
    statement = ctx.body[sid]
    kind = "ambiguous" if "alternatives" in statement else _kind(statement)
    lines = [comment(f"{sid}: {kind}{role}")]
    lines += _source(statement["source"], _doc_source(ctx.doc))
    if statement.get("jurisdiction"):
        lines.append(comment(f"Jurisdiction: {statement['jurisdiction']}"))
    return lines


def _kind(statement: dict) -> str:
    """The program's word for a statement's kind: its modality, or `constitutive`."""
    return statement["modality"] or "constitutive"


def _doc_source(doc: dict) -> str:
    return doc["primary_source"]["same_as"]


def _data(ctx: _Context, sid: str) -> list[str]:
    statement, a = ctx.body[sid], ctx.atom(sid)
    source = _doc_source(ctx.doc)
    lines = [f"statement({a}, {_kind(statement)})."]
    if statement.get("description"):
        lines.append(f"description({a}, {quoted(statement['description'])}).")
    if statement["modality"] is None and statement.get("bearer"):
        lines.append(f"bearer({a}, {ctx.party(statement['bearer'])}).")
    if statement.get("paraphrase"):
        lines.append(f"as_drafted({a}, {quoted(statement['paraphrase'])}).")
    if presumption := statement.get("presumption"):
        lines += _source(presumption.get("source"), source)
        lines.append(f"presumption({a}, {presumption['kind']}).")
        if presumption.get("burden"):
            lines.append(f"burden({a}, {ctx.party(presumption['burden'])}).")
    if statement.get("auxiliary_party"):
        lines.append(f"owed_to({a}, {ctx.party(statement['auxiliary_party'])}).")
    for key in ("action", "object"):
        if statement.get(key):
            lines += _source(statement[key].get("source"), source)
            lines.append(f"{key}({a}, {quoted(statement[key]['text'])}).")
    for index, item in enumerate(statement.get("times", []), start=1):
        lines += _time_lines(a, index, item, source)
    return lines


def _content(ctx: _Context, sid: str) -> str:
    statement = ctx.body[sid]
    words = statement["action"]["text"]
    if statement.get("object"):
        words += f": {statement['object']['text']}"
    return words


def _deontic(ctx: _Context, sid: str) -> list[str]:
    statement, a = ctx.body[sid], ctx.atom(sid)
    kind = statement["modality"]
    if kind is None:
        return [_pred(f"applies({a})", f"{ctx.label(sid)} holds: " + _content(ctx, sid))]
    bearer = ctx.party(statement["bearer"])
    words = f"{ctx.party_words(statement['bearer'])} {_MODAL_WORDS[kind]} {_content(ctx, sid)}"
    if statement.get("auxiliary_party"):
        words += f" (owed to {ctx.party_words(statement['auxiliary_party'])})"
    head = f"{_DEONTIC[kind]}({bearer}, {a})"
    return [
        _pred(f"applies({a})", f"{ctx.label(sid)} applies"),
        _pred(f"{head}", words),
        f"{head} :- applies({a}).",
    ]


def _descriptions(ctx: _Context, sid: str, tree_heads: set[str]) -> list[str]:
    a, label = ctx.atom(sid), ctx.label(sid)
    statement = ctx.body[sid]
    spelt = spelt_out(label)
    said = {
        f"in_scope({a})": description(f"the scope of {label} holds"),
        f"met({a})": description(f"the conditions of {label} are met"),
        f"cond({a}, N)": _atom(f"part @(N) of the conditions of {spelt} is met"),
        f"requirements_met({a})": description(f"what {label} requires is met"),
        f"req({a}, N)": _atom(f"part @(N) of what {spelt} requires is met"),
    }
    lines = []
    for head, template in said.items():
        if head.split("(")[0] in tree_heads:
            lines.append(f"#pred {head} :: {template}.")
    if sid in ctx.overridden_by:
        lines.append(_pred(f"ab({a})", f"an exception to {label} applies"))
    if sid in ctx.excepting:
        lines.append(_pred(f"exception({a})", f"the exception in {label} applies"))
    if statement["modality"] in _BREACHABLE:
        lines.append(_pred(f"breached({a})", f"{label} is breached"))
        lines.append(_pred(f"performed({a})", _performed_words(ctx, sid)))
    return lines


def _performed_words(ctx: _Context, sid: str) -> str:
    statement = ctx.body[sid]
    if statement["modality"] == "right":
        return f"the right in {ctx.label(sid)} has been honoured"
    who = ctx.party_words(statement["bearer"])
    return f"{who} has done this, as and when {ctx.label(sid)} says: {_content(ctx, sid)}"


def _single(ctx: _Context, sid: str, role: str = "") -> list[str]:
    """Everything for one statement that is not ambiguous (or one reading)."""
    statement = ctx.body[sid]
    tree = _Tree(ctx, sid)
    root, notes = _trigger(ctx, statement)
    rules = _applies(ctx, sid, tree, root) + _exceptions_to(ctx, sid)
    rules += _exception(ctx, sid, root) + _breach(ctx, sid)
    _requirements(ctx, sid, tree)
    clauses = tree.compile()
    heads = {c.lstrip("-").split("(")[0] for c in clauses}
    lines = _statement_header(ctx, sid, role) + _data(ctx, sid)
    lines += _deontic(ctx, sid) + _descriptions(ctx, sid, heads) + notes
    lines += rules + clauses + _relations(ctx, sid)
    return lines


def _ambiguous(ctx: _Context, sid: str) -> list[str]:
    """An ambiguous statement: every reading, none used until one is chosen."""
    statement, p = ctx.body[sid], ctx.atom(sid)
    readings = statement["alternatives"]
    lines = _statement_header(ctx, sid, ", with alternative readings")
    lines.append(comment(f"Choose a reading with the fact choose(reading({p}, R))."))
    lines += _choices(ctx, sid)
    question = statement["question"]
    for k, reading in enumerate(readings, 1):
        r = ctx.atom(reading["statement"]["key"])
        role = "primary" if reading["primary"] else "alternative"
        texts = ", ".join(quoted(text) for text in (f"r{k}", question, reading["answer"]))
        lines.append(f"reading_of({p}, {r}, {role}, {texts}).")
        words = f"the reading r{k} of {ctx.label(sid)} is used. "
        words += f"{question} {reading['answer']}"
        lines.append(_pred(f"reading({p}, {r})", words))
    lines += _ambiguous_rules(ctx, sid)
    for reading in readings:
        role = " (the primary reading)" if reading["primary"] else " (an alternative reading)"
        lines += [""] + _single(ctx, reading["statement"]["key"], role)
    return lines


def _choices(ctx: _Context, sid: str) -> list[str]:
    """A reading is used only when it is chosen: by name, or as the primary one under
    choose(primary_readings) where no other is chosen. Two readings of one statement
    at once violate a constraint, so such a run has no model."""
    p, readings = ctx.atom(sid), ctx.body[sid]["alternatives"]
    names = [ctx.atom(r["statement"]["key"]) for r in readings]
    lines = [f"reading({p}, {r}) :- choose(reading({p}, {r}))." for r in names]
    primary = next(r for r, reading in zip(names, readings, strict=True) if reading["primary"])
    lines.append(f"reading({p}, {primary}) :- choose(primary_readings), not reading_chosen({p}).")
    for r, reading in zip(names, readings, strict=True):
        if not reading["primary"]:
            lines.append(f"reading_chosen({p}) :- choose(reading({p}, {r})).")
    for k, first in enumerate(names):
        lines += [f":- reading({p}, {first}), reading({p}, {second})." for second in names[k + 1 :]]
    return lines


def _ambiguous_exception(ctx: _Context, sid: str) -> list[str]:
    """The exception an ambiguous statement makes is the one its chosen reading makes."""
    if sid not in ctx.excepting:
        return []
    alternatives = ctx.body[sid]["alternatives"]
    p, rs = ctx.atom(sid), [ctx.atom(r["statement"]["key"]) for r in alternatives]
    lines = [f"exception({p}) :- exception({r})." for r in rs]
    lines.append(_clause(f"-exception({p})", [f"-exception({r})" for r in rs]))
    return lines


def _ambiguous_rules(ctx: _Context, sid: str) -> list[str]:
    p = ctx.atom(sid)
    lines = [_pred(f"applies({p})", f"{ctx.label(sid)} applies")]
    if sid in ctx.overridden_by:
        words = f"an exception to {ctx.label(sid)} applies, whichever reading is used"
        lines.append(_pred(f"ab({p})", words))
    if sid in ctx.excepting:
        lines.append(_pred(f"exception({p})", f"the exception in {ctx.label(sid)} applies"))
    lines += _exceptions_to(ctx, sid) + _ambiguous_exception(ctx, sid)
    for alternative in ctx.body[sid]["alternatives"]:
        rid = alternative["statement"]["key"]
        r = ctx.atom(rid)
        lines.append(f"applies({p}) :- applies({r}).")
        if _negative_applies(ctx, rid):
            lines.append(f"-applies({p}) :- -applies({r}).")
        if ctx.breachable(rid):
            lines.append(f"breached({p}) :- breached({r}).")
            lines.append(f"-breached({p}) :- -breached({r}).")
    return lines + _relations(ctx, sid)


_USAGE = """\
% How to use this program
%
% Each condition is an input. Supply it as a finding, `finding(judgement(x)).` when it
% holds or `finding(-judgement(x)).` when it does not, in a file that includes this one:
%
%     #include('this-file.pl').
%     finding(judgement(x)).
%     ?- applies(s).
%
% An input nobody supplies is unknown, and nothing follows from it. Nothing here
% defaults an input, and a judgement is always a person's to make. `performed(s)`
% says whether a duty was done (or a right honoured), as and when the statement says;
% s(CASP) does not compute deadlines. Supply it the same way.
%
% Findings that contradict each other (`finding(fact(x)).` and `finding(-fact(x)).`)
% are not used: the input stays unknown, and `?- conflicting_input(I).` names it. So a
% query that fails because evidence conflicts can be told from one that fails for
% want of evidence. (An input may also be given as a bare fact, `fact(x).`; then
% contradictory facts leave no model at all, and nothing can report them.)
%
% A text that s(CASP) would change (a leading c_, d_, n_ or _, or a last _ part that
% starts with a digit) is written padded(' text '): the text with a space at each end.
%
% Add the fact `choose(abduction).` to let s(CASP) assume inputs nobody supplied. An
% answer that assumes one holds `hypothetical`, and lists each assumption as
% assume_true(...) or assume_false(...), in the model and in the justification: it is
% assumed for this answer only, never found. Ask `?- applies(s), findings_only.` for
% answers that rest on findings alone.
%
% An ambiguous statement has several readings, and none is used until one is chosen:
% `choose(reading(s, r)).` for one statement, or `choose(primary_readings).` for the
% primary reading of every statement where no other is chosen. Choosing two readings
% of one statement violates a constraint, so that run has no model.
%
% Belnap values: `applies(s)` proved is true; `-applies(s)` proved is false; neither
% proved is neither. Closed conditions ("only if", "means") derive `-applies(s)` when
% they fail; open ones never do. An override is an exception: an overridden statement
% applies only when the conditions of each exception to it are told false (`-ab(s)`),
% and is false once those of one are told true. An exception nobody has judged leaves
% the statement unproved. Overrides in a cycle are a conflict: `conflict(t, s)` is
% proved when both apply."""

_INPUT_KINDS = ("fact", "judgement", "reference", "performed")


def _prelude() -> str:
    """The inputs and the switches a user may add as facts. choose/1 and finding/1 have
    a fact each, `nothing`, so that a run that supplies none still loads."""
    lines = [
        "% Inputs, and the switches a user may add as facts.",
        "choose(nothing).",
        "finding(nothing).",
        "#pred choose(abduction) :: 'inputs nobody supplied may be assumed'.",
        "#pred choose(primary_readings) :: 'the primary reading is used where no other is chosen'.",
        "#pred finding(X) :: 'a person has found, and supplied, @(X)'.",
        "#pred conflicting_input(X) :: "
        "'the findings conflict: they say both that @(X) holds and that it does not'.",
        "#pred hypothetical :: 'this answer is hypothetical: it assumes inputs nobody has found'.",
        "#pred findings_only :: 'this answer rests on findings only, and assumes nothing'.",
        "#abducible hypothetical.",
        "#abducible assume_true(X).",
        "#abducible assume_false(X).",
        "#pred assume_true(X) :: 'for this answer only, @(X) is assumed (not found) to hold'.",
        "#pred assume_false(X) :: 'for this answer only, @(X) is assumed (not found) not to hold'.",
        "findings_only :- not hypothetical.",
    ]
    for kind in _INPUT_KINDS:
        yes, no = f"finding({kind}(X))", f"finding(-{kind}(X))"
        unfound = f"choose(abduction), hypothetical, not {yes}, not {no}"
        lines += [
            f"{kind}(X) :- {yes}, not {no}.",
            f"-{kind}(X) :- {no}, not {yes}.",
            f"{kind}(X) :- {unfound}, assume_true({kind}(X)).",
            f"-{kind}(X) :- {unfound}, assume_false({kind}(X)).",
            f"conflicting_input({kind}(X)) :- {yes}, {no}.",
        ]
    return "\n".join(lines)


_INPUT_NOTE = {"fact": "", "judgement": " (a judgement a person makes)"}


# The source/2 facts keep their own names: `id` for the model's `same_as`.


def _header(doc: dict) -> str:
    source = doc["primary_source"]
    lines = [
        f"% s(CASP) program generated by panformal's s(CASP) writer "
        f"(output version {OUTPUT_VERSION}). Do not edit.",
        comment(f"Source: {source.get('title', source['same_as'])}"),
        "%",
        "% A model of one reading of the source text, not the law itself. Quotes and",
        "% provenance are in comments; the words of each rule are in its #pred text.",
        "%",
        _USAGE,
    ]
    lines += [f"source({key}, {quoted(value)})." for key, value in source.items()]
    return "\n".join(lines)


def _roles(ctx: _Context) -> list[str]:
    lines = []
    for role in ctx.doc.get("roles", []):
        a = ctx.party(role["key"])
        if role.get("source"):
            lines += _source(role["source"], _doc_source(ctx.doc))
        lines.append(f"party({a}, {quoted(role['key'])}, {quoted(role['label'])}).")
        if role.get("sub_class_of"):
            lines.append(f"kind_of({a}, {ctx.party(role['sub_class_of'])}).")
    return lines


def _terms(ctx: _Context) -> list[str]:
    lines = []
    for term in ctx.doc.get("terms", []):
        for key, words in (("is_defined_by", "Defined in"), ("source", "Used in")):
            if term.get(key):
                where = _source(term[key], _doc_source(ctx.doc))[0][2:]
                lines.append(comment(f"{words} {where}"))
        a = ctx.names.by_key["term", term["key"]]
        lines.append(f"term({a}, {quoted(term['key'])}, {quoted(term['label'])}).")
    return lines


def _inputs(ctx: _Context) -> list[str]:
    lines = []
    for item in ctx.inputs.values():
        lines += _source(item.source, _doc_source(ctx.doc))
        lines.append(f"input({item.kind}, {item.name}, {quoted(item.text)}).")
        note = _INPUT_NOTE.get(item.kind, "")
        if item.kind == "reference":
            lines.append(f"refers_to({item.name}, {quoted(item.target)}).")
            note = f" (as {item.target} decides)"
            if item.outcome:
                lines.append(f"refers_to_outcome({item.name}, {item.outcome}).")
                note = f" ({item.target}: {item.outcome})"
        lines.append(_pred(f"{item.kind}({item.name})", item.text + note))
    return lines


def write(doc: dict) -> Written:
    if "ruleml" in doc:
        from .legalruleml._structure import unsupported

        raise unsupported(doc, "scasp")
    if result := _native.write(doc, "scasp"):
        return result
    return _write_python(doc)


def names(doc: dict) -> _Context:
    """The names the writer gives a document's statements and inputs."""
    return _context(doc)


def _write_python(doc: dict) -> Written:
    ctx = _context(doc)
    sections = [_header(doc), "\n".join(_roles(ctx)), "\n".join(_terms(ctx)), _prelude()]
    sections.append("\n".join(_inputs(ctx)))
    fragments = {}
    for statement in doc["statements"]:
        sid = statement["key"]
        lines = _ambiguous(ctx, sid) if "alternatives" in statement else _single(ctx, sid)
        fragments[sid] = "\n".join(lines) + "\n"
    sections += [f.rstrip("\n") for f in fragments.values()]
    text = "\n\n".join(s for s in sections if s) + "\n"
    return Written(text=text, fragments=fragments)


_FACT = "kept exactly as a fact"
_TIME = "kept exactly as a fact; s(CASP) does not compute dates or deadlines"

COVERAGE: dict[str, Support] = {
    "base": Support("none", "s(CASP) has no place for the reading's own IRI"),
    "legal_source": Support("full", "source/2 facts"),
    "role": Support("full", "party/3 facts"),
    "role.sub_class_of": Support("full", "kind_of/2 facts"),
    "role.source": Support("partial", "a comment"),
    "term": Support("partial", "term/3 facts; where a term is defined or used is a comment"),
    "term.defined_by": Support("partial", "a comment"),
    "obligation": Support("full", "must(Bearer, S) :- applies(S), with a breach rule"),
    "prohibition": Support("full", "must_not(Bearer, S) :- applies(S), with a breach rule"),
    "permission": Support("full", "may(Bearer, S) :- applies(S)"),
    "right": Support("full", "entitled(Bearer, S) :- applies(S), breached when not honoured"),
    "constitutive_statement": Support("full", "applies(S) is the status itself"),
    "description": Support("full", "a description/2 fact"),
    "paraphrase": Support("full", _FACT),
    "bearer": Support(
        "full",
        "the first argument of must/may/entitled; a constitutive statement's is a bearer/2 fact",
    ),
    "presumption": Support("full", "presumption/2"),
    "presumption.burden": Support("full", "burden/2"),
    "no_bearer": Support("full", f"the atom `{_NO_BEARER}`, reserved for it"),
    "action": Support("full", _FACT),
    "object": Support("full", _FACT),
    "auxiliary_party": Support("full", "owed_to/2"),
    "rule.scope": Support(
        "full", "in_scope/1, in the body of applies and of a closed statement's -applies"
    ),
    "rule.if": Support(
        "full", "rules for told true and, under -, told false, as Belnap's two halves"
    ),
    "neg": Support("full", "swaps told true and told false"),
    "fact": Support(
        "full",
        "an input fact/1: found (finding/1) or, with choose(abduction), assumed and "
        "marked hypothetical; never defaulted",
    ),
    "judgement": Support(
        "full",
        "an input judgement/1: unknown until a person finds it; an assumed one is "
        "marked hypothetical, never taken for a finding",
    ),
    "holds": Support(
        "full", "an input reference/1 with refers_to/2; not derived from the provision named"
    ),
    "outcome": Support(
        "full", "a refers_to_outcome/2 fact; not derived from performed/1 or breached/1"
    ),
    "rule.closed": Support(
        "full",
        "closed conditions derive -applies when they fail and the scope holds; open ones never do",
    ),
    "requirements": Support(
        "full",
        "requirements_met/1; an obligation or right is breached when they fail, and a "
        "constitutive statement needs them to apply",
    ),
    "time.deadline": Support("full", _TIME),
    "time.standard": Support(
        "full", f"{_TIME}; whether it was met is part of the performed/1 input"
    ),
    "time.period": Support("full", _TIME),
    "time.recurring": Support("full", _TIME),
    "time.from_date": Support("full", _TIME),
    "time.until": Support("full", _TIME),
    "time.duration": Support(
        "full", f"{_TIME}; a reason for no bound is a time_bound_reason/3 fact"
    ),
    "time.has_beginning": Support("full", _TIME),
    "time.beginnings": Support("full", "one time_beginning/5 fact per event"),
    "time.conforms_to": Support("full", _TIME),
    "time.qualifier": Support("full", _TIME),
    "time.date": Support("full", _TIME),
    "override": Support(
        "full",
        "an exception: T applies only when the trigger of each overriding statement is "
        "told false (-ab(T)), and is false when one is told true (ab(T)). Overrides in a "
        "dependency cycle are a conflict/2 rule instead; a target outside the document "
        "is a relation/4 fact only",
    ),
    "reparation": Support(
        "partial",
        "the repairing statement applies on breached(T); a target outside the document, "
        "or one that cannot be breached (a permission or constitutive statement), is a "
        "relation/4 fact and a comment only",
    ),
    "inferred": Support("full", "the basis is the last argument of relation/4"),
    "external_rule": Support(
        "partial", "a relation/4 fact; s(CASP) cannot follow it to the other document"
    ),
    "alternatives": Support(
        "full",
        "every reading is written, with its id, question and answer exactly in a "
        "reading_of/6 fact; one is used only when chosen (choose(reading(S, R)), or "
        "choose(primary_readings)), and choosing two violates a constraint",
    ),
    "association": Support(
        "partial",
        "a comment. A condition used in several places is one input, so every use comes "
        "back with the first use's source",
    ),
    "jurisdiction": Support("partial", "a comment"),
}


def read(text: str, log: ImportLog) -> dict:
    """panformal's s(CASP) reader (scasp_read), imported when first used."""
    from .scasp_read import read as read_scasp

    return read_scasp(text, log)


FORMAT = Format(
    name="scasp",
    description=f"s(CASP) (SWI-Prolog pack scasp {SCASP_VERSION}): executable rules "
    "with explanations",
    extensions=(".pl",),
    reader=read,
    writer=write,
    output_version=OUTPUT_VERSION,
    coverage=COVERAGE,
)
