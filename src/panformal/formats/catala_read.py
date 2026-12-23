"""The Catala reader: the rule-shaped part of a Catala program into the model (D16).

A scope output whose type is `condition` or `boolean` is a statement: its definitions
give the statement's conditions, and an exception to them is a statement of its own
that overrides it. An output of an enumeration type gives one statement per
definition ("the output is this constructor"). A condition on an input is an atom, a
`fact` unless the input's docstring marks it a judgement. Catala's own computation
(money, numbers, dates as values) has no place in the model: an output of such a type,
or a condition that depends on a value the program computes, is refused with its
line. A comparison of inputs and constants is an atom whose words are the comparison.

Files written by panformal's Catala writer use its `Answer` type and Belnap functions.
When a file declares them exactly as the writer does, the reader also reads the
writer's other shapes: open conditions (a base of `Unknown`), override exceptions over
`<s>_applies`, requirements, bearer and counterparty outputs, and duration and date
outputs. It reads them from the code and its docstrings; from `#` comments it takes
only provenance (quotes and provisions) in the writer's regular form.

What a person's file holds beyond that is logged (DECISIONS D21): comparisons read as
words and local definitions read in place (approximated), headings above a statement's
own, docstrings and attributes with no place in the model, and inputs and internal
variables nothing reads (lost). A program in Catala's French or Polish dialect is refused
by name.
"""

import base64
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache

from ..model import VERSION, canonical
from ..report import ImportLog
from . import catala as writer
from .catala_syntax import (
    Block,
    CatalaError,
    Definition,
    Enum,
    Node,
    Program,
    ScopeDecl,
    VarDecl,
    parse,
)

_BOOLEAN = frozenset({"boolean", "condition"})
_TRUE = frozenset({"true", "fulfilled", "Yes"})
_KEYED = re.compile(r"(.*) \(([A-Za-z][A-Za-z0-9_.-]*)\)")
_SOURCE = re.compile(
    r"Source: ([A-Za-z][A-Za-z0-9+.-]*:\S+?)(?:, (\d{4}-\d{2}-\d{2}))?(?:, (\S+))?\."
)
_JUDGEMENT = re.compile(r"(?:an? )?judgement\b", re.I)
_REFERENCE = re.compile(
    r"A reference: decided by (`[^`]+`|\S+)"
    r"(?: \((performed|expired|breached)\))?, supplied here\."
)
_APPLIES = re.compile(r"(.+)_(?:applies|unopposed)(?:_\d+)?")
_WRITERS = re.compile(r"(.+)_(?:scope|conditions)(?:_\d+)?")
_NO_QUOTE = re.compile(r"\(No quote: the reading cites .*\.\)")
_DURATION = re.compile(r"(\d+) (day|month|year)")
_UNKNOWN_DATE = "Catala states a date here, not a bound"
_STANDARD = "a standard with no number, which Catala holds as a judgement in the requirements"
_UNREAD = {
    "docstring": "a docstring on an item the model has no place for; not carried",
    "attribute": "an attribute the model has no place for; not carried",
}
_DATA = {
    "bin": ("Catala comparison", "a comparison"),
    "test": ("Catala pattern test", "a pattern test"),
    "dot": ("Catala field", "a field"),
}
WHY = "the model holds rules, not computed values (DECISIONS D16)"


def read(text: str, log: ImportLog | None = None) -> dict:
    """Read a Catala program (English dialect) into a model document.

    A code block the parser cannot read is set aside while the declarations are
    checked, so a file that computes values is refused for that, at the first such
    output, even when a later block holds syntax outside the subset. What the reader
    reads past is logged once the document is read, so a refusal comes first.
    """
    _check_dialect(text)
    program = parse(text)
    try:
        reader = _Reader(program, text)
        errors = program.errors + reader.declaration_errors()
    except CatalaError as error:
        errors = [*program.errors, error]
    if errors:
        raise min(errors, key=lambda e: e.line)
    log = log if log is not None else ImportLog("catala", strict=True)
    for scope in program.scopes.values():
        if scope.test:
            reader.note(
                "lost",
                "Catala #[test] scope",
                scope.line,
                f"the test scope {scope.name} checks the rules and is not one: the model "
                "holds rules only (DECISIONS D21)",
            )
    doc = reader.document()
    reader.log_notes(log, doc)
    return canonical(doc)


# Words that begin a line of code in Catala's other dialects (Catala 1.3's French and
# Polish lexers), and never in English.
_DIALECTS = {
    "French": ("déclaration", "champ d'application", "définition", "règle", "étiquette",
               "donnée", "entrée", "sortie", "interne", "contexte", "> Usage de"),
    "Polish": ("deklaracja", "zakres", "definicja", "reguła", "etykieta", "wyjątek",
               "wejście", "wyjście", "wewnętrzny", "kontekst", "> Użycie", "> Moduł"),
}  # fmt: skip
# Each dialect's words, each with its pattern: the word, then a space, a colon or the end.
_DIALECT_WORDS = {
    dialect: [(w, re.compile(re.escape(w) + r"(\s|:|$)")) for w in starts]
    for dialect, starts in _DIALECTS.items()
}
_FENCE = re.compile(r"[ \t]*```catala(-metadata)?[ \t]*")


def _check_dialect(text: str) -> None:
    """Refuse a program in another dialect of Catala by name, at its first line of code
    in that dialect, rather than at the first word the English lexer cannot read."""
    code = False
    for n, line in enumerate(text.split("\n"), 1):
        if line.strip().startswith("```"):
            code = bool(_FENCE.fullmatch(line))
            continue
        words = line.strip()
        if not (code or words.startswith(">")):
            continue
        for dialect, starts in _DIALECT_WORDS.items():
            found = next((w for w, pattern in starts if pattern.match(words)), None)
            if found:
                raise CatalaError(
                    n,
                    f"this is {dialect} Catala (`{found}`); this reader reads English Catala only",
                )


def _digest(text: str) -> str:
    """A named-information URI (RFC 6920) for the text, when nothing names its source."""
    raw = hashlib.sha256(text.encode("utf-8")).digest()
    return "ni:///sha-256;" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


@cache
def _prelude() -> dict[str, tuple[str, ...]]:
    """The writer's Belnap functions, token by token."""
    return {f.name: f.tokens for f in parse(writer._PRELUDE).functions.values()}  # noqa: SLF001


