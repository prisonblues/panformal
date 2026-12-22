"""Lean 4: a model of the reading as data on the Panformal.Kernel library.

One Lean file per model document. Roles, terms, statements, provenance, descriptions,
jurisdictions and the reading's base IRI are all carried as data on `Panformal.Kernel`.
The kernel is in `lean/` at the top of the repository; see lean/README.md and DECISIONS
D8, D18 and D30. The reader, for these files and for files a person writes on the kernel,
is lean_read.
"""

import re
import unicodedata
from decimal import Decimal

from .. import _native
from ..report import ImportLog
from . import Format, Support, Written

OUTPUT_VERSION = "5"

# Words Lean 4 will not take as a definition name here: keywords, commands, and core
# names that would clash. Found by trying each word as a definition with Lean 4.29.
LEAN_KEYWORDS = frozenset(
    """
    Bool List Nat Option Prop Sort String Type abbrev add_decl_doc at attribute axiom break
    builtin_initialize by calc catch class coinductive continue declare_syntax_cat
    decreasing_by def deriving do elab elab_rules else end example exists export extends
    finally for forall from fun have hiding if import in include inductive
    inductive_fixpoint infix infixl infixr initialize inline instance let local macro
    macro_rules match meta mut mutual namespace nofun nomatch noncomputable nonrec notation
    omit opaque open partial partial_fixpoint postfix prefix private protected public
    recommended_spelling renaming return rfl scoped seal section set_option show sorry
    sorryAx structure suffices syntax termination_by then theorem trivial try unif_hint
    universe unless unsafe unseal using variable where with
    """.split()  # noqa: SIM905 (a word list reads better as text)
)

# Names the generated code uses unqualified: a definition with one of these names
# would shadow it. test_lean checks that the kernel's own names are all here.
KERNEL_NAMES = frozenset(
    """
    Panformal Belnap Assignment Inputs SourceLink Cond Party Term Source TimeKind TimeUnit
    Comparator Convention Decimal Bound Date TimeItem Kind RelationType Basis Relation Outcome
    Pick Beginnings PresumptionKind Presumption
    Statement Reading Ambiguous Norm Document some none true false source document
    """.split()  # noqa: SIM905 (a word list reads better as text)
)

RESERVED = LEAN_KEYWORDS | KERNEL_NAMES

_COMPARATORS = {"<=": ".le", "<": ".lt", ">=": ".ge", ">": ".gt"}
_CONVENTIONS = {
    "eu-1182-71": ".eu1182_71",
    "uk-interpretation-act-1978": ".ukInterpretationAct1978",
}
_CAMEL = {"from_date": "fromDate", "working_day": "workingDay"}
# Model values to the kernel's constructor names, where they differ.
_ATOM_KINDS = {"fact": "fact", "judgement": "judgement", "holds": "reference"}
_RELATION_TYPES = {"override": "overrides", "reparation": "reparation"}


def lean_string(text: str) -> str:
    """A Lean string literal for `text`, escaping quotes, controls and odd spaces.

    Each distinct character is classified once; most texts need no escape at all."""
    special = {
        ch for ch in set(text) if ch in '\\"\n\t\r' or (_invisible(ch) and ord(ch) <= 0xFFFF)
    }
    if not special:
        return f'"{text}"'
    out = ['"']
    for ch in text:
        if ch not in special:
            out.append(ch)
        elif ch in '\\"':
            out.append("\\" + ch)
        elif ch in "\n\t\r":
            out.append({"\n": "\\n", "\t": "\\t", "\r": "\\r"}[ch])
        else:
            out.append(f"\\u{ord(ch):04x}")
    out.append('"')
    return "".join(out)


def _invisible(ch: str) -> bool:
    """Characters a reader could not see or tell apart in source: controls, format
    characters and every space other than the plain one (such as U+00A0)."""
    category = unicodedata.category(ch)
    return ch != " " and (category[0] in "CZ")


def comment_text(text: str) -> str:
    """Text safe inside a Lean comment. Lean comments nest, so `/-` and `-/` are split."""
    return text.replace("/-", "/ -").replace("-/", "- /")


def sanitise(ident: str) -> str:
    """A model key as a Lean identifier: every character other than a letter, digit or
    underscore becomes an underscore. Keys start with a letter, so this is a valid
    name unless it is reserved; `Names` handles that and clashes."""
    return re.sub(r"[^A-Za-z0-9_]", "_", ident)


