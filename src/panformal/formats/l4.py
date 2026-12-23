"""The L4 writer: the internal model as L4 rules (legalese/l4-ide, checked with L4 1.6).

Obligations, prohibitions and permissions become regulative rules
(`PARTY … MUST/SHANT/MAY … WITHIN … LEST …`) of type `DEONTIC Party Action`.
Constitutive statements become `DECIDE … IF` rules. Every condition atom becomes an
`ASSUME` input: a value supplied from outside, never a default, so a rule that needs an
input nobody gave stops evaluating instead of guessing. An override is tested before the
overridden rule's own conditions, and an overridden rule gives a definite no. A rule
with a scope then tests it, and outside it REFUSEs, even when its conditions are closed. Rules that
override each other in a cycle give no answer when both apply ("conflict"). Reparations
between regulative rules become `LEST` clauses. Quotes, provenance and anything else L4
has no place for go in comments, and the coverage table says so. Each statement, and the
document's primary source, roles and terms, are also written whole as JSON in a
`-- panformal-model:` comment, so panformal's L4 reader can give back the exact model.

The output is deterministic: names are claimed in document order, and a name that
would clash gets a numbered suffix.
"""

import json
import re
import textwrap
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from .. import _native
from ..constructs import PRESUMPTION_WORDS
from ..model import cycles
from ..report import ImportLog
from . import Format, Modules, Support, Written

OUTPUT_VERSION = "8"
L4_VERSION = "1.6"
_WIDTH = 88
_MODALS = {"obligation": "MUST", "prohibition": "SHANT", "permission": "MAY", "right": "MAY"}
_PLACEHOLDER = "no stated bearer"
# L4's own boolean constants: a quoted name that matches one is ambiguous.
_RESERVED = frozenset({"TRUE", "FALSE"})
# Unicode's control characters (category Cc): exactly U+0000 to U+001F and U+007F to U+009F.
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f]")


# Lexical helpers: every piece of model text reaches L4 through one of these.


def clean(text: str) -> str:
    """One line of text: control characters dropped, whitespace runs made one space."""
    kept = _CONTROL.sub(" ", text)
    return " ".join(kept.split())


def ident(text: str) -> str:
    """A quoted L4 identifier. Backquotes cannot appear inside one, so they become '."""
    return f"`{clean(text).replace('`', chr(39)) or 'unnamed'}`"


