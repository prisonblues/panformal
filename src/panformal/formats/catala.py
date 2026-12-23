"""The Catala writer: the model as a literate Catala program (English dialect, Catala 1.3).

The output is a Markdown file (`.catala_en`) in Catala's literate style: each statement
has a section with its law text, and the Catala code that models it sits beside it.
The whole reading is one scope, `Reading`. Every condition atom is an input of type
`Answer` (`Yes`, `No` or `Unknown`), so a judgement nobody has made yet is `Unknown`,
never a default. Each statement is an output of type `Answer`, computed over those
inputs with Belnap's logic for and, or and not. An override is a Catala `exception`
to the overridden statement's definition. Rules that override each other in a cycle
are definitions of equal priority, so when both apply and neither is defeated from
elsewhere, Catala stops with a conflict error: Belnap `both`, which Catala has as an
error rather than a value. Exact time
bounds and dates become `duration` and `date` outputs. Everything else the model holds
goes in comments, and the coverage table says so. See DECISIONS D10.

The output is deterministic: names are claimed in document order, and a name that
would clash gets a numbered suffix.
"""

import json
import textwrap
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field

from .. import _native
from ..constructs import PRESUMPTION_WORDS
from ..model import cycles
from ..report import ImportLog
from . import Format, Support, Written

OUTPUT_VERSION = "5"
CATALA_VERSION = "1.3.2"
SCOPE = "Reading"
_WIDTH = 88
_INDENT = "  "

# Catala's reserved words: every word of the English keywords in Catala 1.3.2's lexer
# (compiler/surface/lexer_en.cppo.ml), including the words of keywords that are
# phrases (`depends on`, `with pattern`) and the builtins it reads from a name
# (`round`, `number`, `impossible`), and `as` and `external`, which it reads after a
# module directive. Reserving a word that is not a keyword costs only a suffix.
KEYWORDS = frozenset(
    """
    all among and anything as assertion boolean but code_location combine condition
    consequence contains content context data date day decimal declaration decreasing
    definition depends down duration each else empty enumeration equals exception exists
    external false for fulfilled have if impossible in increasing initially input integer
    internal is label let list map match maximum minimum money month not number of on
    optional or order output pattern replace round rule scope sort state structure such
    sum that then to true type under up we with xor year
    """.split()  # noqa: SIM905 (a word list reads better as text)
)
_OWN_NAMES = frozenset(
    {"all_of", "any_of", "one_of", "negation", "kind_of", "party", "answers", "answer"}
)
_CONSTRUCTORS = frozenset({"Answer", "Party", SCOPE, "Yes", "No", "Unknown", "Present", "Absent"})
_KINDS = {
    "obligation": "Obligation",
    "prohibition": "Prohibition",
    "permission": "Permission",
    "right": "Right",
    None: "Constitutive rule",
}
_MODALS = {"obligation": "must", "prohibition": "must not", "permission": "may", "right": "may"}
_DAYS = {"day": 1, "week": 7}
_MAX_INT = 2**62 - 1  # the largest integer Catala reads in a literal (OCaml's max_int)
_DATE_NAMES = {"from_date": "from", "until": "until", "deadline": "due"}
_UNITS = {"day": "day", "week": "day", "month": "month", "year": "year"}

Lookup = Callable[[dict], str]


# Lexical helpers: every piece of model text reaches Catala through one of these.


def clean(text: str) -> str:
    """One line of text: control characters dropped, whitespace runs made one space."""
    controls = {c for c in set(text) if unicodedata.category(c) == "Cc"}
    kept = "".join(" " if c in controls else c for c in text) if controls else text
    return " ".join(kept.split())


def literal(text: str) -> str:
    """A JSON string for `text`, with every control character and every space other
    than a plain space escaped, so a comment holds it exactly on one line. Each
    distinct character is classified once."""
    special = {
        ch for ch in set(text) if ch in '\\"' or (ch != " " and unicodedata.category(ch)[0] in "CZ")
    }
    if not special:
        return f'"{text}"'
    out = ['"']
    for ch in text:
        if ch not in special:
            out.append(ch)
        elif ch in '\\"':
            out.append("\\" + ch)
        else:
            out.append(json.dumps(ch)[1:-1])  # \uXXXX, or \n and the like
    return "".join(out) + '"'


def _words(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    word, words = "", []
    for ch in folded.lower() + " ":
        if ch.isascii() and ch.isalnum():
            word += ch
        elif word:
            words.append(word)
            word = ""
    return words


def snake(text: str, limit: int = 40) -> str:
    """A Catala variable name from text: ASCII words joined by `_`, cut at a word
    boundary near `limit`. It starts with a letter; an empty result is `unnamed`."""
    name = ""
    for word in _words(text):
        candidate = f"{name}_{word}" if name else word
        if name and len(candidate) > limit:
            break
        name = candidate
    if not name:
        return "unnamed"
    return name if name[0].isalpha() else f"v_{name}"


def camel(text: str) -> str:
    """A Catala type or constructor name from text: ASCII words in CamelCase."""
    name = "".join(word[0].upper() + word[1:] for word in _words(text))
    if not name:
        return "Unnamed"
    return name if name[0].isalpha() else f"P{name}"


class Names:
    """Claims unique names in order, so the same input gives the same names."""

    def __init__(self, reserved: frozenset[str]) -> None:
        self._taken: set[str] = set(reserved)

    def claim(self, base: str) -> str:
        name, n = base, 1
        while name in self._taken:
            n += 1
            name = f"{base}_{n}"
        self._taken.add(name)
        return name


def comment(text: str, indent: str = "") -> list[str]:
    """`#` comment lines, wrapped at a fixed width so the output is stable."""
    width = max(_WIDTH - len(indent) - 2, 20)
    lines = textwrap.wrap(clean(text), width, break_long_words=False, break_on_hyphens=False)
    return [f"{indent}# {line}" for line in lines] or [f"{indent}#"]


def _safe_law_text(text: str) -> bool:
    """Whether `text` can be a line of Markdown law text exactly as it is.

    Catala reads a line that starts with `#` as a heading, one that starts with `>`
    as a directive, and ``` as the edge of a code block.
    """
    if any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in set(text)):
        return False
    stripped = text.lstrip()
    return bool(stripped) and stripped[0] not in "#>`" and "```" not in text