class Names:
    """Assigns each model key a unique Lean name, in the order keys are first seen.

    Keys are unique only within their own list, so a role and a term may share one;
    names are looked up by (list, key)."""

    def __init__(self) -> None:
        self.taken: set[str] = set()
        self.by_id: dict[tuple[str, str], str] = {}

    def add(self, space: str, ident: str) -> str:
        base = sanitise(ident)
        if base in RESERVED:
            base += "_"
        name, n = base, 1
        while name in self.taken:
            n += 1
            name = f"{base}_{n}"
        self.taken.add(name)
        self.by_id[space, ident] = name
        return name


def namespace_for(source_id: str) -> str:
    """A Lean namespace from the source id, under `Panformal.Reading` so generated names
    never collide with Lean's own namespaces (`Lean`, `Prod`, `Int`, `Array`, ...)."""
    match = re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://[^/]*/*(.*)$", source_id)
    body = match.group(1) if match and match.group(1) else source_id
    body = re.sub(r"[^A-Za-z0-9]+", "_", body).strip("_") or "Source"
    if body[0].isdigit():
        body = "Doc_" + body
    name = body[0].upper() + body[1:]
    leaf = name + "_" if name in RESERVED else name
    return f"Panformal.Reading.{leaf}"


def _option(value: str | None) -> str:
    return "none" if value is None else f"some {value}"


def _opt_string(value: str | None) -> str:
    return _option(None if value is None else lean_string(value))


def _has_link_fields(link: dict, doc_source: str) -> bool:
    return (
        link["system_source"] != doc_source
        or "ref_id" in link
        or "quote" in link
        or "prefix" in link
    )


def _source_link(link: dict, doc_source: str) -> str:
    fields = []
    if link["system_source"] != doc_source:
        fields.append(f"source := some {lean_string(link['system_source'])}")
    if "ref_id" in link:
        fields.append(f"ref := some {lean_string(link['ref_id'])}")
    if "quote" in link:
        fields.append(f"quote := some {lean_string(link['quote'])}")
    if "prefix" in link:
        fields.append(f"quotePrefix := some {lean_string(link['prefix'])}")
    return "{ " + ", ".join(fields) + " }" if fields else "{}"


class _Writer:
    def __init__(self, doc: dict) -> None:
        self.doc = doc
        self.source_id = doc["primary_source"]["same_as"]
        self.names = Names()

    def name(self, space: str, ident: str) -> str:
        return self.names.by_id[space, ident]

    def link(self, link: dict) -> str:
        return _source_link(link, self.source_id)


def _header(doc: dict, namespace: str) -> str:
    source = doc["primary_source"]
    described = [source.get("title"), source["same_as"]]
    for field, word in (("version_date", "version"), ("language", "language")):
        if source.get(field):
            described.append(f"{word} {source[field]}")
    about = comment_text("\n".join(d for d in described if d))
    return f"""import Panformal.Kernel

/-!
# {namespace}

Generated by panformal's Lean 4 writer (output version {OUTPUT_VERSION}). Do not edit.

{about}

This file is a model of one reading of the source text, written as data on the
`Panformal.Kernel` library. It proves nothing about the law. It records how the
reading's author read the text, and `Statement.applies` evaluates that reading on
inputs a person supplies. Judgements are never defaulted: one not supplied is
`neither`. Quotes, provenance, descriptions and jurisdictions are carried as data.
-/

open Panformal

namespace {namespace}"""


def _source_def(source: dict) -> str:
    return "\n".join(
        [
            "def source : Source where",
            f"  id := {lean_string(source['same_as'])}",
            f"  title := {_opt_string(source.get('title'))}",
            f"  version := {_opt_string(source.get('version_date'))}",
            f"  language := {_opt_string(source.get('language'))}",
        ]
    )


def _role_order(roles: list[dict]) -> list[dict]:
    """Roles with every parent before its children, otherwise in document order."""
    by_key = {r["key"]: r for r in roles}
    done: set[str] = set()
    order: list[dict] = []
    for role in roles:
        chain = []
        current = role
        while current is not None and current["key"] not in done:
            chain.append(current)
            done.add(current["key"])
            current = by_key.get(current.get("sub_class_of") or "")
        order.extend(reversed(chain))
    return order


def _role_def(w: _Writer, role: dict) -> str:
    name = w.name("party", role["key"])
    parent = role.get("sub_class_of")
    parent_lean = "none" if parent is None else f"(some {w.name('party', parent)})"
    label = lean_string(role["label"])
    party = f".mk {lean_string(role['key'])} {label} {parent_lean}"
    if role.get("source"):
        party = f".sourced ({party}) {w.link(role['source'])}"
    return f"def {name} : Party := {party}"