def _one_of_tokens() -> tuple[str, ...]:
    """The writer's optional `one_of` function, token by token."""
    block = f"```catala\n{writer._ONE_OF}\n```\n"  # noqa: SLF001
    return parse(block).functions["one_of"].tokens


def _words(name: str) -> list[str]:
    """The words of a CamelCase name."""
    return [w.lower() for w in re.findall(r"[A-Z][a-z']*|[a-z']+|[0-9]+", name)] or [name]


def _key(name: str) -> str:
    key = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
    return key if key[:1].isalpha() else f"v{key}"


def _truth(node: Node) -> str | None:
    """true, false or unknown for a constant, None for anything else."""
    if node.kind == "lit" and node.extra == "bool":
        return "true" if node.text in _TRUE else "false"
    if node.kind == "ctor" and not node.args and node.extra in ("", "Answer"):
        return {"Yes": "true", "No": "false", "Unknown": "unknown"}.get(node.text)
    return None


def _unwrap(node: Node) -> Node:
    while node.kind == "paren":
        node = node.args[0]
    return node


def _chain(node: Node, op: str) -> list[Node]:
    """The operands of a run of one operator, as Catala's right-associative parse gives."""
    if node.kind == "bin" and node.text == op:
        return [node.args[0], *_chain(node.args[1], op)]
    return [node]


def _junction(op: str, formulas: list[dict]) -> dict:
    return formulas[0] if len(formulas) == 1 else {"op": op, "formulas": formulas}


def _split_note(text: str) -> tuple[str, str | None]:
    """A writer's note `<where>: "<quote>"` as (where, quote); no quote gives None."""
    for found in re.finditer(r': "', text):
        try:
            quote = json.loads(text[found.start() + 2 :])
        except ValueError:
            continue
        if isinstance(quote, str):
            return text[: found.start()], quote
    return text, None


@dataclass
class _Statement:
    key: str
    body: dict
    labels: list[str] = field(default_factory=list)
    targets: list[tuple[str, int]] = field(default_factory=list)  # (label, line) it overrides


class _Reader:
    def __init__(self, program: Program, text: str) -> None:
        self.program = program
        self.answer = self._answer_dialect()
        self.source = self._primary_source(text)
        self.roles: dict[str, dict] = {}
        self._check_functions()
        # What the reader reads past: (level, construct, line, detail, anchor), where the
        # anchor is (an object put in the document, its construct or None, a sub-place).
        self.notes: list[tuple[str, str, int, str, tuple | None]] = []

    def note(
        self, level: str, construct: str, line: int, detail: str, anchor: tuple | None = None
    ) -> None:
        self.notes.append((level, construct, line, detail, anchor))

    def log_notes(self, log: ImportLog, doc: dict) -> None:
        """Log the notes in line order, each with its place in the model if it has one."""
        if not self.answer:
            for line, kind, _ in self.program.unread:
                construct = f"Catala {kind}"
                self.note("lost", construct, line, _UNREAD[kind])
        places = _places(doc)
        for level, construct, line, detail, anchor in sorted(self.notes, key=lambda n: n[2]):
            model = _model_place(places, anchor) if anchor else None
            add = log.lose if level == "lost" else log.approximate
            add(construct, f"line {line}", detail, model)

    # The document.

    def document(self) -> dict:
        scopes = [s for s in self.program.scopes.values() if not s.test]
        known = {s.name for s in self.program.scopes.values()}
        for scope, definition in self.program.definitions:
            if scope not in known:
                raise CatalaError(definition.line, f"scope `{scope}` is never declared")
        readers = [_Scope(self, s) for s in scopes]
        for scope in readers:
            scope.prepare()
        prefix = sum(1 for r in readers if r.statement_vars) > 1
        taken: set[str] = set()
        statements = [s for r in readers for s in r.statements(prefix, taken)]
        for scope in readers:
            scope.note_unused()
        if not statements and not self._prelude_only():
            line = scopes[0].line if scopes else 1
            raise CatalaError(line, f"no scope has a condition or enumeration output; {WHY}")
        doc = {"profile_version": VERSION, "primary_source": self.source}
        if self.roles:
            doc["roles"] = list(self.roles.values())
        doc["statements"] = statements
        return doc

    def _prelude_only(self) -> bool:
        """Whether the program is the writer's prelude and nothing else: what it writes
        for a reading with no statements, which reads back as one (D25)."""
        program = self.program
        nothing_else = not program.scopes and not program.structures and not program.definitions
        prelude = set(program.enums) == {"Answer"} and set(program.functions) == set(_prelude())
        return self.answer and nothing_else and prelude

    def declaration_errors(self) -> list[CatalaError]:
        """Outputs whose type is a computed value, in every scope that is not a test."""
        scopes = [_Scope(self, s) for s in self.program.scopes.values() if not s.test]
        return [error for scope in scopes for error in scope.output_errors()]

    def _primary_source(self, text: str) -> dict:
        literate = self.program.literate
        found = _SOURCE.fullmatch(literate.first_law or "")
        if not found:
            return {"same_as": _digest(text)}
        source = {"same_as": found.group(1)}
        title = literate.title
        if title and title != found.group(1):
            source["title"] = title
        for key, value in (("version_date", found.group(2)), ("language", found.group(3))):
            if value:
                source[key] = value
        return source

    # The writer's declarations.

    def _answer_dialect(self) -> bool:
        answer = self.program.enums.get("Answer")
        if answer is None or [(c, a) for c, a, _ in answer.ctors] != [
            ("Yes", False),
            ("No", False),
            ("Unknown", False),
        ]:
            return False
        functions = self.program.functions
        return all(
            name in functions and functions[name].tokens == tokens
            for name, tokens in _prelude().items()
        )

    def _check_functions(self) -> None:
        for function in self.program.functions.values():
            if self.answer and function.name in _prelude():
                continue
            if self.answer and function.name == "one_of" and function.tokens == _one_of_tokens():
                continue
            if self.answer and function.name == "kind_of" and "Party" in self.program.enums:
                self.roles = self._roles(function.body)
                continue
            raise CatalaError(
                function.line, f"a top-level declaration (`{function.name}`) is outside the subset"
            )
        if self.answer and "Party" in self.program.enums and not self.roles:
            self.roles = self._roles(None)

    def _roles(self, kind_of: Node | None) -> dict[str, dict]:
        """The Party enumeration as roles, and `kind_of` as their parents."""
        party = self.program.enums["Party"]
        roles = {}
        for ctor, content, line in party.ctors:
            if content:
                raise CatalaError(line, "a party constructor with content is outside the subset")
            roles[ctor] = {"key": "_".join(_words(ctor)), "label": " ".join(_words(ctor))}
        if kind_of is not None:
            for ctor, parent in _parents(kind_of, set(roles)).items():
                roles[ctor]["sub_class_of"] = roles[parent]["key"]
        for ctor, link in self._role_sources(party).items():
            roles[ctor]["source"] = link
        return roles

    def _role_sources(self, party: Enum) -> dict[str, dict]:
        found = {}
        lines = [(line, ctor) for ctor, _, line in party.ctors]
        for line, text in party.block.comments:
            if not text.startswith("Defined in "):
                continue
            before = [ctor for at, ctor in lines if at < line]
            if before:
                found[before[-1]] = self.link(text.removeprefix("Defined in "))
        return found

    # Provenance in the writer's regular form.

    def link(self, note: str) -> dict:
        """A source link from a writer's note: `<where>` or `<where>: "<quote>"`."""
        where, quote = _split_note(note)
        link = self.where(where)
        if quote:
            link["quote"] = quote
        return link

    def where(self, where: str) -> dict:
        primary = self.source["same_as"]
        if where == primary:
            return {"system_source": primary}
        found = re.fullmatch(r"(.+) of ([A-Za-z][A-Za-z0-9+.-]*:\S+)", where)
        if found:
            return {"system_source": found.group(2), "ref_id": found.group(1)}
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9+.-]*:\S+", where):
            return {"system_source": where}
        return {"system_source": primary, "ref_id": where}