# Condition trees as Answer expressions.


def expression(node: dict, name: Lookup) -> str:
    """An Answer expression for a condition tree, on one line."""
    return "".join(render(node, name, None))


def render(node: dict, name: Lookup, indent: str | None) -> list[str]:
    """An Answer expression for a condition tree. With an indent, a call too long for
    one line puts each operand on a line of its own; with None, it is all one line."""
    op = node["op"]
    if op == "atom":
        return [(indent or "") + name(node)]
    children = node["formulas"]
    flat = _call(node, [_operand(c, name, None)[0] for c in children])
    if indent is None or len(indent) + len(flat) <= _WIDTH:
        return [(indent or "") + flat]
    inner = indent + _INDENT
    if op == "neg":
        return [f"{indent}negation of (", *render(children[0], name, inner), f"{indent})"]
    lines = [f"{indent}{_FUNCTIONS[op]} of ["]
    for k, child in enumerate(children):
        operand = _operand(child, name, inner)
        lines += operand[:-1] + [operand[-1] + (";" if k < len(children) - 1 else "")]
    return lines + [f"{indent}]"]


_FUNCTIONS = {"and": "all_of", "or": "any_of", "xor": "one_of"}


def _call(node: dict, operands: list[str]) -> str:
    if node["op"] == "neg":
        return f"negation of {operands[0]}"
    return f"{_FUNCTIONS[node['op']]} of [" + "; ".join(operands) + "]"


def _operand(node: dict, name: Lookup, indent: str | None) -> list[str]:
    """An operand: a call in brackets, so it parses inside a list or after `of`."""
    lines = render(node, name, indent)
    if node["op"] == "atom":
        return lines
    if len(lines) == 1:
        body = lines[0].lstrip()
        return [lines[0][: len(lines[0]) - len(body)] + f"({body})"]
    first = lines[0].lstrip()
    return [lines[0][: len(lines[0]) - len(first)] + "(" + first, *lines[1:-1], lines[-1] + ")"]


# The document context: everything decided once, before any statement is written.


@dataclass
class _Input:
    name: str
    kind: str
    rel: str
    target: str | None
    outcome: str | None
    quotes: list[str] = field(default_factory=list)


@dataclass
class _Output:
    name: str
    type: str
    value: str


@dataclass
class _Var:
    """One statement, or one reading of an ambiguous statement, as scope variables."""

    sid: str
    name: str
    body: dict  # for an ambiguous statement, the statement itself
    primary: str | None = None  # for an ambiguous statement, its primary reading
    scope: str | None = None
    conditions: str | None = None
    requirements: str | None = None
    timing: dict[int, list[_Output]] = field(default_factory=dict)
    parties: list[_Output] = field(default_factory=list)
    applies: str | None = None  # for a statement that overrides another
    unopposed: str | None = None  # for a statement that overrides another in a cycle
    enacted: bool = True  # whether its relations are carried as code


@dataclass
class _Context:
    doc: dict
    names: Names = field(default_factory=lambda: Names(KEYWORDS | _OWN_NAMES))
    labels: Names = field(default_factory=lambda: Names(KEYWORDS | _OWN_NAMES))
    constructors: Names = field(default_factory=lambda: Names(_CONSTRUCTORS))
    var: dict[str, _Var] = field(default_factory=dict)
    party: dict[str, str] = field(default_factory=dict)
    party_label: dict[str, str] = field(default_factory=dict)
    outer: dict[str, str] = field(default_factory=dict)  # a primary reading's statement
    inputs: dict[tuple, _Input] = field(default_factory=dict)
    overriders: dict[str, list[str]] = field(default_factory=dict)
    looped: set[tuple[str, str]] = field(default_factory=set)
    label: dict[tuple[str, str], str] = field(default_factory=dict)

    def label_for(self, sid: str, role: str) -> str:
        key = (sid, role)
        if key not in self.label:
            self.label[key] = self.labels.claim(f"{self.var[sid].name}_{role}")
        return self.label[key]


def _context(doc: dict) -> _Context:
    ctx = _Context(doc)
    for statement in doc["statements"]:
        _claim_statement(ctx, statement)
    for role in doc.get("roles", []):
        ctx.party[role["key"]] = ctx.constructors.claim(camel(role["label"]))
        ctx.party_label[role["key"]] = clean(role["label"])
    for var in list(ctx.var.values()):
        if var.primary is None:
            _claim_parts(ctx, var)
    _relations(ctx)
    return ctx


def _claim_statement(ctx: _Context, statement: dict) -> None:
    sid = statement["key"]
    if "alternatives" not in statement:
        ctx.var[sid] = _Var(sid, ctx.names.claim(snake(sid)), statement)
        return
    primary = next(a["statement"]["key"] for a in statement["alternatives"] if a["primary"])
    ctx.var[sid] = _Var(sid, ctx.names.claim(snake(sid)), statement, primary)
    ctx.outer[primary] = sid
    for alternative in statement["alternatives"]:
        body = alternative["statement"]
        name = ctx.names.claim(snake(body["key"]))
        ctx.var[body["key"]] = _Var(body["key"], name, body, enacted=alternative["primary"])