def _term_def(w: _Writer, term: dict) -> str:
    lines = [
        f"def {w.name('term', term['key'])} : Term where",
        f"  id := {lean_string(term['key'])}",
        f"  term := {lean_string(term['label'])}",
    ]
    if term.get("is_defined_by"):
        lines.append(f"  definedBy := some {w.link(term['is_defined_by'])}")
    if term.get("source"):
        lines.append(f"  source := some {w.link(term['source'])}")
    return "\n".join(lines)


def _condition(w: _Writer, node: dict, indent: str) -> list[str]:
    """A formula tree as lines; the first is at `indent`, subformulas deeper."""
    op = node["op"]
    if op == "atom":
        outcome = node.get("outcome")
        kind = "outcome" if outcome else _ATOM_KINDS[node["kind"]]
        code = f".{kind} {lean_string(node['rel'])}"
        if node["kind"] == "holds":
            code += " " + lean_string(node["target"])
        if outcome:
            code += f" .{outcome}"
        if node.get("source"):
            return [f"{indent}.sourced {w.link(node['source'])}", f"{indent}  ({code})"]
        return [indent + code]
    inner = indent + "  "
    if op == "neg":
        lines = [f"{indent}.not ("] + _condition(w, node["formulas"][0], inner)
        lines[-1] += ")"
        return lines
    lines = [f"{indent}.{op} ["]
    for k, child in enumerate(node["formulas"]):
        lines += _condition(w, child, inner)
        lines[-1] += "," if k < len(node["formulas"]) - 1 else "]"
    return lines


def _tree_field(w: _Writer, field: str, node: dict | None) -> list[str]:
    if node is None:
        return [f"  {field} := none"]
    lines = [f"  {field} := some ("] + _condition(w, node, "    ")
    lines[-1] += ")"
    return lines


def _decimal(value: float | int) -> str:
    sign, digits, exponent = Decimal(repr(value)).as_tuple()
    number = int("".join(map(str, digits)))
    assert not sign and isinstance(exponent, int)
    if exponent >= 0:
        return str(number * 10**exponent)
    return f"⟨{number}, {-exponent}⟩"


def _time_fields(w: _Writer, item: dict) -> list[str]:
    fields = [f"kind := .{_CAMEL.get(item['kind'], item['kind'])}"]
    fields.append(f"text := {lean_string(item['paraphrase'])}")
    duration = item.get("duration")
    if duration:
        unit = _CAMEL.get(duration["unit_type"], duration["unit_type"])
        value = _decimal(duration["numeric_duration"])
        fields.append(f"bound := some {{ value := {value}, unit := .{unit} }}")
    if item.get("comment"):
        fields.append(f"boundReason := some {lean_string(item['comment'])}")
    if item.get("comparator"):
        fields.append(f"comparator := some {_COMPARATORS[item['comparator']]}")
    for key, field in (("has_beginning", "runsFrom"), ("qualifier", "qualifier")):
        if item.get(key):
            fields.append(f"{field} := some {lean_string(item[key])}")
    if item.get("beginnings"):
        events = ", ".join(lean_string(e) for e in item["beginnings"]["events"])
        pick = item["beginnings"]["op"]
        fields.append(f"beginnings := some {{ pick := .{pick}, events := [{events}] }}")
    if item.get("conforms_to"):
        fields.append(f"convention := some {_CONVENTIONS[item['conforms_to']]}")
    if item.get("date"):
        year, month, day = (int(x) for x in item["date"].split("-"))
        fields.append(f"date := some ⟨{year}, {month}, {day}⟩")
    if item.get("source"):
        fields.append(f"source := some {w.link(item['source'])}")
    return fields


def _list_field(field: str, items: list[dict], render) -> list[str]:
    """A list of structure instances, one per item."""
    if not items:
        return [f"  {field} := []"]
    lines = [f"  {field} := ["]
    for k, item in enumerate(items):
        fields = render(item)
        lines.append("    { " + (",\n      ".join(fields)) + " }")
        lines[-1] += "," if k < len(items) - 1 else "]"
    return lines


def _relation_fields(w: _Writer, relation: dict) -> list[str]:
    fields = [
        f"type := .{_RELATION_TYPES[relation['type']]}",
        f"target := {lean_string(relation['target'])}",
        f"basis := .{'inferred' if relation['inferred'] else 'text'}",
    ]
    if relation.get("source"):
        fields.append(f"source := some {w.link(relation['source'])}")
    return fields


def _party_ref(w: _Writer, party: str | None) -> str:
    return "none" if party is None else f"some {w.name('party', party)}"