def _parents(kind_of: Node, ctors: set[str]) -> dict[str, str]:
    """`kind_of`'s match, as the writer writes it: each party to its parent, if any."""
    arms = kind_of.args[1:] if kind_of.kind == "match" else ()
    subject = kind_of.args[0] if arms else None
    if subject is None or subject.kind != "var" or {a.text for a in arms} != ctors:
        raise CatalaError(kind_of.line, "`kind_of` is not in the writer's shape")
    parents = {}
    for arm in arms:
        body = arm.args[0]
        if body.kind == "ctor" and body.text == "Absent" and not body.args:
            continue
        inner = body.args[0] if body.kind == "ctor" and body.text == "Present" else None
        if inner is None or inner.kind != "ctor" or inner.text not in ctors:
            raise CatalaError(body.line, "`kind_of` is not in the writer's shape")
        parents[arm.text] = inner.text
    return parents


class _Scope:
    """One scope: its variables, and the statements its definitions make."""

    def __init__(self, reader: _Reader, scope: ScopeDecl) -> None:
        self.reader = reader
        self.scope = scope
        self.defs: dict[str, list[Definition]] = {}
        for name, definition in reader.program.definitions:
            if name == scope.name:
                self.defs.setdefault(definition.var, []).append(definition)
        self.boolean = _BOOLEAN | ({"Answer"} if reader.answer else set())
        self.extras = _Extras(self) if reader.answer else None
        self.local: set[str] = set()
        self.statement_vars: list[str] = []
        self.key_of: dict[str, str] = {}
        self.homes: dict[str, Definition] = {}
        self.enum_keys: dict[tuple[str, str], list[str]] = {}
        self.overrides: list[tuple[str, str]] = []  # (overrider, overridden) variables
        self.atoms: dict[str, dict] = {}
        self.used: set[str] = set()  # inputs and local definitions a condition reads

    def note_unused(self) -> None:
        """Inputs no condition reads, and internal variables that are neither a
        statement nor read: the model has nothing of them. A local definition's
        docstring goes with its name, which the model does not keep either."""
        reader = self.reader
        for decl in self.scope.vars.values():
            claimed = self.extras is not None and self.extras.claims(decl)
            if decl.name in self.statement_vars or claimed or self._writers(decl.name):
                continue
            if decl.name not in self.used:
                kind = "input" if decl.io.startswith(("input", "context")) else "internal variable"
                what = (
                    "no condition reads it"
                    if kind == "input"
                    else "nothing the model holds uses it"
                )
                why = f"`{decl.name}` is declared, but {what}; not carried"
                reader.note("lost", f"Catala {kind}", decl.line, why)
            elif decl.name in self.local and decl.docs and not reader.answer:
                why = f"the docstring of `{decl.name}`, which is read in place; not carried"
                reader.note("lost", "Catala docstring", decl.doc_line, why)

    def prepare(self) -> None:
        """Sort the variables into statements and local definitions."""
        candidates = _first_error(self._check_definitions, self._candidates)
        self.local = {v for v in candidates if self._is_local(v)}
        self.statement_vars = [v for v in candidates if v not in self.local]

    def output_errors(self) -> list[CatalaError]:
        errors = []
        for decl in self.scope.vars.values():
            if not decl.io.endswith("output") or self._rule_shaped(decl):
                continue
            if not (self.extras and self.extras.claims(decl)):
                why = f"`{decl.name}` is an output of type {decl.type}; {WHY}"
                errors.append(CatalaError(decl.line, why))
        return errors

    def var(self, name: str, line: int) -> VarDecl:
        found = self.scope.vars.get(name)
        if found is None:
            raise CatalaError(line, f"`{name}` is not a variable of scope `{self.scope.name}`")
        return found

    def _check_definitions(self) -> None:
        for name, defs in self.defs.items():
            decl = self.var(name, defs[0].line)
            if decl.io.startswith(("input", "context")):
                what = "an input" if decl.io.startswith("input") else "a context variable"
                raise CatalaError(defs[0].line, f"a definition of {what} is outside the subset")

    def _rule_shaped(self, decl: VarDecl) -> bool:
        return decl.type in self.boolean or decl.type in self.reader.program.enums

    def _candidates(self) -> list[str]:
        """The variables that are statements or local definitions, in declaration order."""
        found = []
        for decl in self.scope.vars.values():
            if decl.io.startswith(("input", "context")):
                continue
            if self.extras and self.extras.claims(decl):
                continue
            if not self._rule_shaped(decl):
                continue  # an output of this kind is refused by output_errors
            if decl.name not in self.defs:
                raise CatalaError(decl.line, f"`{decl.name}` is never defined")
            found.append(decl.name)
        return found

    def _writers(self, name: str) -> bool:
        """The writer's `<s>_applies`, `<s>_unopposed`, `<s>_scope` and `<s>_conditions`
        variables: the reader reads each where it is used, and the model needs no name
        for it."""
        if not self.reader.answer:
            return False
        found = _APPLIES.fullmatch(name) or _WRITERS.fullmatch(name)
        return found is not None and found.group(1) in self.statement_vars

    def _is_local(self, name: str) -> bool:
        """An internal variable with one unconditional definition: read in place."""
        decl, defs = self.scope.vars[name], self.defs[name]
        plain = len(defs) == 1 and defs[0].condition is None and defs[0].exception is None
        return decl.io == "internal" and plain and decl.type in self.boolean

    # Statements.

    def statements(self, prefix: bool, taken: set[str]) -> list[dict]:
        built: dict[str, list[_Statement]] = {}
        for name in self.statement_vars:
            built[name] = self._main(name, prefix, taken)
        for name in self.statement_vars:
            built[name] += self._exceptions(name, built[name], prefix, taken)
        if self.extras:
            self.extras.attach(built)
        self._relate(built)
        return [s.body for group in built.values() for s in group]

    def _claim(self, base: str, prefix: bool, taken: set[str]) -> str:
        base = _key(f"{self.scope.name}.{base}" if prefix else base)
        key, n = base, 1
        while key in taken:
            n += 1
            key = f"{base}_{n}"
        taken.add(key)
        return key

    def _main(self, name: str, prefix: bool, taken: set[str]) -> list[_Statement]:
        decl, defs = self.scope.vars[name], self.defs[name]
        described = self._description(decl)
        if decl.type in self.boolean:
            home = next((d for d in defs if d.exception is None), defs[0])
            key = self._claim(self._home_key(name, home), prefix, taken)
            self.key_of[name], self.homes[name] = key, home
            return [_Statement(key, {"key": key, "home": home} | described)]
        found = []
        for d in defs:
            ctor = self._constructor(decl, d)
            key = self._claim(d.label or f"{name}_{ctor}", prefix, taken)
            self.enum_keys.setdefault((name, ctor), []).append(key)
            found.append(_Statement(key, {"key": key, "home": d, "ctor": ctor} | described))
        return found

    def _description(self, decl: VarDecl) -> dict:
        """The output's docstring, words for people about it, is the description. In the
        writer's files it is the docstring's JSON string line, after `Whether … holds.`"""
        lines = [line for doc in decl.docs for line in doc.split("\n")]
        if self.extras:
            lines = [line for line in lines if line.startswith('"')]
            words = json.loads(lines[0]) if lines else None
            if lines and not (isinstance(words, str) and words):
                raise CatalaError(decl.line, "the output's description is not a string")
        else:
            words = "\n".join(lines).strip()
        return {"description": words} if words else {}

    def _home_key(self, name: str, home: Definition) -> str:
        """The writer's `<provision> (<key>)` heading names the statement's key."""
        found = _KEYED.fullmatch(home.block.heading or "")
        return found.group(2) if found and _names(found.group(2), name) else name

    def _constructor(self, decl: VarDecl, d: Definition) -> str:
        enum = self.reader.program.enums[decl.type]
        value = _unwrap(d.value)
        names = {c for c, content, _ in enum.ctors if not content}
        if value.kind != "ctor" or value.args or value.text not in names:
            why = f"`{decl.name}` is given a value other than a constructor of {decl.type}"
            raise CatalaError(d.line, why)
        return value.text

    def _exceptions(
        self, name: str, group: list[_Statement], prefix: bool, taken: set[str]
    ) -> list[_Statement]:
        """The statements of a variable's exceptions that are not its own conditions."""
        main = group[0]
        if self.scope.vars[name].type not in self.boolean:
            for s in group:
                d = s.body.pop("home")
                s.body.update(self._enumerated(name, s, d))
            return []
        home = main.body.pop("home")
        defs = self.extras.own(name) if self.extras else self.defs[name]
        body, used = self._own(name, home, defs)
        main.body.update(body)
        main.labels = [d.label for d in defs if d.label and (d.exception is None or d in used)]
        found = []
        for d in defs:
            if d.exception is None or d in used:
                continue
            key = self._claim(d.label or f"{name}_exception", prefix, taken)
            statement = _Statement(key, {"key": key}, [d.label] if d.label else [])
            statement.body.update(self._exception(name, d))
            statement.targets.append((d.exception or "", d.line))
            found.append(statement)
        return found

    def _enumerated(self, name: str, s: _Statement, d: Definition) -> dict:
        s.labels = [d.label] if d.label else []
        if d.exception is not None:
            s.targets.append((d.exception, d.line))
        body = self._body(None, f"{name} is {s.body.pop('ctor')}", d)
        if d.condition is not None:
            body["if"] = self.formula(d.condition, d)
        return body

    def _exception(self, name: str, d: Definition) -> dict:
        truth = _truth(_unwrap(d.value))
        if truth not in ("true", "false"):
            raise CatalaError(
                d.line, f"an exception that gives `{name}` a value other than yes or no"
            )
        body = self._body(None, f"{name} is {d.block.words(d.value)}", d)
        if d.condition is not None:
            body["if"] = self.formula(d.condition, d)
        return body

    def _body(self, var: str | None, action: str, d: Definition) -> dict:
        return {
            "modality": None,
            "bearer": None,
            "action": {"text": action},
            "source": self.statement_source(d, var),
        }

    def _own(
        self, name: str, home: Definition, defs: list[Definition]
    ) -> tuple[dict, list[Definition]]:
        """The statement's own conditions, from its base definitions and the exceptions
        that only fill in a base of Unknown or false."""
        base = [d for d in defs if d.exception is None]
        if not base:
            raise CatalaError(defs[0].line, f"`{name}` has exceptions but no base definition")
        body = self._body(name, name, home)
        if self.extras:
            self.extras.annotate(name, home, body)
        scoped = self._scoped(name, base, defs) if self.extras else None
        if scoped is not None:
            body["scope"], found, closed, used = scoped
        elif len(base) == 1 and base[0].condition is None:
            found, closed, used = self._single(name, base[0], defs)
        else:
            found, closed, used = self._cases(name, base, defs)
        if found is not None:
            body["if"], body["closed"] = found, closed
        return body, used

    def _scoped(
        self, name: str, base: list[Definition], defs: list[Definition]
    ) -> tuple[dict, dict | None, bool, list[Definition]] | None:
        """The writer's statement with a scope, if it is one: a base of Unknown, and one
        exception under `<name>_scope = Yes` that gives Yes (an open statement, perhaps
        with its conditions as a second conjunct) or the conditions' answer (closed)."""
        if len(base) != 1 or base[0].condition is not None:
            return None
        if _truth(_unwrap(base[0].value)) != "unknown":
            return None
        filled = [e for e in defs if _fills(e, base[0]) and e.condition is not None]
        if len(filled) != 1:
            return None
        d = filled[0]
        parts = _chain(_unwrap(d.condition), "and")
        test = _unwrap(parts[0])
        if not (self._is_yes_test(test) and _is_scope_of(name, _unwrap(test.args[0]))):
            return None
        scope = self.formula(test.args[0], d)
        if _truth(_unwrap(d.value)) == "true" and len(parts) <= 2:
            rest = self.formula(parts[1], d) if len(parts) == 2 else None
            return scope, rest, False, [d]
        if _truth(_unwrap(d.value)) is None and len(parts) == 1:
            return scope, self.formula(d.value, d), True, [d]
        raise CatalaError(d.line, f"`{name}` has a scope the reader cannot read")

    def _single(
        self, name: str, d: Definition, defs: list[Definition]
    ) -> tuple[dict | None, bool, list[Definition]]:
        truth = _truth(_unwrap(d.value))
        if truth is None:
            return self.formula(d.value, d), True, []
        if truth == "true":
            return None, False, []
        filled = [e for e in defs if _fills(e, d) and _truth(_unwrap(e.value)) == "true"]
        if not filled:
            raise CatalaError(
                d.line, f"`{name}` never holds: it is always {d.block.words(d.value)}"
            )
        return self._either(filled), truth == "false", filled

    def _cases(
        self, name: str, base: list[Definition], defs: list[Definition]
    ) -> tuple[dict | None, bool, list[Definition]]:
        """Conditional definitions that say yes, with at most one unconditional no."""
        cases, default = [], None
        for d in base:
            truth = _truth(_unwrap(d.value))
            if d.condition is not None and truth == "true":
                cases.append(d)
            elif d.condition is None and truth == "false" and default is None:
                default = d
            else:
                why = f"a definition of `{name}` the reader cannot read as a condition"
                raise CatalaError(
                    d.line, f"{why}: only conditions that say yes, and one default no"
                )
        used = [e for e in defs if default and _fills(e, default)]
        used = [e for e in used if _truth(_unwrap(e.value)) == "true"]
        closed = default is not None or self.scope.vars[name].type == "condition"
        return self._either(cases + used), closed, used

    def _either(self, defs: list[Definition]) -> dict | None:
        if any(d.condition is None for d in defs):
            return None
        return _junction("or", [self.formula(d.condition, d) for d in defs])

    def _relate(self, built: dict[str, list[_Statement]]) -> None:
        owners: dict[str, dict[str, list[str]]] = {}
        for name, group in built.items():
            labels = owners.setdefault(name, {"": [s.key for s in group if not s.targets]})
            for s in group:
                for label in s.labels:
                    labels.setdefault(label, []).append(s.key)
        for name, group in built.items():
            for s in group:
                for label, line in s.targets:
                    keys = owners[name].get(label)
                    if not keys:
                        raise CatalaError(
                            line, f"an exception to `{label}`, which no definition has"
                        )
                    for key in keys:
                        _add_relation(s.body, key, None)
        for overrider, target in self.overrides:
            source = self.extras.relation_source(overrider, target) if self.extras else None
            for s in built[overrider][:1]:
                _add_relation(s.body, self.key_of[target], source)

    def statement_source(self, d: Definition, var: str | None) -> dict:
        heading, law = d.block.heading, d.block.law
        link = {"system_source": self.reader.source["same_as"]}
        found = _KEYED.fullmatch(heading or "")
        if var and found and _names(found.group(2), var):
            link = self.reader.where(found.group(1))
        elif heading:
            link["ref_id"] = heading
            self._note_outer(d, link)
        quote = self.extras.law(d.block) if self.extras else law
        if quote:
            link["quote"] = quote
        return link

    def _note_outer(self, d: Definition, link: dict) -> None:
        """A provision read from its own heading leaves out the headings above it (the
        document's title names the act, and is not one of them)."""
        title = self.reader.program.literate.title
        outer = [h for h in d.block.outer if h != title]
        if outer and not self.reader.answer:
            why = (
                f"the provision is read as its own heading, {d.block.heading!r}; the headings "
                f"above it ({' > '.join(outer)}) are not carried"
            )
            self.reader.note("approximated", "Catala heading", d.line, why, (link, None, ""))

    # Conditions.

    def formula(self, node: Node, d: Definition, seen: tuple[str, ...] = ()) -> dict:
        node = _unwrap(node)
        if node.kind == "bin" and node.text in ("and", "or"):
            parts = [self.formula(c, d, seen) for c in _chain(node, node.text)]
            return _junction(node.text, parts)
        if node.kind == "bin" and node.text == "xor":
            return {
                "op": "xor",
                "formulas": [
                    self.formula(node.args[0], d, seen),
                    self.formula(node.args[1], d, seen),
                ],
            }
        if node.kind == "not":
            return {"op": "neg", "formulas": [self.formula(node.args[0], d, seen)]}
        if node.kind == "call":
            return self._call(node, d, seen)
        if node.kind == "var":
            return self._variable(node, d, seen)
        if self._is_yes_test(node):
            return self.formula(node.args[0], d, seen)
        if node.kind == "test" and _unwrap(node.args[0]).kind == "var":
            enumerated = self._enumerated_test(node, d)
            if enumerated is not None:
                return enumerated
        if node.kind in ("bin", "test", "dot") and node.text != "xor":
            return self._data_atom(node, d)
        words = d.block.words(node)
        raise CatalaError(node.line, f"`{words}` is not a condition the reader can read")

    def _is_yes_test(self, node: Node) -> bool:
        if not (self.reader.answer and node.kind == "bin" and node.text == "="):
            return False
        return _truth(_unwrap(node.args[1])) == "true" and node.args[1].kind == "ctor"

    def _call(self, node: Node, d: Definition, seen: tuple[str, ...]) -> dict:
        function, args = _unwrap(node.args[0]), node.args[1:]
        name = function.text if function.kind == "var" else ""
        if self.reader.answer and name == "negation" and len(args) == 1:
            return {"op": "neg", "formulas": [self.formula(args[0], d, seen)]}
        items = _unwrap(args[0]) if len(args) == 1 else None
        if (
            self.reader.answer
            and name in ("all_of", "any_of", "one_of")
            and items
            and items.kind == "list"
        ):
            op = {"all_of": "and", "any_of": "or", "one_of": "xor"}[name]
            return {"op": op, "formulas": [self.formula(c, d, seen) for c in items.args]}
        raise CatalaError(node.line, f"a call of `{d.block.words(function)}` is outside the subset")

    def _variable(self, node: Node, d: Definition, seen: tuple[str, ...]) -> dict:
        decl = self.var(node.text, node.line)
        if decl.io.startswith(("input", "context")):
            if decl.type not in self.boolean:
                why = f"`{decl.name}`, an input of type {decl.type}, is not a condition"
                raise CatalaError(node.line, why)
            return self._input(decl, d)
        if decl.name in self.local and decl.name not in seen:
            local = self.defs[decl.name][0]
            self.used.add(decl.name)
            found = self.formula(local.value, local, (*seen, decl.name))
            if not self._writers(decl.name):
                why = f"`{decl.name}` is read in place: the model keeps its condition, not its name"
                anchor = (found, None, "")
                self.reader.note("approximated", "Catala local definition", local.line, why, anchor)
            return found
        if decl.name in self.key_of and decl.type in self.boolean:
            return {
                "op": "atom",
                "kind": "holds",
                "rel": decl.name,
                "target": self.key_of[decl.name],
            }
        if decl.name in self.statement_vars:
            why = f"`{decl.name}` is an enumeration: test it with `with pattern`"
            raise CatalaError(node.line, why)
        raise CatalaError(node.line, f"the condition depends on `{decl.name}`, which {_what(decl)}")

    def _input(self, decl: VarDecl, d: Definition) -> dict:
        first = decl.name not in self.atoms
        if first:
            docs = _InputDocs(self, decl)
            self.atoms[decl.name] = docs.atom()
        self.used.add(decl.name)
        atom = dict(self.atoms[decl.name])
        if "source" not in atom and not self.reader.answer:
            link = self._link(d)
            if link:
                atom["source"] = link
        if first and docs.prose and not self.reader.answer:
            why = f"words in the docstring of `{decl.name}` the atom has no place for; not carried"
            self.reader.note("lost", "Catala docstring", decl.doc_line, why, (atom, None, ""))
        return atom

    def _link(self, d: Definition) -> dict | None:
        if not d.block.heading:
            return None
        return {"system_source": self.reader.source["same_as"], "ref_id": d.block.heading}

    def _enumerated_test(self, node: Node, d: Definition) -> dict | None:
        """`v with pattern C` on an enumeration output: whether a statement for C holds."""
        decl = self.var(_unwrap(node.args[0]).text, node.line)
        if decl.io.startswith(("input", "context")) or decl.name not in self.statement_vars:
            return None
        keys = self.enum_keys.get((decl.name, node.text))
        if not keys:
            raise CatalaError(node.line, f"no definition gives `{decl.name}` the value {node.text}")
        rel = d.block.words(node)
        atoms = [{"op": "atom", "kind": "holds", "rel": rel, "target": key} for key in keys]
        return _junction("or", atoms)

    def _data_atom(self, node: Node, d: Definition) -> dict:
        self._check_data(node, d)
        atom = {"op": "atom", "kind": "fact", "rel": d.block.words(node)}
        link = None if self.reader.answer else self._link(d)
        if link:
            atom["source"] = link
        construct, what = _DATA[_unwrap(node).kind]
        why = (
            f"{what} on the program's data is read as a fact in its words, which a person "
            "supplies; the model does not compute it (DECISIONS D16)"
        )
        self.reader.note("approximated", construct, node.line, why, (atom, "fact", ""))
        return atom

    def _check_data(self, node: Node, d: Definition) -> None:
        """A comparison may read inputs and constants, never a value the program computes."""
        node = _unwrap(node)
        if node.kind == "var":
            decl = self.var(node.text, node.line)
            if not decl.io.startswith(("input", "context")):
                why = f"the condition depends on `{decl.name}`, which {_what(decl)}"
                raise CatalaError(node.line, why)
            self.used.add(decl.name)
            return
        if node.kind in ("lit", "ctor") and not node.args:
            return
        if node.kind not in ("bin", "dot", "test", "minus") or node.text in ("and", "or", "xor"):
            words = d.block.words(node)
            raise CatalaError(node.line, f"`{words}` is not a comparison the reader can read")
        for child in node.args:
            self._check_data(child, d)