def _claim_parts(ctx: _Context, var: _Var) -> None:
    body = var.body
    if body.get("scope"):
        var.scope = ctx.names.claim(f"{var.name}_scope")
        _walk_atoms(ctx, body["scope"])
    if body.get("if"):
        var.conditions = ctx.names.claim(f"{var.name}_conditions")
        _walk_atoms(ctx, body["if"])
    for key, suffix in (("bearer", "bearer"), ("auxiliary_party", "counterparty")):
        if body.get(key):
            name = ctx.names.claim(f"{var.name}_{suffix}")
            var.parties.append(_Output(name, "Party", ctx.party[body[key]]))
    guard = _guard(var.sid, body)
    if guard:
        var.requirements = ctx.names.claim(f"{var.name}_requirements")
        _walk_atoms(ctx, guard)
    for j, item in enumerate(body.get("times", [])):
        outputs = []
        duration = _duration(item)
        if duration:
            outputs.append(
                _Output(ctx.names.claim(f"{var.name}_{item['kind']}"), "duration", duration)
            )
        if item.get("date"):
            role = _DATE_NAMES.get(item["kind"], f"{item['kind']}_date")
            name = ctx.names.claim(f"{var.name}_{role}")
            outputs.append(_Output(name, "date", f"|{item['date']}|"))
        if outputs:
            var.timing[j] = outputs


def _walk_atoms(ctx: _Context, node: dict) -> None:
    if node["op"] == "atom":
        _input(ctx, node)
    for child in node.get("formulas", []):
        _walk_atoms(ctx, child)


def _guard(sid: str, body: dict) -> dict | None:
    """What makes the action count: the requirements and any time standard. Every
    statement is an Answer output, so a constitutive one's standard goes there too, and
    the reader, which cannot see the modality, gives each back."""
    parts = [body["requirements"]] if body.get("requirements") else []
    for item in body.get("times", []):
        if item["kind"] == "standard":
            rel = f"{sid} is done {item['paraphrase']}"
            atom = {"op": "atom", "kind": "judgement", "rel": rel}
            if "source" in item:
                atom["source"] = item["source"]
            parts.append(atom)
    if len(parts) < 2:
        return parts[0] if parts else None
    return {"op": "and", "formulas": parts}


def _duration(item: dict) -> str | None:
    """A Catala duration for an exact bound: whole days, weeks, months or years."""
    if _no_duration(item):
        return None
    bound = item["duration"]
    unit = bound["unit_type"]
    return f"{int(bound['numeric_duration']) * _DAYS.get(unit, 1)} {_UNITS[unit]}"


def _no_duration(item: dict) -> str | None:
    """Why a bound is not a duration output, or None when it is one."""
    bound = item.get("duration")
    if not bound:
        return "there is no bound"
    if bound["unit_type"] not in _UNITS:
        return f"Catala has no {bound['unit_type'].replace('_', ' ')}s"
    if not _whole(bound["numeric_duration"]):
        return "it is not a whole number"
    if int(bound["numeric_duration"]) * _DAYS.get(bound["unit_type"], 1) > _MAX_INT:
        return "it is too large for a Catala duration"
    return None


def _input(ctx: _Context, atom: dict) -> str:
    key = (atom["kind"], atom["rel"], atom.get("target"), atom.get("outcome"))
    if key not in ctx.inputs:
        ctx.inputs[key] = _Input(ctx.names.claim(snake(atom["rel"])), *key)
    entry = ctx.inputs[key]
    if "source" in atom:
        note = _source_note(ctx, atom["source"])
        if note not in entry.quotes:
            entry.quotes.append(note)
    return entry.name


def _relations(ctx: _Context) -> None:
    """Who overrides each variable. An override inside a dependency cycle is a conflict."""
    edges: dict[str, list[str]] = {sid: [] for sid in ctx.var}
    for sid, var in ctx.var.items():
        if var.primary:
            edges[sid].append(var.primary)
        if var.primary is not None or not var.enacted:
            continue
        for relation in var.body.get("relations", []):
            target = relation["target"]
            if relation["type"] == "override" and target in ctx.var:
                overrider = _outer(ctx, sid)
                ctx.overriders.setdefault(target, []).append(overrider)
                edges[target].append(overrider)
    group = {member: n for n, members in enumerate(cycles(edges)) for member in members}
    for target, overriders in ctx.overriders.items():
        for overrider in overriders:
            if overrider == target or group.get(overrider, -1) == group.get(target, -2):
                ctx.looped.add((overrider, target))
    for target, overriders in ctx.overriders.items():
        for sid in overriders:
            for need in (sid, ctx.var[sid].primary):
                if need and ctx.var[need].applies is None:
                    ctx.var[need].applies = ctx.names.claim(f"{ctx.var[need].name}_applies")
            var = ctx.var[sid]
            if (sid, target) in ctx.looped and var.unopposed is None:
                var.unopposed = ctx.names.claim(f"{var.name}_unopposed")


def _outer(ctx: _Context, sid: str) -> str:
    """The statement a primary reading belongs to, or the statement itself."""
    return ctx.outer.get(sid, sid)


# Comments: sources and the parts of a statement Catala has no place for.


def _where(ctx: _Context, link: dict) -> str:
    ref_id, system = link.get("ref_id"), link["system_source"]
    if system == ctx.doc["primary_source"]["same_as"]:
        return ref_id or system
    return f"{ref_id} of {system}" if ref_id else system


def _source_note(ctx: _Context, link: dict) -> str:
    note = _where(ctx, link)
    if "quote" in link:
        note += f": {literal(link['quote'])}"
    return note


def _quote_lines(text: str, indent: str) -> list[str]:
    """A note that holds a quote: one unwrapped line, so the quote survives exactly."""
    return [f"{indent}# {text}"]


def _party_name(ctx: _Context, pid: str) -> str:
    return f"the {ctx.party_label[pid]} ({ctx.party[pid]})"