def _text_field(w: _Writer, field: str, source_field: str, value: dict | None) -> list[str]:
    if value is None:
        return [f"  {field} := none"]
    text = lean_string(value["text"])
    rendered = text if field == "action" else f"some {text}"
    lines = [f"  {field} := {rendered}"]
    if value.get("source"):
        lines.append(f"  {source_field} := some {w.link(value['source'])}")
    return lines


def _statement_def(w: _Writer, statement: dict) -> str:
    lines = [f"def {w.name('statement', statement['key'])} : Statement where"]
    lines.append(f"  id := {lean_string(statement['key'])}")
    if statement.get("description"):
        lines.append(f"  description := some {lean_string(statement['description'])}")
    lines.append(f"  kind := .{statement['modality'] or 'constitutive'}")
    lines.append(f"  asDrafted := {_opt_string(statement.get('paraphrase'))}")
    if presumption := statement.get("presumption"):
        fields = f"kind := .{presumption['kind']}"
        if presumption.get("burden"):
            fields += f", burden := {_party_ref(w, presumption['burden'])}"
        if presumption.get("source"):
            fields += f", source := some {w.link(presumption['source'])}"
        lines.append(f"  presumption := some {{ {fields} }}")
    lines.append(f"  bearer := {_party_ref(w, statement['bearer'])}")
    lines.append(f"  counterparty := {_party_ref(w, statement.get('auxiliary_party'))}")
    lines += _text_field(w, "action", "actionSource", statement["action"])
    lines += _text_field(w, "object", "objectSource", statement.get("object"))
    if statement.get("scope"):
        lines += _tree_field(w, "scope", statement["scope"])
    lines += _tree_field(w, "conditions", statement.get("if"))
    closed = "true" if statement.get("closed") else "false"
    lines.append(f"  conditionsClosed := {closed}")
    lines += _tree_field(w, "requirements", statement.get("requirements"))
    lines += _list_field("timing", statement.get("times", []), lambda i: _time_fields(w, i))
    lines += _list_field(
        "relations", statement.get("relations", []), lambda r: _relation_fields(w, r)
    )
    if _has_link_fields(statement["source"], w.source_id):
        lines.append(f"  source := some {w.link(statement['source'])}")
    if statement.get("jurisdiction"):
        lines.append(f"  jurisdiction := some {lean_string(statement['jurisdiction'])}")
    return "\n".join(lines)


def _reading_fields(w: _Writer, question: str, k: int, alternative: dict) -> list[str]:
    return [
        f"id := {lean_string(f'r{k}')}",
        f"primary := {'true' if alternative['primary'] else 'false'}",
        f"question := {lean_string(question)}",
        f"answer := {lean_string(alternative['answer'])}",
        f"statement := {w.name('statement', alternative['statement']['key'])}",
    ]


def _ambiguous_defs(w: _Writer, statement: dict) -> str:
    parts = []
    alternatives = statement["alternatives"]
    for alt in alternatives:
        parts.append(_statement_def(w, alt["statement"]))
    lines = [f"def {w.name('statement', statement['key'])} : Ambiguous where"]
    lines.append(f"  id := {lean_string(statement['key'])}")
    question = statement["question"]
    position = {id(a): k for k, a in enumerate(alternatives, 1)}
    lines += _list_field(
        "readings", alternatives, lambda a: _reading_fields(w, question, position[id(a)], a)
    )
    if _has_link_fields(statement["source"], w.source_id):
        lines.append(f"  source := some {w.link(statement['source'])}")
    if statement.get("jurisdiction"):
        lines.append(f"  jurisdiction := some {lean_string(statement['jurisdiction'])}")
    parts.append("\n".join(lines))
    return "\n\n".join(parts)


def _norm(w: _Writer, statement: dict) -> str:
    kind = "ambiguous" if "alternatives" in statement else "single"
    return f".{kind} {w.name('statement', statement['key'])}"


def _document_def(w: _Writer) -> str:
    def listed(items: list[str]) -> str:
        return "[" + ", ".join(items) + "]"

    party_names = [w.name("party", r["key"]) for r in w.doc.get("roles", [])]
    term_names = [w.name("term", t["key"]) for t in w.doc.get("terms", [])]
    norms = [_norm(w, s) for s in w.doc["statements"]]
    lines = ["def document : Document where"]
    if w.doc.get("base"):
        lines.append(f"  base := some {lean_string(w.doc['base'])}")
    lines += [
        "  source := source",
        f"  parties := {listed(party_names)}",
        f"  terms := {listed(term_names)}",
        f"  norms := {listed(norms)}",
    ]
    return "\n".join(lines)