def _first_error(*steps: Callable[[], list[str] | None]) -> list[str]:
    """Run each step; if any refuse, raise the refusal with the earliest line. Returns
    the last step's result."""
    errors: list[CatalaError] = []
    result: list[str] | None = None
    for step in steps:
        try:
            result = step()
        except CatalaError as error:
            errors.append(error)
    if errors:
        raise min(errors, key=lambda e: e.line)
    return result or []


def _what(decl: VarDecl) -> str:
    if decl.type in _BOOLEAN or decl.type == "Answer":
        return "is not a statement the reader made"
    return f"is a {decl.type} value the program computes; {WHY}"


def _names(key: str, var: str) -> bool:
    """Whether the writer would name a statement with this key `var` (perhaps numbered)."""
    return re.fullmatch(re.escape(writer.snake(key)) + r"(_\d+)?", var) is not None


def _is_scope_of(name: str, node: Node) -> bool:
    """Whether a variable is the writer's scope of statement variable `name`."""
    pattern = re.escape(name) + r"_scope(_\d+)?"
    return node.kind == "var" and re.fullmatch(pattern, node.text) is not None


def _fills(exception: Definition, base: Definition) -> bool:
    """Whether an exception is to this base definition."""
    if exception.exception is None:
        return False
    return exception.exception == "" or exception.exception == base.label