def _about(ctx: _Context, var: _Var) -> list[str]:
    body = var.body
    kind = body["modality"]
    action = clean(body["action"]["text"])
    if kind in _MODALS and body["bearer"]:
        text = f"{_KINDS[kind]}: {_party_name(ctx, body['bearer'])} {_MODALS[kind]} {action}."
    elif kind in _MODALS:
        text = f"{_KINDS[kind]}, with no stated bearer: {_MODALS[kind]} {action}."
    else:
        bearer = f" Bearer: {_party_name(ctx, body['bearer'])}." if body["bearer"] else ""
        text = f"{_KINDS[kind]}: {action}.{bearer}"
    lines = comment(f"{text} `{var.name}` says whether it holds.")
    if kind == "right":
        lines += comment("Catala has no rights: this is the answer to whether the right holds.")
    if body.get("paraphrase"):
        lines += comment(f"As drafted: “{clean(body['paraphrase'])}”.")
    if presumption := body.get("presumption"):
        words = PRESUMPTION_WORDS[presumption["kind"]]
        if presumption.get("burden"):
            words += f" It is for {_party_name(ctx, presumption['burden'])} to prove it."
        lines += comment(words)
        if "source" in presumption:
            note = _source_note(ctx, presumption["source"])
            lines += _quote_lines(f"Presumption from {note}", "")
    if body.get("auxiliary_party"):
        lines += comment(f"Owed to {_party_name(ctx, body['auxiliary_party'])}.")
    if body.get("object"):
        lines += comment(f"Object: “{clean(body['object']['text'])}”.")
    for part in ("action", "object"):
        if body.get(part) and "source" in body[part]:
            note = _source_note(ctx, body[part]["source"])
            lines += _quote_lines(f"{part.capitalize()} from {note}", "")
    return lines + _about_more(ctx, var)


def _about_more(ctx: _Context, var: _Var) -> list[str]:
    body = var.body
    lines = []
    if body.get("scope"):
        lines += comment("Outside its scope it is Unknown, whatever its conditions say.")
    if body.get("if"):
        closed = body.get("closed")
        how = (
            "closed (necessary as well as sufficient): when they fail it does not hold"
            if closed
            else "an open list: when they fail it is Unknown, not No"
        )
        lines += comment(f"Its conditions are {how}.")
    for j, item in enumerate(body.get("times", [])):
        lines += _timing_note(ctx, var, j, item)
    for relation in body.get("relations", []):
        lines += _relation_note(ctx, var, relation)
    lines += _jurisdiction(body.get("jurisdiction"))
    return lines


def _jurisdiction(iri: str | None) -> list[str]:
    return comment(f"Jurisdiction: {iri}.") if iri else []


def _timing_note(ctx: _Context, var: _Var, j: int, item: dict) -> list[str]:
    parts = [f"Timing ({item['kind']}): “{clean(item['paraphrase'])}”"]
    bound = item.get("duration")
    if bound:
        unit = bound["unit_type"].replace("_", " ") + (
            "" if bound["numeric_duration"] == 1 else "s"
        )
        amount = f"{_number(bound['numeric_duration'])} {unit}"
        parts.append(f"bound {item['comparator']} {amount}" if item.get("comparator") else amount)
    else:
        parts.append(f"no bound: {clean(item['comment']).rstrip('.')}")
    for key, label in (
        ("has_beginning", "runs from"),
        ("beginnings", "that is"),
        ("conforms_to", "counted under"),
        ("qualifier", "qualified by"),
        ("date", "date"),
    ):
        if item.get(key):
            value = item[key]
            if key == "beginnings":
                value = _beginnings(value)
            elif key in ("has_beginning", "qualifier"):
                value = f"“{clean(value)}”"
            parts.append(f"{label} {value}")
    why = item.get("duration") and _no_duration(item)
    if why:
        parts.append(f"not a duration output, as {why}")
    parts.append(_timing_carried(ctx, var, j, item))
    lines = comment("; ".join(parts) + ".")
    if "source" in item:
        lines += _quote_lines("Timing from " + _source_note(ctx, item["source"]), "")
    return lines


def _beginnings(value: dict) -> str:
    """The events a period runs from the latest or earliest of, for a comment."""
    events = ", ".join(f"“{clean(event)}”" for event in value["events"])
    return f"the {value['op']} of {events}"


def _timing_carried(ctx: _Context, var: _Var, j: int, item: dict) -> str:
    carried = [f"`{t.name}`" for t in var.timing.get(j, [])]
    if item["kind"] == "standard" and var.requirements:
        carried.append(f"a judgement input in `{var.requirements}`")
    if not carried:
        return "carried in this comment only"
    return "carried as " + " and ".join(carried)


def _whole(value: float) -> bool:
    """Whether a JSON number is a whole number; a huge integer is never made a float."""
    return isinstance(value, int) or value.is_integer()


def _number(value: float) -> str:
    return str(int(value)) if _whole(value) else repr(value)


def _relation_note(ctx: _Context, var: _Var, relation: dict) -> list[str]:
    target = relation["target"]
    basis = "inferred by the reading" if relation["inferred"] else "stated in the text"
    name = f"`{ctx.var[target].name}`" if target in ctx.var else target
    kind = "Overrides" if relation["type"] == "override" else "Reparation for"
    if target not in ctx.var:
        how = "it is outside this document, so only this comment carries it"
    elif relation["type"] == "reparation":
        how = "Catala has no breach of a duty to hang it on, so only this comment carries it"
    elif not var.enacted:
        how = "it belongs to a reading that is not the primary one, so only this comment carries it"
    elif (_outer(ctx, var.sid), target) in ctx.looped:
        how = (
            f"the overrides form a cycle. In the section of {name}, an exception gives No "
            "when this statement applies and nothing in the cycle that could override it "
            "applies; when something could, a definition of equal priority says No, and "
            "Catala stops with a conflict error (Belnap both)"
        )
    else:
        how = f"an exception to {name}, written in its section"
    lines = comment(f"{kind} {name} ({basis}): {how}.")
    if "source" in relation:
        lines += _quote_lines("Relation from " + _source_note(ctx, relation["source"]), "")
    return lines


# Definitions.


def _own_yes(ctx: _Context, sid: str) -> str | None:
    """A boolean that holds when the variable's own definition says Yes; None if always."""
    var = ctx.var[sid]
    if var.primary is not None:
        return f"{ctx.var[var.primary].name} = Yes"
    own = [f"{name} = Yes" for name in (var.scope, var.conditions) if name]
    return " and ".join(own) if own else None