def _assign_names(w: _Writer) -> None:
    for role in w.doc.get("roles", []):
        w.names.add("party", role["key"])
    for term in w.doc.get("terms", []):
        w.names.add("term", term["key"])
    for statement in w.doc["statements"]:
        w.names.add("statement", statement["key"])
        for alt in statement.get("alternatives", []):
            w.names.add("statement", alt["statement"]["key"])


def write(doc: dict) -> Written:
    if "ruleml" in doc:
        from .legalruleml._structure import unsupported

        raise unsupported(doc, "lean")
    if result := _native.write(doc, "lean"):
        return result
    return _write_python(doc)


def _write_python(doc: dict) -> Written:
    w = _Writer(doc)
    _assign_names(w)
    namespace = namespace_for(doc["primary_source"]["same_as"])
    roles = _role_order(doc.get("roles", []))
    sections = [_header(doc, namespace), _source_def(doc["primary_source"])]
    sections += [_role_def(w, r) for r in roles]
    sections += [_term_def(w, t) for t in doc.get("terms", [])]
    fragments = {}
    for statement in doc["statements"]:
        if "alternatives" in statement:
            fragments[statement["key"]] = _ambiguous_defs(w, statement) + "\n"
        else:
            fragments[statement["key"]] = _statement_def(w, statement) + "\n"
    sections += [f.rstrip("\n") for f in fragments.values()]
    sections += [_document_def(w), f"end {namespace}"]
    return Written(text="\n\n".join(sections) + "\n", fragments=fragments)


def read(text: str, log: ImportLog) -> dict:
    """panformal's Lean reader (lean_read), imported when first used."""
    from .lean_read import read as read_lean

    return read_lean(text, log)


_AS_DATA = "kept as data; the kernel does not act on it"
_TIME_AS_DATA = "kept exactly as data; the kernel does not compute dates or deadlines"

COVERAGE: dict[str, Support] = {
    "base": Support("full"),
    "legal_source": Support("full"),
    "role": Support("full"),
    "role.sub_class_of": Support("full"),
    "role.source": Support("full"),
    "term": Support("full"),
    "term.defined_by": Support("full"),
    "obligation": Support("full"),
    "prohibition": Support("full"),
    "permission": Support("full"),
    "right": Support("full"),
    "constitutive_statement": Support("full"),
    "description": Support("full"),
    "paraphrase": Support("full"),
    "bearer": Support("full"),
    "presumption": Support("full"),
    "presumption.burden": Support("full"),
    "no_bearer": Support("full"),
    "action": Support("full"),
    "object": Support("full"),
    "auxiliary_party": Support("full"),
    "rule.scope": Support(
        "full", "the statement's scope; outside it applies is neither, even when closed"
    ),
    "rule.if": Support("full"),
    "neg": Support("full"),
    "fact": Support("full"),
    "judgement": Support(
        "full", "an input a person supplies (Inputs.judge); neither until it is supplied"
    ),
    "holds": Support(
        "full", "kept with its target; evaluated as a supplied input, not by following the target"
    ),
    "outcome": Support("full", "`Cond.outcome`, an input of its own for each way a step ends"),
    "rule.closed": Support(
        "full",
        "closed conditions decide applies both ways within the scope; open ones are "
        "sufficient only",
    ),
    "requirements": Support("full"),
    "time.deadline": Support("full", _TIME_AS_DATA),
    "time.standard": Support("full", _TIME_AS_DATA),
    "time.period": Support("full", _TIME_AS_DATA),
    "time.recurring": Support("full", _TIME_AS_DATA),
    "time.from_date": Support("full", _TIME_AS_DATA),
    "time.until": Support("full", _TIME_AS_DATA),
    "time.duration": Support("full", _TIME_AS_DATA),
    "time.has_beginning": Support("full", _TIME_AS_DATA),
    "time.beginnings": Support("full", _TIME_AS_DATA),
    "time.conforms_to": Support("full", _TIME_AS_DATA),
    "time.qualifier": Support("full", _TIME_AS_DATA),
    "time.date": Support("full", _TIME_AS_DATA),
    "override": Support("full", "kept as data; applies does not resolve overrides or conflicts"),
    "reparation": Support("full", _AS_DATA),
    "inferred": Support("full"),
    "external_rule": Support("full", "the target URI as data"),
    "alternatives": Support(
        "full", "every reading is its own definition; Norm.applies uses the primary one"
    ),
    "association": Support("full"),
    "jurisdiction": Support("full"),
}

FORMAT = Format(
    name="lean",
    description="Lean 4 model of the reading on the Panformal.Kernel library",
    extensions=(".lean",),
    reader=read,
    writer=write,
    output_version=OUTPUT_VERSION,
    coverage=COVERAGE,
)