def _add_relation(body: dict, target: str, source: dict | None) -> None:
    relations = body.setdefault("relations", [])
    if any(r["target"] == target and r["type"] == "override" for r in relations):
        return
    relation = {"type": "override", "target": target, "inferred": source is None}
    if source:
        relation["source"] = source
    relations.append(relation)


class _InputDocs:
    """An input's docstring: its kind, its exact words and where they come from."""

    def __init__(self, scope: _Scope, decl: VarDecl) -> None:
        self.scope = scope
        self.decl = decl
        self.lines = [line for doc in decl.docs for line in doc.split("\n")]
        self.prose: list[str] = []  # lines that say nothing the atom holds

    def atom(self) -> dict:
        atom = {"op": "atom", "kind": "fact", "rel": self.decl.name}
        if self.lines and _JUDGEMENT.match(self.lines[0]):
            atom["kind"] = "judgement"
        links = []
        for n, line in enumerate(self.lines):
            reference = _REFERENCE.fullmatch(line)
            if reference:
                atom["kind"], atom["target"] = "holds", self._target(reference.group(1))
                if reference.group(2):
                    atom["outcome"] = reference.group(2)
            elif line.startswith('"'):
                atom["rel"] = self._words(line)
            elif line.startswith("From "):
                links.append(self.scope.reader.link(line.removeprefix("From ")))
            elif not (n == 0 and atom["kind"] == "judgement") and line.strip():
                self.prose.append(line)
        if len(links) == 1:  # with several, the code does not say which use is which
            atom["source"] = links[0]
        return atom

    def _target(self, name: str) -> str:
        name = name.strip("`")
        if name in self.scope.key_of:
            return self.scope.key_of[name]
        if ":" in name:
            return name
        raise CatalaError(self.decl.line, f"the input refers to `{name}`, not a statement here")

    def _words(self, line: str) -> str:
        try:
            words = json.loads(line)
        except ValueError:
            raise CatalaError(self.decl.line, "the input's quoted words are not a string") from None
        if not isinstance(words, str) or not words:
            raise CatalaError(self.decl.line, "the input's quoted words are not a string")
        return words