def string(text: str) -> str:
    """An L4 string literal."""
    return '"' + clean(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def nlg(text: str) -> str:
    """Text for an @nlg annotation, where % and ] are special."""
    return clean(text).replace("\\", "\\\\").replace("%", "\\%").replace("]", "\\]")


def model_comment(value: dict) -> str:
    """The model as JSON on one comment line, for panformal's reader. Only ASCII, so no
    invisible character hides in it."""
    return "-- panformal-model: " + json.dumps(value, ensure_ascii=True)


def comment(text: str, indent: str = "") -> list[str]:
    """Line comments, wrapped at a fixed width so the output is stable."""
    width = max(_WIDTH - len(indent) - 3, 20)
    lines = textwrap.wrap(clean(text), width, break_long_words=False, break_on_hyphens=False)
    return [f"{indent}-- {line}" for line in lines] or [f"{indent}--"]


class Names:
    """Claims unique L4 identifiers in order, so the same input gives the same names."""

    def __init__(self) -> None:
        self._taken: set[str] = set(_RESERVED)

    def claim(self, text: str) -> str:
        base = ident(text)[1:-1]
        name, n = base, 1
        while name in self._taken:
            n += 1
            name = f"{base} ({n})"
        self._taken.add(name)
        return f"`{name}`"


# Condition trees. The top level goes one operand to a line; anything nested goes on
# one line in brackets. L4's linter warns when an AND group and an OR group start in
# the same column, so a top level that holds a group of its own operator, beside
# groups of the other, is written on one line instead.

Lookup = Callable[[dict], str]


def expression(node: dict, name: Lookup) -> list[str]:
    """An L4 boolean expression for a condition tree, one line per top-level operand."""
    if node["op"] not in ("and", "or"):
        return [inline(node, name)]
    if len(node["formulas"]) == 1:
        return expression(node["formulas"][0], name)
    groups = {
        c["op"] for c in node["formulas"] if c["op"] in ("and", "or") and len(c["formulas"]) > 1
    }
    if len(groups) > 1:
        return [inline(node, name)]
    word = "AND " if node["op"] == "and" else "OR  "
    return [
        ("    " if i == 0 else word) + inline(child, name)
        for i, child in enumerate(node["formulas"])
    ]


def inline(node: dict, name: Lookup) -> str:
    """A condition tree on one line, with every group and every NOT in brackets."""
    op = node["op"]
    if op == "atom":
        return name(node)
    if op == "name":
        return node["name"]
    if op == "neg":
        return f"(NOT {inline(node['formulas'][0], name)})"
    if op == "xor":
        rendered = [inline(c, name) for c in node["formulas"]]
        if len(rendered) == 1:
            return rendered[0]
        at_least_one = "(" + " OR ".join(rendered) + ")"
        pairs = [
            f"(NOT ({rendered[i]} AND {rendered[j]}))"
            for i in range(len(rendered))
            for j in range(i + 1, len(rendered))
        ]
        return "(" + " AND ".join([at_least_one, *pairs]) + ")"
    if len(node["formulas"]) == 1:
        return inline(node["formulas"][0], name)
    return "(" + f" {op.upper()} ".join(inline(c, name) for c in node["formulas"]) + ")"


def _block(head: str, lines: list[str], indent: str) -> list[str]:
    """`head` followed by an expression, the expression's later lines aligned under it."""
    pad = " " * len(head)
    return [indent + head + lines[0]] + [indent + pad + line for line in lines[1:]]


# The document context: everything decided once, before any statement is written.


@dataclass
class _Input:
    name: str
    kind: str
    text: str
    ref: str | None
    outcome: str | None
    quotes: list[str] = field(default_factory=list)


@dataclass
class _Context:
    doc: dict
    names: Names = field(default_factory=Names)
    rule: dict[str, str] = field(default_factory=dict)
    applies: dict[str, str] = field(default_factory=dict)
    scope: dict[str, str] = field(default_factory=dict)
    body: dict[str, dict] = field(default_factory=dict)
    outer: dict[str, str] = field(default_factory=dict)
    overridden_by: dict[str, list[str]] = field(default_factory=dict)
    conflicts: dict[str, list[str]] = field(default_factory=dict)
    overrides: set[str] = field(default_factory=set)
    repaired_by: dict[str, list[str]] = field(default_factory=dict)
    party: dict[str, str] = field(default_factory=dict)
    placeholder: str = ""
    actions: dict[str, str] = field(default_factory=dict)
    inputs: dict[tuple, _Input] = field(default_factory=dict)
    unwritten: dict[str, str] = field(default_factory=dict)

    def local(self, target: str) -> str | None:
        """The top-level statement key a relation or reference target names, if written.

        A target that is a reading the writer does not carry is not local.
        """
        return self.outer.get(target)


def _primary(statement: dict) -> dict:
    if "alternatives" not in statement:
        return statement
    return next(a["statement"] for a in statement["alternatives"] if a["primary"])


def _context(doc: dict) -> _Context:
    ctx = _Context(doc)
    for statement in doc["statements"]:
        sid, body = statement["key"], _primary(statement)
        ctx.rule[sid] = ctx.names.claim(sid)
        ctx.applies[sid] = ctx.names.claim(f"{sid} applies")
        if body.get("scope"):
            ctx.scope[sid] = ctx.names.claim(f"{sid} in scope")
        ctx.body[sid] = body
        ctx.outer[sid] = sid
        for alternative in statement.get("alternatives", []):
            where = ctx.outer if alternative["primary"] else ctx.unwritten
            where[alternative["statement"]["key"]] = sid
    _relations(ctx)
    _claim_parties(ctx)
    return ctx


def _relations(ctx: _Context) -> None:
    """Who overrides and who repairs each rule. Overrides in a cycle are conflicts."""
    edges: dict[str, list[str]] = {sid: [] for sid in ctx.body}
    for sid, body in ctx.body.items():
        for relation in body.get("relations", []):
            target = ctx.local(relation["target"])
            if target is None:
                continue
            if relation["type"] == "override":
                edges[sid].append(target)
            elif _repairs(ctx, sid, target):
                ctx.repaired_by.setdefault(target, []).append(sid)
    cycle = {member: n for n, group in enumerate(cycles(edges)) for member in group}
    for sid, targets in edges.items():
        for target in targets:
            looped = cycle.get(sid, -1) == cycle.get(target, -2)
            ctx.overrides.add(sid)
            (ctx.conflicts if looped else ctx.overridden_by).setdefault(target, []).append(sid)


def _repairs(ctx: _Context, sid: str, target: str) -> bool:
    """Whether a LEST can carry `sid` as the reparation of `target`: both regulative."""
    return _modal(ctx.body[target]) in ("MUST", "SHANT") and _modal(ctx.body[sid]) is not None


def _claim_parties(ctx: _Context) -> None:
    ctx.names.claim("kind of")
    ctx.names.claim("the party")
    for role in ctx.doc.get("roles", []):
        ctx.party[role["key"]] = ctx.names.claim(role["label"])
    if any(_modal(b) and b["bearer"] is None for b in ctx.body.values()):
        ctx.placeholder = ctx.names.claim(_PLACEHOLDER)


def _modal(body: dict) -> str | None:
    return _MODALS.get(body["modality"])


def _input(ctx: _Context, atom: dict) -> str:
    key = (atom["kind"], clean(atom["rel"]), atom.get("target"), atom.get("outcome"))
    if key not in ctx.inputs:
        ctx.inputs[key] = _Input(ctx.names.claim(atom["rel"]), *key)
    entry = ctx.inputs[key]
    if "source" in atom:
        note = _source_note(ctx, atom["source"])
        if note not in entry.quotes:
            entry.quotes.append(note)
    return entry.name


def _action(ctx: _Context, body: dict) -> str:
    text = clean(body["action"]["text"])
    if body.get("object"):
        text = f"{text}: {clean(body['object']['text'])}"
    if text not in ctx.actions:
        ctx.actions[text] = ctx.names.claim(text)
    return ctx.actions[text]


# Comments: sources and the parts of a statement L4 has no place for.


def _where(ctx: _Context, link: dict) -> str:
    """The provision a source link names, with its document when that is another one."""
    provision, source = link.get("ref_id"), link["system_source"]
    if source == ctx.doc["primary_source"]["same_as"]:
        return provision or source
    return f"{provision} of {source}" if provision else source


def _source_note(ctx: _Context, link: dict) -> str:
    note = _where(ctx, link)
    if "quote" in link:
        note += f": “{link['quote']}”"
    return note


def _about(ctx: _Context, statement: dict, body: dict) -> list[str]:
    lines = comment(_source_note(ctx, statement["source"]))
    kind = body["modality"] or "constitutive"
    if body.get("paraphrase"):
        lines += comment(f"Kind: {kind}, as drafted “{body['paraphrase']}”.")
    lines += _about_presumption(ctx, body)
    if kind == "right":
        lines += comment("A right: L4 has no rights, so it is written as a permission (MAY).")
    lines += _about_parties(ctx, body)
    if "alternatives" in statement:
        lines += _about_alternatives(statement)
    for item in body.get("times", []):
        lines += comment(_timing_note(ctx, item, body))
    for relation in body.get("relations", []):
        lines += comment(_relation_note(ctx, statement["key"], relation))
    if statement.get("jurisdiction"):
        lines += comment(f"Jurisdiction: {statement['jurisdiction']}.")
    return lines


def _about_presumption(ctx: _Context, body: dict) -> list[str]:
    presumption = body.get("presumption")
    if not presumption:
        return []
    words = PRESUMPTION_WORDS[presumption["kind"]]
    if presumption.get("burden"):
        words += f" {ctx.party[presumption['burden']]} must prove it."
    if "source" in presumption:
        words += " From " + _source_note(ctx, presumption["source"])
    return comment(words)


def _about_parties(ctx: _Context, body: dict) -> list[str]:
    lines = []
    if body["bearer"] is None and _modal(body):
        lines += comment(f"The text names no bearer; {ctx.placeholder} stands in for one.")
    elif body["bearer"] is not None and not _modal(body):
        lines += comment(f"Bearer: {ctx.party.get(body['bearer'], body['bearer'])}.")
    if body.get("auxiliary_party"):
        owed = ctx.party.get(body["auxiliary_party"], body["auxiliary_party"])
        lines += comment(f"Owed to {owed}. L4 rules have no counterparty.")
    if body.get("object"):
        lines += comment(f"Object: “{clean(body['object']['text'])}”.")
        if "source" in body["object"]:
            lines += comment("Object from " + _source_note(ctx, body["object"]["source"]))
    if "source" in body["action"]:
        lines += comment("Action from " + _source_note(ctx, body["action"]["source"]))
    return lines


def _about_alternatives(statement: dict) -> list[str]:
    lines = comment("The text is ambiguous. Only the primary reading is written here.")
    question = statement["question"]
    for k, alternative in enumerate(statement["alternatives"], 1):
        status = "written" if alternative["primary"] else "not carried"
        lines += comment(f"Reading r{k} ({status}): {question} {alternative['answer']}")
    return lines


def _timing_note(ctx: _Context, item: dict, body: dict) -> str:
    parts = [f"Timing ({item['kind']}): “{clean(item['paraphrase'])}”"]
    bound = item.get("duration")
    if bound:
        comparator = item.get("comparator")
        parts.append(f"bound {comparator} {_amount(bound)}" if comparator else _amount(bound))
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
            value = _beginnings(item[key]) if key == "beginnings" else item[key]
            parts.append(f"{label} “{value}”" if key == "qualifier" else f"{label} {value}")
    if "source" in item:
        parts.append("from " + _source_note(ctx, item["source"]))
    parts.append(_timing_carried(item, body))
    return "; ".join(parts) + "."


def _beginnings(value: dict) -> str:
    """The events a period runs from the latest or earliest of, for a comment."""
    events = ", ".join(f"“{clean(event)}”" for event in value["events"])
    return f"the {value['op']} of {events}"


def _timing_carried(item: dict, body: dict) -> str:
    if item is _deadline(body):
        return f"carried as WITHIN {_number(item['duration']['numeric_duration'])}"
    if item["kind"] == "standard" and _modal(body):
        return "carried as a judgement input in PROVIDED"
    return "carried in this comment only"


def _amount(bound: dict) -> str:
    unit = bound["unit_type"].replace("_", " ")
    plural = "" if bound["numeric_duration"] == 1 else "s"
    return f"{_number(bound['numeric_duration'])} {unit}{plural}"


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def _deadline(body: dict) -> dict | None:
    """The time item WITHIN carries: the first upper bound on a regulative rule."""
    if not _modal(body):
        return None
    for item in body.get("times", []):
        if (
            item["kind"] == "deadline"
            and item.get("duration")
            and item.get("comparator") in (None, "<=", "<")
        ):
            return item
    return None


def _relation_note(ctx: _Context, sid: str, relation: dict) -> str:
    target = ctx.local(relation["target"])
    basis = "inferred by the reading" if relation["inferred"] else "stated in the text"
    name = relation["target"] if target is None else ctx.rule[target]
    if relation["target"] in ctx.unwritten:
        outer = ctx.rule[ctx.unwritten[relation["target"]]]
        how = f"it names a reading of {outer} that is not carried, so only this comment carries it"
    elif target is None:
        how = "it is outside this document, so only this comment carries it"
    elif relation["type"] == "override":
        how = _override_note(ctx, sid, target)
    else:
        how = _reparation_note(ctx, sid, target)
    kind = "Overrides" if relation["type"] == "override" else "Reparation for"
    text = f"{kind} {name} ({basis}): {how}."
    if "source" in relation:
        text += " From " + _source_note(ctx, relation["source"])
    return text


def _override_note(ctx: _Context, sid: str, target: str) -> str:
    if sid in ctx.conflicts.get(target, []):
        return (
            f"the overrides form a cycle, so it is a conflict: when both apply, "
            f"{ctx.rule[target]} refuses an answer (Belnap both) instead of being overridden"
        )
    return f"{ctx.applies[target]} is false whenever {ctx.applies[sid]} is true"


def _reparation_note(ctx: _Context, sid: str, target: str) -> str:
    name = ctx.rule[target]
    if sid in ctx.repaired_by.get(target, []):
        return f"it is the LEST of {name}"
    if not _modal(ctx.body[sid]):
        return f"a LEST names a regulative rule and {ctx.rule[sid]} is not one, so none carries it"
    return f"{name} is not an obligation or prohibition, so no LEST carries it"


# Rules.


def _any(ctx: _Context, sids: list[str]) -> dict:
    """A tree that holds when any of the rules applies."""
    return {"op": "or", "formulas": [{"op": "name", "name": ctx.applies[s]} for s in sids]}


def _applies(ctx: _Context, sid: str, body: dict) -> list[str]:
    """The rule's conditions, tested after the rules that override it.

    An override goes first: L4 evaluates AND from the left, so a rule that is
    overridden is false even when its own inputs were never given.
    """
    lines = ["GIVETH A BOOLEAN", f"DECIDE {ctx.applies[sid]} IF"]
    tree = body.get("if") or {"op": "name", "name": "TRUE"}
    overriders = ctx.overridden_by.get(sid, [])
    first = [{"op": "neg", "formulas": [_any(ctx, overriders)]}] if overriders else []
    first += [{"op": "name", "name": ctx.scope[sid]}] if sid in ctx.scope else []
    if first:
        rest = tree["formulas"] if tree["op"] == "and" else [tree]
        rest = rest if body.get("if") else []
        tree = {"op": "and", "formulas": [*first, *rest]}
    return lines + _block("", expression(tree, lambda a: _input(ctx, a)), "    ")


def _in_scope(ctx: _Context, sid: str, body: dict) -> list[str]:
    """The rule's scope, as a rule of its own that its `applies` rule and its IF test."""
    lines = ["GIVETH A BOOLEAN", f"DECIDE {ctx.scope[sid]} IF"]
    return lines + _block("", expression(body["scope"], lambda a: _input(ctx, a)), "    ")


def _needs_applies(ctx: _Context, sid: str, body: dict) -> bool:
    """Whether the rule has an `applies` rule. A constitutive statement with requirements
    has one even without conditions, so the reader can tell the two apart."""
    overridden = sid in ctx.overridden_by or sid in ctx.conflicts
    required = body["modality"] is None and bool(body.get("requirements"))
    scoped = bool(body.get("scope"))
    return bool(body.get("if")) or overridden or sid in ctx.overrides or required or scoped


def _open(body: dict) -> bool:
    return bool(body.get("if")) and not body.get("closed")


def _otherwise(sid: str, body: dict, no: str) -> str:
    """The rule when it does not apply: `no`, or no answer for an open list."""
    if not _open(body):
        return no
    reason = f"{sid}: its conditions are an open list, so when they fail it says nothing"
    return f"REFUSE {string(reason)}"


def _tests(ctx: _Context, sid: str, body: dict, no: str) -> list[tuple[str, list[str]]]:
    """What a rule tests before its own conditions: an override, then a conflict, then
    its scope, outside which it says nothing even when its conditions are closed."""
    tests = []
    if ctx.overridden_by.get(sid) and (_open(body) or sid in ctx.scope):
        tests.append((inline(_any(ctx, ctx.overridden_by[sid]), str), [no]))
    if ctx.conflicts.get(sid):
        test = f"{ctx.applies[sid]} AND {inline(_any(ctx, ctx.conflicts[sid]), str)}"
        reason = f"conflict: {sid} and a rule that overrides it in a cycle both apply"
        tests.append((test, [f"REFUSE {string(reason)}"]))
    if sid in ctx.scope:
        reason = f"{sid}: outside its scope it says nothing"
        tests.append((f"NOT {ctx.scope[sid]}", [f"REFUSE {string(reason)}"]))
    return tests


def _chain(tests: list[tuple[str, list[str]]], otherwise: str, indent: str) -> list[str]:
    """IF … THEN … ELSE IF …, each later test nested under the ELSE before it."""
    (test, then), rest = tests[0], tests[1:]
    lines = [f"{indent}IF {test}", *_block("THEN ", then, indent)]
    if not rest:
        return lines + [f"{indent}ELSE {otherwise}"]
    inner = _chain(rest, otherwise, indent + " " * len("ELSE "))
    return lines + [f"{indent}ELSE {inner[0].lstrip()}", *inner[1:]]


def _ref(ctx: _Context, link: dict) -> str:
    return f"@ref {clean(_where(ctx, link))}"


def _describe(body: dict) -> list[str]:
    """The statement's description as @desc annotations, one per line of it."""
    lines = (clean(line) for line in body.get("description", "").splitlines())
    return [f"@desc {line}" for line in lines if line]


def _regulative(ctx: _Context, sid: str, body: dict) -> list[str]:
    head = [
        _ref(ctx, body["source"]),
        *_describe(body),
        "GIVETH A DEONTIC Party Action",
        f"{ctx.rule[sid]} MEANS",
    ]
    rule = _deontic(ctx, sid, body)
    if not _needs_applies(ctx, sid, body):
        return head + ["    " + line for line in rule]
    tests = [*_tests(ctx, sid, body, "FULFILLED"), (ctx.applies[sid], rule)]
    return head + _chain(tests, _otherwise(sid, body, "FULFILLED"), "    ")


def _deontic(ctx: _Context, sid: str, body: dict) -> list[str]:
    """The PARTY … rule itself, unindented, one clause per line."""
    bearer = ctx.placeholder if body["bearer"] is None else ctx.party[body["bearer"]]
    lines = [f"PARTY {bearer}", f"{_modal(body)} {_action(ctx, body)}"]
    guard = _guard(ctx, sid, body)
    if guard:
        lines += _block("PROVIDED ", expression(guard, lambda a: _input(ctx, a)), "")
    deadline = _deadline(body)
    if deadline:
        value = _number(deadline["duration"]["numeric_duration"])
        lines.append(f"WITHIN {value}  -- {_amount(deadline['duration'])}")
    repairs = ctx.repaired_by.get(sid, [])
    if repairs:
        lines.append(f"LEST {' RAND '.join(ctx.rule[r] for r in repairs)}")
    return lines


def _guard(ctx: _Context, sid: str, body: dict) -> dict | None:
    """What makes an action count: the requirements and any time standard."""
    parts = [body["requirements"]] if body.get("requirements") else []
    for item in body.get("times", []):
        if item["kind"] == "standard":
            atom = {"op": "atom", "kind": "judgement", "rel": f"{sid} is done {item['paraphrase']}"}
            if "source" in item:
                atom["source"] = item["source"]
            parts.append(atom)
    return {"op": "and", "formulas": parts} if parts else None


def _constitutive(ctx: _Context, sid: str, body: dict) -> list[str]:
    head = [
        _ref(ctx, body["source"]),
        *_describe(body),
        "GIVETH A BOOLEAN",
        f"@nlg {nlg(body['action']['text'])}",
    ]
    name = lambda a: _input(ctx, a)  # noqa: E731
    needs = _needs_applies(ctx, sid, body)
    requirements = [body["requirements"]] if body.get("requirements") else []
    tests = _tests(ctx, sid, body, "FALSE") if needs else []
    if tests or (needs and (_open(body) or sid in ctx.scope)):
        then = {"op": "and", "formulas": requirements or [{"op": "name", "name": "TRUE"}]}
        tests.append((ctx.applies[sid], expression(then, name)))
        return head + [
            f"DECIDE {ctx.rule[sid]} IS",
            *_chain(tests, _otherwise(sid, body, "FALSE"), "    "),
        ]
    parts = ([{"op": "name", "name": ctx.applies[sid]}] if needs else []) + requirements
    tree = {"op": "and", "formulas": parts} if parts else {"op": "name", "name": "TRUE"}
    return head + [f"DECIDE {ctx.rule[sid]} IF", *_block("", expression(tree, name), "    ")]


def _statement(ctx: _Context, statement: dict) -> str:
    sid, body = statement["key"], ctx.body[statement["key"]]
    lines = [f"§ {ident(sid)}", "", model_comment(statement), *_about(ctx, statement, body)]
    if sid in ctx.scope:
        lines += ["", *_in_scope(ctx, sid, body)]
    if _needs_applies(ctx, sid, body):
        lines += ["", *_applies(ctx, sid, body)]
    write = _regulative if _modal(body) else _constitutive
    lines += ["", *write(ctx, sid, body)]
    return "\n".join(lines) + "\n"


# Document sections.


def _header(doc: dict) -> str:
    source = doc["primary_source"]
    lines = comment(
        f"Written by panformal's L4 writer (output version {OUTPUT_VERSION}) for L4 {L4_VERSION}."
    )
    described = [
        source.get("title", ""),
        source["same_as"],
        source.get("version_date", ""),
        source.get("language", ""),
    ]
    lines += comment("Source: " + ", ".join(part for part in described if part) + ".")
    lines += comment(
        "Each condition is an ASSUME input that a person or a fact supplies. "
        "Nothing is assumed true or false: a rule that needs an input nobody "
        "gave stops instead of guessing. WITHIN is a bare number on one "
        "timeline; the comment beside it names the unit."
    )
    lines.append(model_comment({k: v for k, v in doc.items() if k != "statements"}))
    return "\n".join(lines) + "\n"


def _parties(ctx: _Context) -> str:
    roles = ctx.doc.get("roles", [])
    if not roles and not ctx.placeholder:
        return ""
    lines = ["§ `Parties`", ""]
    for role in roles:
        if role.get("source"):
            text = f"{role['label']} is defined in " + _source_note(ctx, role["source"])
            lines += comment(text)
    lines.append("DECLARE Party IS ONE OF")
    lines += [f"    {ctx.party[r['key']]}  -- id: {r['key']}" for r in roles]
    if ctx.placeholder:
        lines.append(f"    {ctx.placeholder}  -- for a rule whose text names no bearer")
    return "\n".join(lines + _hierarchy(ctx)) + "\n"


def _hierarchy(ctx: _Context) -> list[str]:
    children = [r for r in ctx.doc.get("roles", []) if r.get("sub_class_of") in ctx.party]
    if not children:
        return []
    lines = [
        "",
        "GIVEN `the party` IS A Party",
        "GIVETH A MAYBE Party",
        "`kind of` `the party` MEANS",
        "    CONSIDER `the party`",
    ]
    lines += [
        f"    WHEN {ctx.party[r['key']]} THEN JUST {ctx.party[r['sub_class_of']]}" for r in children
    ]
    return lines + ["    OTHERWISE NOTHING"]


def _terms(ctx: _Context) -> str:
    terms = ctx.doc.get("terms", [])
    if not terms:
        return ""
    lines = ["§ `Terms`", "", *comment("L4 has no defined terms, so they are listed here.")]
    for term in terms:
        lines += comment(f"“{term['label']}” (id {term['key']})", "")
        for key, label in (("is_defined_by", "defined in"), ("source", "used in")):
            if term.get(key):
                lines += comment(f"{label} " + _source_note(ctx, term[key]), "  ")
    return "\n".join(lines) + "\n"


def _actions(ctx: _Context) -> str:
    if not ctx.actions:
        return ""
    lines = ["§ `Actions`", "", "DECLARE Action IS ONE OF"]
    return "\n".join(lines + [f"    {name}" for name in ctx.actions.values()]) + "\n"


_DESC = {
    "fact": "fact: a supplied fact decides it",
    "judgement": "judgement: an open-textured standard a person decides",
}


def _inputs(ctx: _Context) -> str:
    if not ctx.inputs:
        return ""
    lines = ["§ `Inputs`"]
    for entry in ctx.inputs.values():
        lines.append("")
        for quote in entry.quotes:
            lines += comment(quote)
        if entry.kind == "holds":
            desc = f"reference: decided by {_referent(ctx, entry.ref or '')}"
            desc += f" ({entry.outcome})" if entry.outcome else ""
        else:
            desc = _DESC[entry.kind]
        lines += [f"@desc {clean(desc)}", f"ASSUME {entry.name} IS A BOOLEAN"]
    return "\n".join(lines) + "\n"


def _referent(ctx: _Context, ref: str) -> str:
    if ref in ctx.unwritten:
        return f"{ref}, a reading of {ctx.rule[ctx.unwritten[ref]]} that is not carried"
    target = ctx.local(ref)
    return ctx.rule[target] if target else ref


def read(text: str, log: ImportLog) -> dict:
    """panformal's L4 reader (l4_read), imported when first used."""
    from .l4_read import read as read_l4

    return read_l4(text, log)


def _imports(text: str) -> list[str]:
    from .l4_program import imports

    return imports(text)


def _read_modules(text: str, log: ImportLog, modules: Mapping[str, str]) -> dict:
    from .l4_read import read as read_l4

    return read_l4(text, log, modules)


def write(doc: dict) -> Written:
    if "ruleml" in doc:
        from .legalruleml._structure import unsupported

        raise unsupported(doc, "l4")
    if result := _native.write(doc, "l4"):
        return result
    return _write_python(doc)


def _write_python(doc: dict) -> Written:
    return _written(doc)[0]


def names(doc: dict) -> _Context:
    """The names the writer gives a document's rules and inputs."""
    return _written(doc)[1]


def _written(doc: dict) -> tuple[Written, _Context]:
    ctx = _context(doc)
    fragments = {s["key"]: _statement(ctx, s) for s in doc["statements"]}
    sections = [_header(doc), _parties(ctx), _terms(ctx), _actions(ctx), _inputs(ctx)]
    text = "\n".join(part for part in [*sections, *fragments.values()] if part)
    return Written(text=text, fragments=fragments), ctx


# The table says what the L4 code carries, for an L4 user. panformal's own
# `-- panformal-model:` comments carry the whole model, so panformal's reader gives back
# every construct exactly from its own output (DECISIONS D20); each entry below that is
# not full says so.
_OWN = "; panformal's own comment gives it back exactly"

_CODE = {
    "base": Support("partial", "L4 has no place for the reading's own IRI"),
    "legal_source": Support("partial", "a comment at the top of the file"),
    "role": Support(
        "partial", "a constructor of the Party type, named by its label; its model key is a comment"
    ),
    "role.sub_class_of": Support(
        "partial",
        "the `kind of` function maps a party to its parent's constructor, named by the "
        "parent's label; the parent's key is a comment, so the link comes back naming the "
        "key the reader gives that constructor",
    ),
    "role.source": Support("partial", "a comment above the Party type"),
    "term": Support("partial", "L4 has no defined terms; listed in comments"),
    "term.defined_by": Support("partial", "a comment in the Terms section"),
    "obligation": Support("full", "PARTY … MUST"),
    "prohibition": Support("full", "PARTY … SHANT"),
    "permission": Support("full", "PARTY … MAY"),
    "right": Support("partial", "L4 has no rights; written as MAY, with a comment"),
    "constitutive_statement": Support("full", "a DECIDE … IF rule; its wording is the @nlg"),
    "description": Support(
        "partial",
        "an @desc annotation on the rule for each line, its whitespace runs made one space",
    ),
    "paraphrase": Support("partial", "a comment"),
    "bearer": Support(
        "partial",
        "PARTY on a regulative rule, naming the party's constructor (its label); "
        "on a constitutive statement only a comment",
    ),
    "presumption": Support("partial", "a comment"),
    "presumption.burden": Support("partial", "a comment"),
    "no_bearer": Support(
        "full", "a placeholder party, `no stated bearer`, which the reader reads as no bearer"
    ),
    "action": Support(
        "partial", "the action's constructor, named by its words, with any object joined to it"
    ),
    "object": Support(
        "partial", "joined to the action's constructor name after a colon, and quoted in a comment"
    ),
    "auxiliary_party": Support("partial", "L4 rules have no counterparty; a comment"),
    "rule.scope": Support(
        "partial",
        "an `in scope` rule over ASSUME inputs, which the `applies` rule includes; the rule "
        "first tests IF NOT it THEN REFUSE, so outside its scope it gives no answer even "
        "when closed. Evaluated as the conditions are: two-valued, from the left",
    ),
    "rule.if": Support(
        "partial",
        "an `applies` rule over ASSUME inputs. L4 is two-valued and evaluates AND and OR "
        "from the left: an input nobody supplied stops evaluation when it is reached "
        "(Belnap neither), even where a later operand would decide the answer, so "
        "`<unsupplied> OR TRUE` gives no answer where Belnap gives true. L4 has no value "
        "for both",
    ),
    "neg": Support("full", "NOT"),
    "fact": Support(
        "partial",
        "an ASSUME input marked @desc fact, named by its text. The name is the text on "
        "one line, with whitespace runs made one space and backquotes made '; a text "
        "that clashes with another name gets a numbered suffix, such as `x (2)`",
    ),
    "judgement": Support(
        "partial",
        "an ASSUME input marked @desc judgement, never a default; named by its text, "
        "changed as for a fact",
    ),
    "holds": Support(
        "partial", "an ASSUME input whose @desc names the provision; L4 does not link it"
    ),
    "outcome": Support("partial", "in brackets after the provision, in the input's @desc"),
    "rule.closed": Support(
        "full",
        "ELSE FULFILLED (or a plain DECIDE … IF) when closed; ELSE REFUSE when open; a "
        "scope's REFUSE comes before either",
    ),
    "requirements": Support(
        "partial",
        "a PROVIDED guard on a regulative rule's action, evaluated as the conditions are; "
        "on a constitutive statement ANDed after its `applies` rule in the DECIDE",
    ),
    "time.deadline": Support("partial", "WITHIN with the number only; the rest in comments"),
    "time.standard": Support(
        "partial",
        "a judgement input `<statement> is done <words>` in PROVIDED, read back as the "
        "standard's words; its reason and source are comments; on a constitutive rule a "
        "comment only",
    ),
    "time.period": Support("partial", "a comment"),
    "time.recurring": Support("partial", "a comment"),
    "time.from_date": Support("partial", "a comment"),
    "time.until": Support("partial", "a comment"),
    "time.duration": Support(
        "partial",
        "WITHIN is a bare number: the unit is a comment, and "
        "a lower bound (>= or >) is a comment only",
    ),
    "time.has_beginning": Support("partial", "a comment; WITHIN counts from when the rule starts"),
    "time.beginnings": Support("partial", "a comment"),
    "time.conforms_to": Support("partial", "a comment"),
    "time.qualifier": Support("partial", "a comment"),
    "time.date": Support("partial", "a comment"),
    "override": Support(
        "partial",
        "the overridden rule's `applies` is false when the overriding rule applies, and "
        "a regulative rule then gives FULFILLED; L4 has no priorities. Rules that "
        "override each other in a cycle are a conflict: when both apply the overridden "
        "rule refuses an answer. A target outside the document, or a reading that is not "
        "carried, is a comment",
    ),
    "reparation": Support(
        "partial",
        "a LEST on the breached rule when both rules are regulative; a target outside "
        "the document or not an obligation or prohibition, a constitutive repairing "
        "statement, or a reading that is not carried is a comment",
    ),
    "inferred": Support("partial", "a comment"),
    "external_rule": Support("partial", "a comment; L4 cannot name another document's rule"),
    "alternatives": Support(
        "partial",
        "the primary reading is the L4 rule; every reading is in the panformal-model comment",
    ),
    "association": Support(
        "partial", "a comment; a rule's provision is its @ref, and no other part has one"
    ),
    "jurisdiction": Support("partial", "a comment"),
}
COVERAGE = {
    name: support if support.level == "full" else Support(support.level, support.note + _OWN)
    for name, support in _CODE.items()
}


def code_only(text: str) -> str:
    """The L4 code without panformal's own `-- panformal-model:` comments: what the
    coverage table describes (D20)."""
    return "\n".join(
        line for line in text.splitlines() if not line.startswith("-- panformal-model:")
    )


FORMAT = Format(
    name="l4",
    description=f"L4 (legalese/l4-ide, version {L4_VERSION}): regulative and DECIDE rules",
    extensions=(".l4",),
    reader=read,
    writer=write,
    output_version=OUTPUT_VERSION,
    coverage=COVERAGE,
    coverage_text=code_only,
    modules=Modules(_imports, _read_modules),
)