def _applies(ctx: _Context, var: _Var) -> list[str]:
    """Whether the statement's conditions are met and nothing outside its own override
    cycle overrides it: what an override tests. It never depends on a statement in a
    cycle with it, so Catala sees no dependency cycle."""
    parts = [ctx.var[var.primary].applies] if var.primary else [var.scope, var.conditions]
    plain = _plain(ctx, var)
    if plain:
        parts.append(
            f"negation of ({_any(plain)})" if len(plain) > 1 else f"negation of {plain[0]}"
        )
    parts = [part for part in parts if part]
    value = (
        "Yes"
        if not parts
        else parts[0]
        if len(parts) == 1
        else "all_of of [" + "; ".join(parts) + "]"
    )
    lines = ["", *_equals(var.applies, [value])]
    if var.unopposed:
        rivals = [ctx.var[o].applies for o in _rivals(ctx, var.sid)]
        value = f"all_of of [{var.applies}; negation of {_operand_of(rivals)}]"
        lines += _equals(var.unopposed, [value])
    return lines


def _rivals(ctx: _Context, sid: str) -> list[str]:
    """The statements in a cycle with this one that override it or its primary reading."""
    found: list[str] = []
    for target in (sid, ctx.var[sid].primary):
        for o in ctx.overriders.get(target or "", []):
            if (o, target) in ctx.looped and o not in found:
                found.append(o)
    return found


def _operand_of(answers: list[str]) -> str:
    """`_any` of the answers, in brackets when it is a call."""
    return answers[0] if len(answers) == 1 else f"({_any(answers)})"


def _plain(ctx: _Context, var: _Var) -> list[str]:
    """What the overriders that are not in a cycle with this statement answer."""
    overriders = ctx.overriders.get(var.sid, [])
    return [ctx.var[o].applies for o in overriders if (o, var.sid) not in ctx.looped]


def _looped(ctx: _Context, var: _Var) -> list[str]:
    """The overriders that are in a cycle with this statement."""
    return [o for o in ctx.overriders.get(var.sid, []) if (o, var.sid) in ctx.looped]


def _definition(head: str, condition: str | None, value: str) -> list[str]:
    if condition is None:
        return [f"{_INDENT}{head} equals {value}"]
    # A comparison stays on one line: the wrap never splits `x = Yes`.
    first, *rest = textwrap.wrap(
        f"under condition {condition}".replace(" = ", "\0=\0"),
        _WIDTH - len(_INDENT * 2),
        break_long_words=False,
        break_on_hyphens=False,
    )
    return [
        f"{_INDENT}{head}",
        f"{_INDENT * 2}{first}".replace("\0", " "),
        *[f"{_INDENT * 3}{line}".replace("\0", " ") for line in rest],
        f"{_INDENT * 2}consequence equals {value}",
    ]


def _opens(var: _Var) -> bool:
    """Whether the variable has a base of Unknown and its answer as an exception: open
    conditions, or a scope, outside which it is Unknown even when closed."""
    return bool(var.scope) or (bool(var.conditions) and not var.body.get("closed"))


def _holds_head(ctx: _Context, var: _Var) -> str:
    """The label (and base) of the definitions that give the variable its own answer."""
    head = f"label {ctx.label_for(var.sid, 'holds')}"
    if _opens(var):
        head += f" exception {ctx.label_for(var.sid, 'open')}"
    return f"{head} definition {var.name}"


def _own(ctx: _Context, var: _Var) -> list[str]:
    """The variable's own definitions, before any override."""
    head = _holds_head(ctx, var)
    if var.primary is not None:
        return _definition(head, None, ctx.var[var.primary].name)
    if not var.conditions and not var.scope:
        return _definition(head, None, "Yes")
    if not _opens(var):
        return _definition(head, None, var.conditions)
    base = f"label {ctx.label_for(var.sid, 'open')} definition {var.name}"
    closed = var.conditions and var.body.get("closed")
    if closed:  # closed within the scope: the conditions' answer, where the scope is Yes
        own = _definition(head, f"{var.scope} = Yes", var.conditions)
    else:
        own = _definition(head, _own_yes(ctx, var.sid), "Yes")
    return [*_definition(base, None, "Unknown"), "", *own]


def _conflicts(ctx: _Context, var: _Var) -> list[str]:
    """For each override in a cycle, a definition of equal priority that says No."""
    lines = []
    own = _own_yes(ctx, var.sid)
    for overrider in _looped(ctx, var):
        test = f"{ctx.var[overrider].applies} = Yes"
        note = (
            f"Overridden by `{ctx.var[overrider].name}` in a cycle: a conflict when it "
            "applies but something in the cycle could override it in turn."
        )
        lines += ["", *comment(note, _INDENT)]
        lines += _definition(_holds_head(ctx, var), f"{own} and {test}" if own else test, "No")
    return lines


def _overrides(ctx: _Context, var: _Var) -> list[str]:
    """Exceptions to the statement's own answer. An overrider outside any cycle with it
    gives No when it applies. One in a cycle gives No only when it is unopposed: it
    applies and nothing in the cycle that could override it applies."""
    overriders = ctx.overriders.get(var.sid, [])
    if not overriders:
        return []
    looped = _looped(ctx, var)
    sure = _plain(ctx, var) + [ctx.var[o].unopposed for o in looped]
    head = (
        f"label {ctx.label_for(var.sid, 'overridden')} exception "
        f"{ctx.label_for(var.sid, 'holds')} definition {var.name}"
    )
    names = ", ".join(f"`{ctx.var[o].name}`" for o in dict.fromkeys(overriders))
    sure_note = " (one in a cycle with it must be unopposed)" if looped else ""
    note = f"Overridden by {names}: No when an overrider surely applies{sure_note}."
    lines = ["", *comment(note, _INDENT)]
    lines += _definition(head, f"{_any(sure)} = Yes", "No") + [""]
    unknown = f"{_any(sure)} = Unknown"
    if looped:
        maybe = _plain(ctx, var) + [ctx.var[o].applies for o in looped]
        unknown = f"({unknown} or {_any(maybe)} = Unknown)"
    own = _own_yes(ctx, var.sid)
    lines += comment("An override that is still Unknown turns a Yes into Unknown.", _INDENT)
    return lines + _definition(head, f"{unknown} and {own}" if own else unknown, "Unknown")