_KINDS = ("deadline", "standard", "period", "recurring", "from_date", "until")
_TIME_ROLES = {
    "duration": {kind: kind for kind in _KINDS},
    "date": {
        **{f"{kind}_date": kind for kind in _KINDS},
        **{name: kind for kind, name in writer._DATE_NAMES.items()},  # noqa: SLF001
    },
}


class _Extras:
    """The Catala writer's shapes beyond plain Catala, read only in a file that declares
    the writer's Answer type and Belnap functions."""

    def __init__(self, scope: _Scope) -> None:
        self.scope = scope
        self.parts: dict[str, tuple[str, str]] = {}  # variable: (role, statement variable)
        self.kept: dict[str, list[Definition]] = {}
        self.answers = [
            v.name for v in scope.scope.vars.values() if v.io == "output" and v.type == "Answer"
        ]

    def claims(self, decl: VarDecl) -> bool:
        """Whether a variable is a part of a statement (its requirements, a party or a
        time), and so not a statement itself."""
        if decl.io != "output":
            return False
        base = re.sub(r"_\d+$", "", decl.name)
        for stem in sorted(self.answers, key=len, reverse=True):
            rest = base[len(stem) + 1 :] if base.startswith(stem + "_") else None
            role = self._role(decl.type, rest) if rest and stem != decl.name else None
            if role:
                self.parts[decl.name] = (role, stem)
                return True
        return False

    def _role(self, type_: str, rest: str) -> str | None:
        if type_ == "Answer" and rest == "requirements":
            return "requirements"
        if type_ == "Party" and rest in ("bearer", "counterparty"):
            return rest
        if type_ in _TIME_ROLES and rest in _TIME_ROLES[type_]:
            return f"{type_}:{_TIME_ROLES[type_][rest]}"
        return None

    def attach(self, built: dict[str, list[_Statement]]) -> None:
        for name, (role, stem) in self.parts.items():
            defs = self.scope.defs.get(name, [])
            if len(defs) != 1 or defs[0].condition is not None or defs[0].exception is not None:
                line = defs[0].line if defs else self.scope.scope.vars[name].line
                raise CatalaError(line, f"`{name}` needs exactly one plain definition")
            body = built[stem][0].body
            if role == "requirements":
                _requirements(body, self.scope.formula(defs[0].value, defs[0]))
            elif role in ("bearer", "counterparty"):
                field_ = "bearer" if role == "bearer" else "auxiliary_party"
                body[field_] = self._party(defs[0])
            else:
                _time(body, role.split(":")[1], defs[0])

    def _party(self, d: Definition) -> str:
        value = _unwrap(d.value)
        roles = self.scope.reader.roles
        if value.kind != "ctor" or value.args or value.text not in roles:
            raise CatalaError(d.line, "a party that is not a constructor of Party")
        return roles[value.text]["key"]

    # Overrides.

    def own(self, name: str) -> list[Definition]:
        """A statement's definitions without the writer's override shapes, which become
        relations: exceptions that give No when an overrider applies, their Unknown
        twins, and definitions of equal priority for overrides in a cycle."""
        if name not in self.kept:
            kept, labels = [], set()
            for d in self.scope.defs[name]:
                overriders = self._overriders(d)
                if overriders:
                    self.scope.overrides += [(o, name) for o in overriders]
                    labels.add(d.label)
                else:
                    kept.append(d)
            self.kept[name] = [d for d in kept if not _twin(d, labels)]
        return self.kept[name]

    def _overriders(self, d: Definition) -> list[str]:
        if d.condition is None or _truth(_unwrap(d.value)) != "false":
            return []
        found: list[str] = []
        for conjunct in _chain(_unwrap(d.condition), "and"):
            conjunct = _unwrap(conjunct)
            if not (conjunct.kind == "bin" and conjunct.text == "="):
                return []
            if _truth(_unwrap(conjunct.args[1])) != "true":
                return []
            found += self._applies(_unwrap(conjunct.args[0]))
        return list(dict.fromkeys(found))

    def _applies(self, node: Node) -> list[str]:
        """The statements whose `_applies` or `_unopposed` a test names, if it names only
        those; else nothing."""
        names = [node]
        if node.kind == "call" and _unwrap(node.args[0]).text == "any_of":
            items = _unwrap(node.args[1]) if len(node.args) == 2 else node
            names = list(items.args) if items.kind == "list" else [node]
        found = []
        for item in names:
            matched = _APPLIES.fullmatch(item.text) if item.kind == "var" else None
            if not matched or matched.group(1) not in self.scope.statement_vars:
                return []
            found.append(matched.group(1))
        return found

    # Provenance notes.

    def annotate(self, name: str, home: Definition, body: dict) -> None:
        note = _notes(home.block).get("action")
        if note:
            body["action"]["source"] = self.scope.reader.link(note)

    def relation_source(self, overrider: str, target: str) -> dict | None:
        home = self.scope.homes.get(overrider)
        note = _notes(home.block)["relations"].get(target) if home else None
        return self.scope.reader.link(note) if note else None

    def law(self, block: Block) -> str | None:
        exact = _notes(block).get("exact")
        if exact:
            return _split_note(": " + exact)[1]
        law = block.law
        if law.startswith("Reading r") and "\n\n" in law:
            law = law.split("\n\n", 1)[1]
        return None if _NO_QUOTE.fullmatch(law) else law or None