def _any(answers: list[str]) -> str:
    return answers[0] if len(answers) == 1 else "any_of of [" + "; ".join(answers) + "]"


def _equals(name: str, value: list[str]) -> list[str]:
    """`definition name equals value`, on one line when it fits."""
    head = f"{_INDENT}definition {name} equals"
    if len(value) == 1 and len(head) + len(value[0].lstrip()) < _WIDTH:
        return [f"{head} {value[0].lstrip()}"]
    return [head, *[_INDENT * 2 + line.lstrip() if len(value) == 1 else line for line in value]]


def _code(ctx: _Context, var: _Var, notes: list[str]) -> str:
    """The code block for one variable: its notes, then its definitions."""
    lines = ["```catala", *notes, f"scope {SCOPE}:"]
    name = lambda a: _input(ctx, a)  # noqa: E731
    for tree, output in ((var.body.get("scope"), var.scope), (var.body.get("if"), var.conditions)):
        if output:
            lines += _equals(output, render(tree, name, _INDENT * 2))
            lines.append("")
    lines += _own(ctx, var) + _conflicts(ctx, var) + _overrides(ctx, var)
    if var.applies:
        lines += _applies(ctx, var)
    if var.requirements:
        lines += [
            "",
            *_equals(var.requirements, render(_guard(var.sid, var.body), name, _INDENT * 2)),
        ]
    for outputs in [var.parties, *var.timing.values()]:
        if outputs:
            lines += [""] + [f"{_INDENT}definition {t.name} equals {t.value}" for t in outputs]
    return "\n".join(lines + ["```"])


def _law_text(ctx: _Context, link: dict) -> tuple[list[str], list[str]]:
    """Markdown law text for a source link, and a note for the code if it is not exact."""
    quote = link.get("quote")
    if quote is None:
        return [f"(No quote: the reading cites {clean(_where(ctx, link))}.)"], []
    if _safe_law_text(quote):
        return [quote], []
    return [f"“{clean(quote)}”"], _quote_lines(f"The law text exactly: {literal(quote)}", "")


def _section(ctx: _Context, var: _Var, link: dict, notes: list[str]) -> list[str]:
    """The law text, then the code block, for one variable."""
    text, exact = _law_text(ctx, link)
    notes = exact + notes
    return [*text, "", _code(ctx, var, notes)]


def _heading(ctx: _Context, sid: str, link: dict, level: str) -> str:
    return f"{level} {clean(_where(ctx, link))} ({clean(sid)})"


def _statement(ctx: _Context, statement: dict) -> str:
    var, link = ctx.var[statement["key"]], statement["source"]
    lines = [_heading(ctx, var.sid, link, "##"), ""]
    if "alternatives" not in statement:
        return "\n".join(lines + _section(ctx, var, link, _about(ctx, var))) + "\n"
    primary = ctx.var[var.primary].name
    notes = comment(
        f"The text is ambiguous. Each reading is written below, and `{var.name}` takes "
        f"the answer of the primary reading, `{primary}`."
    )
    lines += _section(ctx, var, link, notes + _jurisdiction(statement.get("jurisdiction")))
    for k, alt in enumerate(statement["alternatives"], 1):
        inner, alt_link = ctx.var[alt["statement"]["key"]], alt["statement"]["source"]
        status = "primary" if alt["primary"] else "an alternative"
        lines += [
            "",
            _heading(ctx, inner.sid, alt_link, "###"),
            "",
            f"Reading r{k} ({status}). Question: {clean(statement['question'])}"
            f" Answer: {clean(alt['answer'])}",
            "",
            *_section(ctx, inner, alt_link, _about(ctx, inner)),
        ]
    return "\n".join(lines) + "\n"


# Document sections.


_PRELUDE = """\
```catala
## An answer to a question of fact or judgement, or whether a statement holds.
## Unknown is Belnap's neither: nobody has answered yet. Belnap's both is not a
## value: it is the conflict error Catala raises when two definitions of equal
## priority apply at once.
declaration enumeration Answer:
  -- Yes
  -- No
  -- Unknown

## Belnap's and: No if any answer is No, else Unknown if any is Unknown, else Yes.
declaration all_of content Answer
  depends on answers content list of Answer
  equals
    if answers contains No then No
    else if answers contains Unknown then Unknown
    else Yes

## Belnap's or: Yes if any answer is Yes, else Unknown if any is Unknown, else No.
declaration any_of content Answer
  depends on answers content list of Answer
  equals
    if answers contains Yes then Yes
    else if answers contains Unknown then Unknown
    else No

## Belnap's not: swaps Yes and No and leaves Unknown alone.
declaration negation content Answer
  depends on answer content Answer
  equals
    match answer with pattern
    -- Yes: No
    -- No: Yes
    -- Unknown: Unknown
```
"""


_ONE_OF = """\
## Exclusive disjunction: Yes if one answer is Yes and the rest are No,
## No if at least two are Yes or all are No, else Unknown.
declaration one_of content Answer
  depends on answers content list of Answer
  equals
    if (number of (list of a among answers such that a = Yes)) >= 2 then No
    else if answers contains Unknown then Unknown
    else if (number of (list of a among answers such that a = Yes)) = 1 then Yes
    else No"""


def _formula_has_xor(node: dict | None) -> bool:
    if not node:
        return False
    if node["op"] == "xor":
        return True
    return any(_formula_has_xor(c) for c in node.get("formulas", []))


def _doc_has_xor(doc: dict) -> bool:
    def _stmt(s: dict) -> bool:
        if "alternatives" in s:
            return any(_stmt(a["statement"]) for a in s["alternatives"])
        return any(_formula_has_xor(s.get(f)) for f in ("scope", "if", "requirements"))

    return any(_stmt(s) for s in doc.get("statements", []))


def _prelude_for(doc: dict) -> str:
    prelude = _PRELUDE.rstrip("\n")
    if not _doc_has_xor(doc):
        return prelude
    return prelude.removesuffix("\n```") + "\n\n" + _ONE_OF + "\n```"


def _header(doc: dict) -> str:
    source = doc["primary_source"]
    title = clean(source.get("title", "")) or clean(source["same_as"])
    described = [source["same_as"], source.get("version_date", ""), source.get("language", "")]
    lines = [
        f"# {title}",
        "",
        f"Source: {clean(', '.join(part for part in described if part))}.",
        "",
        f"Written by panformal's Catala writer (output version {OUTPUT_VERSION}) for "
        f"Catala {CATALA_VERSION}. It is a model of one reading of the text, and proves "
        "nothing about the law. Each condition is an input that a person or a fact "
        "supplies as Yes, No or Unknown; nothing is assumed. Each statement is an output "
        "that says whether it holds.",
    ]
    return "\n".join(lines) + "\n"


def _declarations(ctx: _Context) -> str:
    lines = ["## Declarations", "", _prelude_for(ctx.doc)]
    parties = _parties(ctx)
    if parties:
        lines += ["", "```catala", *parties, "```"]
    terms, scope = _terms(ctx), _scope(ctx)
    rest = terms + [""] + scope if terms and scope else terms + scope
    if rest:
        lines += ["", "```catala", *rest, "```"]
    return "\n".join(lines) + "\n"


def _parties(ctx: _Context) -> list[str]:
    """The Party enumeration, and `kind_of`, which names every party: Catala warns
    about a constructor that nothing uses."""
    roles = ctx.doc.get("roles", [])
    if not roles:
        return []
    lines = ["## The parties the rules name.", "declaration enumeration Party:"]
    for role in roles:
        lines.append(f"{_INDENT}-- {ctx.party[role['key']]}  # id: {literal(role['key'])}")
        if role.get("source"):
            note = "Defined in " + _source_note(ctx, role["source"])
            lines += _quote_lines(note, _INDENT)
    lines += [
        "",
        "## The party a party is a kind of, if any.",
        "declaration kind_of content optional of Party",
        "  depends on party content Party",
        "  equals",
        "    match party with pattern",
    ]
    for role in roles:
        parent = ctx.party.get(role.get("sub_class_of") or "")
        value = f"Present content {parent}" if parent else "Absent"
        lines.append(f"    -- {ctx.party[role['key']]}: {value}")
    return lines


def _terms(ctx: _Context) -> list[str]:
    terms = ctx.doc.get("terms", [])
    if not terms:
        return []
    lines = comment("Catala has no defined terms, so they are listed here.")
    for term in terms:
        lines += comment(f"Term “{clean(term['label'])}” (id {term['key']}).")
        for key, label in (("is_defined_by", "Defined in"), ("source", "Used in")):
            if term.get(key):
                lines += _quote_lines(f"{label} " + _source_note(ctx, term[key]), "")
    return lines


_DESC = {
    "fact": "A fact: a supplied fact decides it.",
    "judgement": "A judgement: an open-textured standard a person decides.",
}


def _scope(ctx: _Context) -> list[str]:
    lines = [f"declaration scope {SCOPE}:"]
    for entry in ctx.inputs.values():
        if entry.kind == "holds":
            target = ctx.var.get(entry.target or "")
            ref = f"`{target.name}`" if target else entry.target
            ended = f" ({entry.outcome})" if entry.outcome else ""
            desc = f"A reference: decided by {ref}{ended}, supplied here."
        else:
            desc = _DESC[entry.kind]
        lines += [f"  ## {desc}", f"  ## {literal(entry.rel)}"]
        lines += [f"  ## From {quote}" for quote in entry.quotes]
        lines.append(f"  input {entry.name} content Answer")
    for var in ctx.var.values():
        lines += _variables(var)
    return lines if ctx.var else []


def _variables(var: _Var) -> list[str]:
    lines = [f"  ## Whether {literal(var.sid)} holds."]
    if var.body.get("description"):
        lines.append(f"  ## {literal(var.body['description'])}")
    lines.append(f"  output {var.name} content Answer")
    internal = (var.scope, var.conditions, var.applies, var.unopposed)
    lines += [f"  internal {name} content Answer" for name in internal if name]
    if var.requirements:
        lines += [
            f"  ## Whether what was done meets what {literal(var.sid)} requires.",
            f"  output {var.requirements} content Answer",
        ]
    for outputs in [var.parties, *var.timing.values()]:
        lines += [f"  output {t.name} content {t.type}" for t in outputs]
    return lines


def read(text: str, log: ImportLog) -> dict:
    """panformal's Catala reader (catala_read), imported when first used."""
    from .catala_read import read as read_catala

    return read_catala(text, log)


def write(doc: dict) -> Written:
    if "ruleml" in doc:
        from .legalruleml._structure import unsupported

        raise unsupported(doc, "catala")
    if result := _native.write(doc, "catala"):
        return result
    return _write_python(doc)


def names(doc: dict) -> _Context:
    """The names the writer gives a document's statements and inputs."""
    return _context(doc)


def _write_python(doc: dict) -> Written:
    ctx = _context(doc)
    fragments = {s["key"]: _statement(ctx, s) for s in doc["statements"]}
    sections = [_header(doc), _declarations(ctx)]
    text = "\n".join([*sections, *fragments.values()])
    return Written(text=text, fragments=fragments)