def _twin(d: Definition, labels: set[str | None]) -> bool:
    """The writer's exception that turns a Yes into Unknown while an override is Unknown."""
    return d.exception is not None and d.label in labels and _truth(_unwrap(d.value)) == "unknown"


def _notes(block: Block) -> dict:
    """The writer's provenance comments in a block: the action's source, the law text
    exactly, and the source of each override, by the overridden variable."""
    notes: dict = {"relations": {}}
    current = None
    for _, text in block.comments:
        overrides = re.match(r"Overrides `([^`]+)`", text)
        if overrides or text.startswith("Reparation for"):
            current = overrides.group(1) if overrides else None
        elif text.startswith("Relation from ") and current:
            notes["relations"].setdefault(current, text.removeprefix("Relation from "))
            current = None
        elif text.startswith("Action from "):
            notes.setdefault("action", text.removeprefix("Action from "))
        elif text.startswith("The law text exactly: "):
            notes.setdefault("exact", text.removeprefix("The law text exactly: "))
    return notes


def _requirements(body: dict, tree: dict) -> None:
    """A statement's requirements. The writer adds the statement's time standard to them
    as the judgement `<key> is done <words>`; each such conjunct is a time standard again."""
    prefix = f"{body['key']} is done "
    parts = tree["formulas"] if tree["op"] == "and" else [tree]
    rest = []
    for part in parts:
        if part["op"] == "atom" and part["kind"] == "judgement" and part["rel"].startswith(prefix):
            item = {"kind": "standard", "paraphrase": part["rel"].removeprefix(prefix)}
            item |= {"duration": None, "comment": _STANDARD}
            body.setdefault("times", []).append(
                item | {k: v for k, v in part.items() if k == "source"}
            )
        else:
            rest.append(part)
    if len(rest) == len(parts):
        body["requirements"] = tree
    elif rest:
        body["requirements"] = rest[0] if len(rest) == 1 else _junction("and", rest)