COVERAGE = {
    "base": Support("none", "Catala has no place for the reading's own IRI"),
    "legal_source": Support("partial", "the Markdown title and a line of prose under it"),
    "role": Support(
        "partial",
        "a constructor of the Party enumeration, named from its label; its id in a comment",
    ),
    "role.sub_class_of": Support(
        "partial",
        "the `kind_of` function maps a party to its parent's constructor, named from the "
        "parent's label; the parent's id is a comment, so the link comes back naming the "
        "key the reader makes of that constructor",
    ),
    "role.source": Support("partial", "a comment under the party's constructor"),
    "term": Support("partial", "Catala has no defined terms; listed in comments"),
    "term.defined_by": Support("partial", "a comment"),
    "obligation": Support(
        "partial", "an Answer output that says whether the duty holds; `must` in a comment"
    ),
    "prohibition": Support(
        "partial",
        "an Answer output that says whether the prohibition holds; `must not` in a comment",
    ),
    "permission": Support(
        "partial", "an Answer output that says whether the permission holds; `may` in a comment"
    ),
    "right": Support(
        "partial",
        "Catala has no rights: an Answer output that says whether it holds, and a comment",
    ),
    "constitutive_statement": Support(
        "full", "an Answer output defined by the statement's conditions"
    ),
    "description": Support("full", "a line of the output's docstring, as a JSON string"),
    "paraphrase": Support("partial", "a comment"),
    "bearer": Support(
        "partial", "a `<statement>_bearer` output of type Party; the party's id is a comment"
    ),
    "presumption": Support("partial", "a comment"),
    "presumption.burden": Support("partial", "a comment"),
    "no_bearer": Support("partial", "no bearer output, and a comment"),
    "action": Support(
        "partial", "the output is named after the statement's key; the action's words are a comment"
    ),
    "object": Support("partial", "a comment"),
    "auxiliary_party": Support(
        "partial",
        "a `<statement>_counterparty` output of type Party; the party's id is a comment",
    ),
    "rule.scope": Support(
        "full",
        "a `<statement>_scope` variable; the statement is Unknown unless the scope is Yes",
    ),
    "rule.if": Support(
        "full",
        "a `<statement>_conditions` variable that evaluates the tree in Belnap's logic "
        "(all_of, any_of and negation over Answer); Unknown is neither. An open list "
        "gives Unknown when it fails, from a base definition of Unknown and an exception "
        "that gives Yes",
    ),
    "neg": Support("full", "negation, which swaps Yes and No and keeps Unknown"),
    "fact": Support(
        "full",
        "an `input` of type Answer, named from its text, with its exact words and quotes "
        "in its doc comment",
    ),
    "judgement": Support(
        "full",
        "an `input` of type Answer, never a default: Unknown until a person answers; its "
        "exact words and quotes in its doc comment",
    ),
    "holds": Support(
        "partial", "an `input` of type Answer whose doc comment names the provision; not linked"
    ),
    "outcome": Support("full", "in brackets after the provision, in the input's docstring"),
    "rule.closed": Support(
        "full",
        "closed: the statement is its conditions' answer, so it can be No; with a scope, "
        "only where the scope is Yes",
    ),
    "requirements": Support(
        "partial",
        "a `<statement>_requirements` output that evaluates the tree over inputs; it also "
        "holds any time standard, as the judgement `<statement> is done <words>`",
    ),
    "time.deadline": Support(
        "partial", "a duration output when the bound is exact; the rest in a comment"
    ),
    "time.standard": Support(
        "partial",
        "a judgement input in the statement's requirements, read back as the standard's "
        "words; its reason is a comment",
    ),
    "time.period": Support("partial", "a duration output when the bound is exact, and a comment"),
    "time.recurring": Support(
        "partial", "a duration output for the interval when exact, and a comment"
    ),
    "time.from_date": Support(
        "partial", "a date output when the text states a date, and a comment"
    ),
    "time.until": Support("partial", "a date output when the text states a date, and a comment"),
    "time.duration": Support(
        "partial",
        "a `duration` output for whole days, weeks (as days), months and years; Catala has "
        "no hours or working days, so those, fractions, a number too large for Catala and "
        "the comparator are comments that say why",
    ),
    "time.has_beginning": Support("partial", "a comment"),
    "time.beginnings": Support("partial", "a comment"),
    "time.conforms_to": Support("partial", "a comment"),
    "time.qualifier": Support("partial", "a comment"),
    "time.date": Support("full", "a `date` output, `|YYYY-MM-DD|`"),
    "override": Support(
        "partial",
        "a Catala exception to the overridden statement: No when the overriding statement "
        "applies (its conditions are met and nothing overrides it), Unknown when that is "
        "Unknown. In a cycle of overrides, an overrider that applies but that something in "
        "the cycle could override is a definition of equal priority, so Catala stops with "
        "a conflict error (Belnap both). In a cycle of four or more, or in cycles that "
        "share statements, that can happen where the text has an answer. A target outside "
        "the document, or an override from a reading that is not the primary one, is a "
        "comment",
    ),
    "reparation": Support("partial", "a comment; Catala has no breach of a duty"),
    "inferred": Support("partial", "a comment"),
    "external_rule": Support("partial", "a comment; a scope cannot name another document's rule"),
    "alternatives": Support(
        "partial",
        "every reading is its own output, and the statement takes the primary reading's "
        "answer; question and answer are prose beside the code",
    ),
    "association": Support(
        "partial",
        "a statement's quote is the law text in the Markdown, exactly as quoted; other "
        "quotes are exact JSON strings in comments and docstrings, which a reader can "
        "give back only for a part the code carries",
    ),
    "jurisdiction": Support("partial", "a comment"),
}

FORMAT = Format(
    name="catala",
    description=f"Catala (English, version {CATALA_VERSION}): a literate scope over Answer inputs",
    extensions=(".catala_en",),
    reader=read,
    writer=write,
    output_version=OUTPUT_VERSION,
    coverage=COVERAGE,
)