def _time(body: dict, kind: str, d: Definition) -> None:
    """A duration or date output as a time item, merged with its partner when the
    writer gave one item both."""
    value, words = _unwrap(d.value), d.block.words(d.value)
    times = body.setdefault("times", [])
    last = times[-1] if times and times[-1]["kind"] == kind else None
    if value.kind == "lit" and value.extra == "duration":
        amount, unit = _DURATION.fullmatch(words).groups()
        duration = {"numeric_duration": int(amount), "unit_type": unit}
        if last and last["duration"] is None and "date" in last:
            last.update(duration=duration, paraphrase=f"{words}, {last['paraphrase']}")
            last.pop("comment")
            return
        times.append({"kind": kind, "paraphrase": words, "duration": duration})
    elif value.kind == "lit" and value.extra == "date":
        if last and last["duration"] is not None and "date" not in last:
            last.update(date=words.strip("|"), paraphrase=f"{last['paraphrase']}, {words}")
            return
        times.append(
            {
                "kind": kind,
                "paraphrase": words,
                "duration": None,
                "comment": _UNKNOWN_DATE,
                "date": words.strip("|"),
            }
        )
    else:
        raise CatalaError(d.line, "a time output that is not a constant duration or date")


def _places(doc: dict) -> dict[int, str]:
    """The place of each statement, statement source and condition in the document,
    by the identity of the object the reader put there."""
    places: dict[int, str] = {}
    for i, statement in enumerate(doc["statements"]):
        where = f"statements[{i}]"
        places[id(statement)] = where
        if isinstance(statement.get("source"), dict):
            places[id(statement["source"])] = f"{where}.source"
        for field_ in ("scope", "if", "requirements"):
            if isinstance(statement.get(field_), dict):
                _formula_places(statement[field_], f"{where}.{field_}", places)
    return places


def _formula_places(node: dict, where: str, places: dict[int, str]) -> None:
    places[id(node)] = where
    for k, child in enumerate(node.get("formulas", [])):
        _formula_places(child, f"{where}.formulas[{k}]", places)


_TREES = {"scope": "rule.scope", "if": "rule.if", "requirements": "requirements"}


def _model_place(places: dict[int, str], anchor: tuple) -> tuple[str, str] | None:
    """An anchor's construct and place in the model; None where the object did not stay
    in the document (a time standard taken out of the requirements, say)."""
    obj, construct, sub = anchor
    where = places.get(id(obj))
    if where is None:
        return None
    if construct is None and where.endswith(".source"):
        construct = "association"
    elif construct is None:
        op = obj["op"]
        tree = re.match(r"statements\[\d+\]\.(\w+)", where)
        construct = obj["kind"] if op == "atom" else "neg" if op == "neg" else _TREES[tree.group(1)]
    return construct, where + sub
