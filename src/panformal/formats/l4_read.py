"""The L4 reader: a documented subset of L4 into the internal model (docs/DECISIONS.md D12).

Two routes. A file panformal's L4 writer produced carries the model in
`-- panformal-model:` comments; when the code is exactly what the writer makes from them,
the reader returns that model, so a panformal round trip is exact. Otherwise the reader
reads the code alone: regulative rules (PARTY … MUST/MAY/SHANT/DO … PROVIDED … WITHIN …
HENCE … LEST), IF chains with one or more outcomes, boolean DECIDE rules, ASSUMEd inputs
and enumerated party types. Inputs may be of any type, and records may be declared: a
BOOLEAN field (`p's ok`) is a condition, and a comparison of inputs, fields and constants
(with arithmetic and percentages inside it) is one fact whose words are its code
(DECISIONS D23). `IMPORT prelude` and `IMPORT daydate` are accepted, and the modules of an
encoding split over several files are read with it when they are given (D34). Whatever falls
outside that subset is refused with the first line it is on, never read by guesswork;
test blocks (#EVAL, #ASSERT, …) are skipped and logged, whatever their syntax.

A rule's `@desc` lines are its statements' description, and `BREACH BY p BECAUSE "…"`
adds a line `Breach by p because …` to it (DECISIONS D20): BREACH itself is the end
state of a duty that is not met, not a reparation (D19). An input's `@desc` is read only
for its kind.
"""

import json
import re
from collections.abc import Mapping

from ..model import VERSION, canonical, is_external
from ..report import ImportLog
from . import l4 as writer
from .l4_program import File, Program
from .l4_syntax import (
    ARITHMETIC,
    COMPARISONS,
    Annotations,
    Assume,
    Binary,
    Breach,
    Comment,
    Consider,
    Declare,
    Deontic,
    Field,
    If,
    Just,
    L4Error,
    Literal,
    Name,
    Not,
    Paren,
    Percent,
    Record,
    Refuse,
    Rule,
    Token,
    lex,
    span,
    words,
)

TAG = "panformal-model:"
_PLACEHOLDER = writer._PLACEHOLDER  # noqa: SLF001  the writer's party for no bearer
_STANDARD = "a standard with no number, which L4 holds as a judgement in PROVIDED"
_MODAL_KINDS = {"MUST": "obligation", "MUST NOT": "prohibition", "SHANT": "prohibition"}
_WITHIN_REASON = "L4's WITHIN is a bare number on one timeline; the file states no unit"
# The reasons panformal's writer gives its REFUSEs: they say what the model already says.
_WRITERS_REASON = re.compile(
    r".+: its conditions are an open list, so when they fail it says nothing"
    r"|conflict: .+ and a rule that overrides it in a cycle both apply"
    r"|.+: outside its scope it says nothing"
)
# An input's `@desc reference: decided by … (performed)`, which the writer makes.
_ENDED = re.compile(r"(.*\S) \((performed|expired|breached)\)")
# How a step that starts its HENCE rules has ended. A MAY is not here: see `_hence`.
_HENCE_OUTCOME = {"obligation": "performed", "prohibition": "expired"}
_COMPARISON = (
    "a comparison, read as one fact whose words are its code: a person or system supplies "
    "whether it holds, and the model does not compute it (DECISIONS D23)"
)


def read(text: str, log: ImportLog | None = None, modules: Mapping[str, str] | None = None) -> dict:
    """Read L4 text into a model document, with the modules it imports, by name (D34).

    The source is the file's `@ref url`, or else a digest of the text: a file name is not
    an IRI, and a profile document names every source by one.
    """
    log = log if log is not None else ImportLog("l4", strict=True)
    program = Program(text, modules or {})
    main, *imported = program.files
    if any(c.text.startswith(TAG) for c in main.comments):
        return _stored(text, main.comments)
    try:
        _check_imported(imported)
        reader = _Reader(program)
        doc = reader.document()
    except L4Error as exc:
        raise program.placed(exc) from exc
    for file in program.files:
        _pend_file(reader, file)
    reader.log_into(log, doc)
    return canonical(doc)


def _check_imported(files: list[File]) -> None:
    """A module that carries its model in comments: reading its code alone, silently,
    would drop what only the comments hold."""
    for file in files:
        stored = next((c for c in file.comments if c.text.startswith(TAG)), None)
        if stored is not None:
            raise L4Error(
                stored.line,
                "panformal wrote this module and its model is in the comments, which are read "
                "only when the module is read on its own. Delete every `-- panformal-model:` "
                "comment to read its code as part of another file",
            )


def _pend_file(reader: "_Reader", file: File) -> None:
    """What the parser skipped, and the file's own annotations, for the log."""
    parser, urls = file.parser, file.urls
    for directive, line in parser.skipped:
        detail = "a test of the rules, not a rule: the model holds rules only (DECISIONS D21)"
        reader.pend(line, "lose", f"L4 {directive}", detail)
    for lang, line in parser.langs:
        if lang.split("-")[0].lower() != "en":
            detail = (
                f"the language of the file's wordings (@nlg), {lang!r}; the model has a "
                "language only for its source's text, so it is not carried"
            )
            reader.pend(line, "lose", "L4 @lang", detail)
    for url, line in urls[1:]:
        if url != urls[0][0]:
            detail = f"the file's source is its first @ref url; {url} is not carried"
            reader.pend(line, "lose", "L4 @ref url", detail)


# The panformal route: the model in comments, used only while the code still matches it.


_WRITTEN_BY = re.compile(r"Written by panformal's L4 writer \(output version ([^)\s]+)\)")


def _stored(text: str, comments: list[Comment]) -> dict:
    stored = [c for c in comments if c.text.startswith(TAG)]
    line = stored[0].line
    try:
        head, *statements = (json.loads(c.text[len(TAG) :]) for c in stored)
        doc = {**head, "statements": statements}
        written = writer.write(doc).text
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration) as exc:
        _check_version(comments, line)
        raise L4Error(
            line, f"the panformal-model comments do not hold a model document ({exc})"
        ) from exc
    if _code(written) != _code(text):
        _check_version(comments, line)
        raise L4Error(
            line,
            "the L4 code is not what panformal writes from its panformal-model comments, so it "
            "was edited after panformal wrote it. Delete every `-- panformal-model:` comment "
            "to read the code alone",
        )
    return doc


def _check_version(comments: list[Comment], line: int) -> None:
    """A file from another output version of the writer: say so, not that it was edited."""
    found = next((m for c in comments if (m := _WRITTEN_BY.search(c.text))), None)
    if found is not None and found.group(1) != writer.OUTPUT_VERSION:
        raise L4Error(
            line,
            f"output version {found.group(1)} of panformal's L4 writer wrote this file, and "
            f"this reader compares its code with output version {writer.OUTPUT_VERSION}. "
            "Write the L4 again from the model, or delete every `-- panformal-model:` comment "
            "to read the code alone",
        )


def _code(text: str) -> list[tuple]:
    """The code without comments or blank lines: each line's tokens with their columns."""
    lines: dict[int, list] = {}
    for t in lex(text)[0]:
        lines.setdefault(t.line, []).append((t.col, t.kind, t.text, t.quoted, t.extra))
    return list(lines.values())


# The code route.


def _slug(text: str) -> str:
    """A model key from an L4 name: other characters become _, and it starts with a letter."""
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")
    return slug if slug[:1].isalpha() else f"r_{slug}"


def _statement_key(name: str) -> str:
    """A statement's key from its rule's name. The writer names a rule after its key, and
    a key that clashes with another name, or with TRUE or FALSE, gets a numbered suffix
    (`TRUE (2)`); a key has no space, so the suffix comes off (D25)."""
    found = re.fullmatch(r"([A-Za-z][A-Za-z0-9_.-]*) \(\d+\)", name)
    return found.group(1) if found else _slug(name)


def _unique(base: str, taken: set[str]) -> str:
    name, n = base, 1
    while name in taken:
        n += 1
        name = f"{base}_{n}"
    taken.add(name)
    return name


def _unparen(node: object) -> object:
    while isinstance(node, Paren):
        node = node.inner
    return node


def _chain(node: object, op: str) -> list:
    """The operands of an unbracketed chain of one operator, in order."""
    if isinstance(node, Binary) and node.op == op:
        return _chain(node.left, op) + _chain(node.right, op)
    return [node]


def _word(node: object, text: str) -> bool:
    node = _unparen(node)
    return isinstance(node, Name) and not node.quoted and node.text == text


def _unescape_nlg(text: str) -> str:
    return re.sub(r"\\([\\%\]])", r"\1", text)


class _Code:
    """The text and its tokens, for the words of a condition read as a whole."""

    def __init__(self, text: str, tokens: list[Token]) -> None:
        self.text = text
        self.tokens = tokens
        self.starts = [t.start for t in tokens]

    def words(self, node: object) -> str:
        return words(self.text, self.tokens, self.starts, span(node))


Pending = tuple[int, str, str, str, tuple | None]  # (line, lose|approximate, construct, …)


class _Reader:
    """Reads the declarations of a program: a file, then the modules it imports.
    Statements come in the order of their rules.

    What it cannot carry is kept as pending entries and logged once the document is
    built (`log_into`), so a refusal comes first and each entry can name its place in
    the model. A condition tree's node that an entry falls on is marked with the entry's
    number under `_marks`, which canonical form drops.
    """

    def __init__(self, program: Program) -> None:
        self.program = program
        self.code = _Code(program.text, program.tokens)
        self.pending: list[Pending] = []
        self.used: set[str] = set()  # the ASSUMEs a rule reads
        self.made: dict[str, list[str]] = {}  # a rule's name: the keys of its statements
        self.decls = decls = program.decls
        self._check_types()
        self.records = {d.name: d for d in decls if isinstance(d, Record)}
        self.enums = {d.name: d for d in decls if isinstance(d, Declare)}
        self.assumes: dict[str, Assume] = {}
        self.rules: dict[str, Rule] = {}
        for decl in decls:
            if isinstance(decl, (Assume, Rule)):
                first = self.rules.get(decl.name) or self.assumes.get(decl.name)
                if first is not None:
                    raise L4Error(decl.line, self._twice(decl, first))
                where = self.assumes if isinstance(decl, Assume) else self.rules
                where[decl.name] = decl
        self.helpers = self._helpers()
        self.helper_of = {h.name: owner for owner, h in self.helpers.items()}
        self.scopes = self._scope_helpers()
        self.scope_of = {h.name: owner for owner, h in self.scopes.items()}
        self.taken: set[str] = set()
        self.ids = {n: _unique(_statement_key(n), self.taken) for n in self._statement_rules()}
        self.parts: dict[str, list[str]] = {}  # a RAND rule's id: the ids of its statements
        self.later: list[tuple[str, dict, int]] = []  # (owner id, relation, line)
        self.refs: list[tuple[str, int]] = []  # references to check once every rule is read
        self.starts: dict[str, list[tuple[str, dict, int]]] = {}  # rule named after HENCE
        self.parties = self._parties()

    def _twice(self, decl, first) -> str:
        """Two declarations of one name. L4 accepts them until something uses the name;
        the model would have to pick one, so the reader refuses both."""
        said = f"{decl.name} is defined twice"
        file = self.program.file_at
        if file(decl.line) is file(first.line):
            return said
        return f"{said}: also at {self.program.where(first.line)}"

    def _check_types(self) -> None:
        """A type two files declare: which one a rule means is not for the reader to guess."""
        seen: dict[str, Record | Declare] = {}
        for decl in self.decls:
            if isinstance(decl, (Record, Declare)):
                first = seen.setdefault(decl.name, decl)
                if self.program.file_at(first.line) is not self.program.file_at(decl.line):
                    raise L4Error(decl.line, self._twice(decl, first))

    def _check_seen(self, text: str, line: int, decl) -> None:
        """L4 gives a file the names of what it imports, directly or not, and no others."""
        if not self.program.sees(line, decl.line):
            place = self.program.where(decl.line)
            raise L4Error(line, f"{text} is declared at {place}, which is not imported here")

    def _helpers(self) -> dict[str, Rule]:
        """The writer's `r applies` rules, by r: only in the writer's exact shape, and only
        when r tests it where the writer does. Any other rule is an ordinary rule."""
        helpers = {}
        for name, rule in self.rules.items():
            helper = self.rules.get(f"{name} applies")
            if helper is not None and _helper_shaped(helper) and _tests_first(rule, helper.name):
                helpers[name] = helper
        return helpers

    def _scope_helpers(self) -> dict[str, Rule]:
        """The writer's `r in scope` rules, by r: in the helper's shape, and only when r
        tests `NOT` it, giving REFUSE, as its scope test."""
        found = {}
        for name, rule in self.rules.items():
            helper = self.rules.get(f"{name} in scope")
            tested = _scope_name(rule)
            if helper is not None and _helper_shaped(helper) and tested == helper.name:
                found[name] = helper
        return found

    def _statement_rules(self) -> list[str]:
        helpers = self.helper_of.keys() | self.scope_of.keys()
        return [n for n in self.rules if n not in helpers and n != "kind of"]

    def pend(self, line: int, level: str, construct: str, detail: str, model=None) -> None:
        """An entry for the log. `model` is None, ("mark", node) for a condition tree's
        node, or ("key", construct, statement key, path inside the statement)."""
        if model is not None and model[0] == "mark":
            model[1].setdefault("_marks", []).append(len(self.pending))
            model = ("mark", len(self.pending))
        self.pending.append((line, level, construct, detail, model))

    def log_into(self, log: ImportLog, doc: dict) -> None:
        """Log the pending entries in the order of their lines, each with its place in
        the model where the reader knows it."""
        index = {s["key"]: i for i, s in enumerate(doc["statements"])}
        marked = _marked(doc)
        entries = []
        for n, (line, level, construct, detail, model) in enumerate(self.pending):
            if model is None:
                places = [None]
            elif model[0] == "mark":
                places = marked.get(n) or [None]
            else:
                _, kind, key, path = model
                places = [(kind, f"statements[{index[key]}]{path}") if key in index else None]
            entries += [(line, level, construct, detail, place) for place in places]
        for line, level, construct, detail, place in sorted(entries, key=lambda e: e[0]):
            getattr(log, level)(construct, self.program.where(line), detail, place)

    def document(self) -> dict:
        statements = []
        for name in self.ids:
            made = self._rule(self.rules[name])
            self.made[name] = [s["key"] for s in made]
            statements += made
        by_id = {s["key"]: s for s in statements}
        self._apply_starts(by_id)
        self._attach(by_id)
        for ref, line in self.refs:
            if not is_external(ref) and ref not in by_id:
                raise L4Error(line, f"the reference to {ref} names no statement of this file")
        parents = self._hierarchy()
        self._pend_declarations()
        doc: dict = {
            "profile_version": VERSION,
            "primary_source": {"same_as": self.program.files[0].source},
        }
        if self.parties:
            doc["roles"] = self._role_list(parents)
        doc["statements"] = statements
        return doc

    def _pend_declarations(self) -> None:
        """What the declarations hold that the model does not (DECISIONS D21's list)."""
        named = self._vocabulary()
        for decl in self.decls:
            if isinstance(decl, Record):
                detail = (
                    f"the record type {decl.name}: the model has no types. A field that a "
                    "condition reads is in that condition's words"
                )
                self.pend(decl.line, "lose", "L4 DECLARE … HAS", detail)
            elif isinstance(decl, Declare) and decl.name not in named:
                detail = (
                    f"the type {decl.name} names no party and no action, and the model has no "
                    "types. A constructor that a condition reads is in that condition's words"
                )
                self.pend(decl.line, "lose", "L4 DECLARE", detail)
            elif isinstance(decl, Declare):
                self._pend_notes(decl.notes, None, wording=False, keep_ref=False)
            elif isinstance(decl, Assume):
                if decl.name not in self.used:
                    detail = f"{decl.name} is an input that no rule reads, so no atom holds it"
                    self.pend(decl.line, "lose", "L4 ASSUME", detail)
                self._pend_notes(decl.annotations, None, wording=False, keep_ref=True)
            elif isinstance(decl, Rule):
                keys = self.made.get(decl.name) or [None]
                wording = not _regulative_rule(decl)
                self._pend_notes(decl.annotations, keys[0], wording=wording, keep_ref=True)
                for param in decl.givens:
                    self._pend_notes(param.notes, None, wording=False, keep_ref=False)

    def _vocabulary(self) -> set[str]:
        """The types that name parties or actions: the model holds those as roles and
        action words."""
        names: set[str] = set()
        for rule in self.rules.values():
            if rule.giveth and rule.giveth[0] == "DEONTIC":
                names.update(rule.giveth[1:])
            for deontic in _deontics(rule.body):
                names.update((deontic.party.text, deontic.action.text))
        return {e.name for e in self.enums.values() if names & {e.name, *e.constructors}}

    def _pend_notes(self, notes: Annotations, key: str | None, wording: bool, keep_ref: bool):
        """Annotations the model does not carry: @export; an @nlg that is not the
        statement's wording (every one, where nothing is worded by it); a @ref that is not
        the provision. A rule's @desc is its description; an input's gives its kind."""
        nlg = ref = 0
        cited = [i for i, r in enumerate(notes.ref) if not r.startswith("url ")]
        kept = cited[-1] if cited and keep_ref else None
        for kind, line in notes.at:
            if kind == "export":
                detail = "marks a definition for export as a function, which the model has not"
                self.pend(line, "lose", "L4 @export", detail)
            elif kind.startswith("nlg"):
                if not wording or nlg != len(notes.nlg) - 1:
                    detail = "a wording that is not the statement's: only the last @nlg of a "
                    detail += "DECIDE rule words its statement"
                    model = ("key", "action", key, ".action.text") if wording and key else None
                    self.pend(line, "lose", "L4 @nlg", detail, model)
                nlg += 1
            elif kind == "ref":
                if ref != kept and not notes.ref[ref].startswith("url "):
                    detail = "a provision that is not carried: the last @ref is the provision"
                    model = ("key", "association", key, ".source") if key else None
                    self.pend(line, "lose", "L4 @ref", detail, model)
                ref += 1

    def _relate(self, owner: str, relation: dict, line: int) -> None:
        self.later.append((owner, relation, line))

    def _apply_starts(self, by_id: dict[str, dict]) -> None:
        """A rule that a HENCE (or a DO) names holds when what starts it holds: its
        statements get that condition, joined by OR when several rules start it."""
        repairs = {owner for owner, relation, _ in self.later if relation["type"] == "reparation"}
        for name, starts in self.starts.items():
            line = starts[0][2]
            sid = self.ids[name]
            if sid in repairs:
                raise L4Error(
                    line,
                    f"{name} is named after HENCE and after LEST; the model cannot say that a "
                    "reparation also starts when another rule is fulfilled",
                )
            if self._starts_itself(name):
                raise L4Error(
                    line,
                    f"{name} starts itself through HENCE; the model cannot say when it first "
                    "starts",
                )
            if not self.parts.get(sid):
                raise L4Error(line, f"{name} is a DO rule, which is no statement to start")
            start = _junction("or", [condition for _, condition, _ in starts])
            for key in self.parts[sid]:
                statement = by_id[key]
                own = statement.get("if")
                statement["if"] = _junction("and", [start, own]) if own else start
                ordered = _reorder(statement)
                statement.clear()
                statement.update(ordered)

    def _starts_itself(self, name: str) -> bool:
        """Whether `name` is reachable from itself along the rules HENCE names."""
        seen, todo = set(), [name]
        while todo:
            current = todo.pop()
            for starter, _, _ in self.starts.get(current, []):
                if starter == name:
                    return True
                if starter not in seen:
                    seen.add(starter)
                    todo.append(starter)
        return False

    def _attach(self, by_id: dict[str, dict]) -> None:
        """Give each relation to its statement. A rule joined by RAND stands for all its
        statements, on either side of the relation."""
        for owner, relation, line in self.later:
            owners = self.parts.get(owner, [owner])
            targets = self.parts.get(relation["target"], [relation["target"]])
            if not owners or not targets:
                raise L4Error(line, "a relation names a DO rule, which is no statement")
            for source in owners:
                for target in targets:
                    missing = source if source not in by_id else target
                    if missing not in by_id:
                        raise L4Error(line, f"a relation names {missing}, which is no statement")
                    relations = by_id[source].setdefault("relations", [])
                    item = {**relation, "target": target}
                    if item not in relations:
                        relations.append(item)

    # Parties: the constructors of every type that a PARTY names.

    def _parties(self) -> dict[str, str]:
        types = []
        for rule in self.rules.values():
            if rule.giveth and rule.giveth[0] == "DEONTIC" and len(rule.giveth) == 3:
                types.append(rule.giveth[1])
            for deontic in _deontics(rule.body):
                types += [
                    e.name for e in self.enums.values() if deontic.party.text in e.constructors
                ]
        taken: set[str] = set()
        labels: dict[str, str] = {}
        for enum in self.enums.values():
            if enum.name in types:
                for label in enum.constructors:
                    labels.setdefault(label, _unique(_slug(label), taken))
        return labels

    def _role_list(self, parents: dict[str, str]) -> list[dict]:
        return [
            {
                "key": key,
                "label": label,
                "sub_class_of": self.parties[parents[label]] if label in parents else None,
            }
            for label, key in self.parties.items()
            if label != _PLACEHOLDER
        ]

    def _hierarchy(self) -> dict[str, str]:
        """The writer's `kind of` function: each party's parent."""
        rule = self.rules.get("kind of")
        if rule is None:
            return {}
        body = rule.body
        shaped = (
            len(rule.givens) == 1
            and rule.giveth is not None
            and rule.giveth[:1] == ("MAYBE",)
            and isinstance(body, Consider)
            and _word(body.otherwise, "NOTHING")
            and all(isinstance(_unparen(v), Just) for _, v in body.branches)
        )
        if not shaped:
            raise L4Error(rule.line, "`kind of` is not the party hierarchy the subset reads")
        parents = {}
        for pattern, value in body.branches:
            parent = _unparen(_unparen(value).value)
            if (
                pattern.text not in self.parties
                or getattr(parent, "text", None) not in self.parties
            ):
                raise L4Error(pattern.line, f"`kind of` names {pattern.text}, which is not a party")
            parents[pattern.text] = parent.text
        return parents

    # Rules.

    def _rule(self, rule: Rule) -> list[dict]:
        self._check_signature(rule)
        sid = self.ids[rule.name]
        tests, otherwise = _unfold(rule.body)
        for refuse in [then for _, then in tests] + [otherwise]:
            if isinstance(refuse, Refuse) and not _WRITERS_REASON.fullmatch(refuse.reason):
                detail = f"the reason {refuse.reason!r}: the model says only that the "
                detail += "statement says nothing there"
                self.pend(refuse.line, "lose", "L4 REFUSE", detail)
        branches, scope = self._branches(rule, tests)
        head = {"key": sid, "source": self._source(rule.annotations.ref, rule.line)}
        if rule.annotations.desc:
            head["description"] = "\n".join(rule.annotations.desc)
        if scope is not None:
            head["scope"] = self._scope(rule, scope)
        if len(branches) > 1:
            return self._outcomes(rule, head, branches, otherwise)
        main = branches[0] if branches else None
        if main is None:
            core, conditions, closed = otherwise, None, None
        else:
            core, conditions, closed = main[1], main[0], _closed(rule, otherwise)
        if conditions is not None:
            conditions = self._conditions_of(rule, conditions)
        deontic = rule.giveth is not None and rule.giveth[0] == "DEONTIC"
        if rule.giveth is not None and deontic != _regulative(core):
            what = "no PARTY rule" if deontic else "a PARTY rule"
            raise L4Error(rule.line, f"{rule.name} gives a {' '.join(rule.giveth)} but is {what}")
        if _regulative(core):
            return self._regulative(rule, head, core, conditions, closed)
        return [self._constitutive(rule, head, core, conditions, closed)]

    def _branches(self, rule: Rule, tests: list[tuple]) -> tuple[list[tuple], object]:
        """The IF tests that give the rule's outcomes, and its scope. The writer's override
        tests, then its conflict tests, may come first; they are relations, not outcomes.
        Then `IF NOT e THEN REFUSE`: outside e the rule says nothing, so e is its scope."""
        branches: list[tuple] = []
        conflicts_seen, scope = False, None
        for test, then in tests:
            if not branches and scope is None:
                if not conflicts_seen and self._override_test(rule, test, then):
                    continue
                if self._conflict_test(rule, test, then):
                    conflicts_seen = True
                    continue
                if isinstance(then, Refuse) and isinstance(_unparen(test), Not):
                    scope = _unparen(test).operand
                    continue
            branches.append((test, then))
        return branches, scope

    def _scope(self, rule: Rule, node: object) -> dict:
        """A rule's scope: the writer's `in scope` rule read in its place, or the test."""
        helper = self.scopes.get(rule.name)
        inner = _unparen(node)
        if helper is not None and isinstance(inner, Name) and inner.text == helper.name:
            self._check_signature(helper)
            return self._condition(helper, helper.body)
        return self._condition(rule, node)

    def _outcomes(self, rule: Rule, head: dict, branches: list[tuple], otherwise) -> list[dict]:
        """An IF chain with more than one outcome. L4 takes the first test that holds, so
        each outcome's conditions are its own test and the negation of every test before
        it. Every case is decided, so the conditions are closed; a last ELSE REFUSE leaves
        a case undecided that the model cannot hold beside decided ones, and is refused."""
        if isinstance(otherwise, Refuse) or any(isinstance(t, Refuse) for _, t in branches):
            raise L4Error(
                rule.line,
                f"{rule.name} has more than one IF outcome and REFUSE: the model cannot say "
                "that some cases are decided and others are not",
            )
        if _regulative_rule(rule):
            return self._regulative_outcomes(rule, head, branches, otherwise)
        return [self._boolean_outcomes(rule, head, branches, otherwise)]

    def _regulative_outcomes(
        self, rule: Rule, head: dict, branches: list[tuple], otherwise
    ) -> list[dict]:
        """One group of statements per outcome that is a PARTY rule, keyed `<id>.<n>`."""
        out, parts = [], []
        cases = [*branches, (None, otherwise)]
        for n, (test, then) in enumerate(cases, 1):
            if _word(then, "FULFILLED"):
                continue
            if not _regulative(then):
                raise L4Error(rule.line, f"an outcome of {rule.name} is no PARTY rule")
            key = _unique(f"{head['key']}.{n}", self.taken)
            conditions = self._case(rule, [t for t, _ in cases[: n - 1]], test)
            out += self._regulative(rule, {**head, "key": key}, then, conditions, True)
            parts += self.parts.pop(key)
        self.parts[head["key"]] = parts
        return out

    def _case(self, rule: Rule, earlier: list, test) -> dict | None:
        """The conditions of one IF outcome: no earlier test holds, and its own does."""
        tree = [{"op": "neg", "formulas": [self._condition(rule, e)]} for e in earlier]
        tree += [self._condition(rule, test)] if test is not None else []
        return _junction("and", tree) if tree else None

    def _boolean_outcomes(self, rule: Rule, head: dict, branches: list[tuple], otherwise) -> dict:
        """A boolean rule: true when some outcome is reached and holds."""
        cases, every = [], [*branches, (None, otherwise)]
        for n, (test, then) in enumerate(every):
            if _word(then, "FALSE"):
                continue
            reached = self._case(rule, [t for t, _ in every[:n]], test)
            value = None if _word(then, "TRUE") else self._condition(rule, then)
            cases.append(_junction("and", [c for c in (reached, value) if c is not None]))
        if not cases:
            raise L4Error(rule.line, f"{rule.name} is FALSE in every case")
        wording = rule.annotations.nlg[-1] if rule.annotations.nlg else rule.name
        statement = {"key": head["key"], "modality": None, "bearer": None}
        statement["action"] = {"text": _unescape_nlg(wording)}
        return _finish(statement, head, _junction("or", cases), True, None)

    def _check_signature(self, rule: Rule) -> None:
        """A rule gives a BOOLEAN or a DEONTIC. Its inputs may be of any type: one that is
        not a BOOLEAN is read only inside a comparison or through a field."""
        if set(rule.params) - {p.name for p in rule.givens}:
            raise L4Error(rule.line, f"{rule.name} names a parameter that has no GIVEN")
        giveth = rule.giveth or ("BOOLEAN",)
        if giveth != ("BOOLEAN",) and giveth[0] != "DEONTIC":
            raise L4Error(
                rule.line,
                f"{rule.name} gives a {' '.join(giveth)}, a computed value: the model holds "
                "rules, not computed values (DECISIONS D16)",
            )

    def _source(self, refs: list[str], line: int) -> dict:
        link = {"system_source": self.program.file_at(line).source}
        cited = [r for r in refs if not r.startswith("url ")]
        if cited:
            link["ref_id"] = cited[-1]
        return link

    def _own_helper(self, rule: Rule, node: object) -> bool:
        helper = self.helpers.get(rule.name)
        node = _unparen(node)
        return helper is not None and isinstance(node, Name) and node.text == helper.name

    def _helper_owners(self, node: object) -> list[str] | None:
        """The rules whose `applies` an OR of names tests, or None if it is anything else."""
        owners = []
        for item in _chain(_unparen(node), "or"):
            item = _unparen(item)
            owner = self.helper_of.get(item.text) if isinstance(item, Name) else None
            if owner is None or owner not in self.ids:
                return None
            self._check_seen(item.text, item.line, self.rules[item.text])
            owners.append(owner)
        return owners

    def _overridden_by(self, owners: list[str], rule: Rule) -> None:
        for owner in owners:
            self._relate(self.ids[owner], _relation("override", self.ids[rule.name]), rule.line)

    def _override_test(self, rule: Rule, test: object, then: object) -> bool:
        """The writer's `IF overrider applies THEN FULFILLED` (or FALSE)."""
        owners = self._helper_owners(test)
        if not owners or rule.name in owners:
            return False
        if not (_word(then, "FULFILLED") or _word(then, "FALSE")):
            return False
        self._overridden_by(owners, rule)
        return True

    def _conflict_test(self, rule: Rule, test: object, then: object) -> bool:
        """The writer's `IF rule applies AND overrider applies THEN REFUSE "conflict …"`."""
        parts = _chain(_unparen(test), "and")
        if len(parts) != 2 or not isinstance(then, Refuse) or not self._own_helper(rule, parts[0]):
            return False
        owners = self._helper_owners(parts[1])
        self._overridden_by(owners or [], rule)
        return bool(owners)

    def _conditions_of(self, rule: Rule, node: object) -> dict | None:
        """A rule's IF test as a condition tree; its own `applies` rule is read in its place."""
        if not self._own_helper(rule, node):
            return self._condition(rule, node)
        helper = self.helpers[rule.name]
        self._check_signature(helper)
        items = _chain(_unparen(helper.body), "and")
        first = _unparen(items[0])
        if isinstance(first, Not) and (owners := self._helper_owners(first.operand)):
            self._overridden_by(owners, rule)
            items = items[1:]
        scope = self.scopes.get(rule.name)
        if items and scope is not None and _word_named(items[0], scope.name):
            items = items[1:]
        if not items or (len(items) == 1 and _word(items[0], "TRUE")):
            return None
        if len(items) == 1:
            return self._condition(helper, items[0])
        return {"op": "and", "formulas": [self._condition(helper, i) for i in items]}

    def _constitutive(self, rule: Rule, head: dict, core, conditions, closed) -> dict:
        """A boolean rule: a constitutive statement whose wording is its @nlg, or its name."""
        requirements = None
        if conditions is None and closed is None:
            items = _chain(_unparen(core), "and")
            helped = self._own_helper(rule, items[0])
            if helped:
                conditions, closed = self._conditions_of(rule, items[0]), True
                items = items[1:]
            if items and not (len(items) == 1 and _word(items[0], "TRUE")):
                tree = _junction("and", [self._condition(rule, i) for i in items])
                if conditions is None and not helped:
                    conditions, closed = tree, True
                else:
                    requirements = tree
        elif not _word(core, "TRUE"):
            requirements = self._condition(rule, core)
        wording = rule.annotations.nlg[-1] if rule.annotations.nlg else rule.name
        statement = {"key": head["key"], "modality": None, "bearer": None}
        statement["action"] = {"text": _unescape_nlg(wording)}
        return _finish(statement, head, conditions, closed, requirements)

    def _regulative(self, rule: Rule, head: dict, core, conditions, closed) -> list[dict]:
        deontics = [_unparen(d) for d in _chain(_unparen(core), "rand")]
        other = next((d for d in deontics if not isinstance(d, Deontic)), None)
        if other is not None:
            what = other.op.upper() if isinstance(other, Binary) else "something other than RAND"
            raise L4Error(rule.line, f"{rule.name} joins rules with {what}; the subset reads RAND")
        out, parts = [], []
        for n, deontic in enumerate(deontics, 1):
            sid = head["key"] if len(deontics) == 1 else _unique(f"{head['key']}.{n}", self.taken)
            if deontic.modal != "DO":
                parts.append(sid)
            out += self._deontic(rule, {**head, "key": sid}, deontic, conditions, closed)
        self.parts[head["key"]] = parts
        return out

    def _deontic(self, rule: Rule, head: dict, d: Deontic, conditions, closed) -> list[dict]:
        """One PARTY … rule, then the rules its HENCE and LEST start."""
        if d.party.text not in self.parties:
            raise L4Error(d.line, f"PARTY {d.party.text} is not a constructor of a party type")
        self._constructor_type(d.party)
        if d.modal == "DO":
            return self._do(rule, head, d, conditions)
        statement = {"key": head["key"], "modality": _MODAL_KINDS.get(d.modal, "permission")}
        placeholder = d.party.text == _PLACEHOLDER
        statement["bearer"] = None if placeholder else self.parties[d.party.text]
        statement["action"] = {"text": d.action.text}
        requirements = self._condition(rule, d.provided) if d.provided is not None else None
        requirements, standards = _standards(head["key"], requirements)
        statement = _finish(statement, head, conditions, closed, requirements)
        times = ([self._within(rule, d)] if d.within is not None else []) + standards
        if times:
            statement["times"] = times
        if isinstance(_unparen(d.lest), Breach):
            _breach(statement, _unparen(d.lest), d.party.text)
        children = self._start(rule, statement, d.hence, self._hence(statement, d), "HENCE")
        return [_reorder(statement), *children, *self._lest(rule, statement, d.lest)]

    def _hence(self, statement: dict, d: Deontic) -> dict:
        """What starts the rules after HENCE: the step ended as L4's HENCE needs. A duty
        was performed; a prohibition ran to the end of its time with the act not done. For
        a MAY the releases of L4 differ (DECISIONS D31), so the outcome is left out."""
        sid = statement["key"]
        atom = {"op": "atom", "kind": "holds", "rel": f"{sid} is fulfilled", "target": sid}
        outcome = _HENCE_OUTCOME.get(statement["modality"])
        if outcome:
            atom["outcome"] = outcome
        elif d.hence is not None and not _word(d.hence, "FULFILLED"):
            detail = (
                "HENCE on a MAY: L4 1.6.114 takes it when the act is done and also when time "
                "runs out, later versions only when it is done; the model says the step is "
                "fulfilled and not how it ended"
            )
            self.pend(d.line, "approximate", "L4 HENCE", detail, ("mark", atom))
        return atom

    def _do(self, rule: Rule, head: dict, d: Deontic, conditions) -> list[dict]:
        """DO: an action that is neither required nor forbidden, so no statement. The rules
        its HENCE starts hold when the party does it, and those its LEST starts when the
        party does not, each under the rule's own conditions too."""
        lest = _unparen(d.lest) if d.lest is not None else None
        if lest is None or isinstance(lest, Breach):
            raise L4Error(
                d.line,
                "DO whose LEST is BREACH (L4's default) works as MUST, a duty that DO does not "
                "state; the subset reads DO only with a LEST that is FULFILLED or a rule",
            )
        if d.provided is not None:
            raise L4Error(d.line, "the subset does not read PROVIDED on DO")
        words = f"{d.party.text} does {d.action.text}"
        if d.within is not None:
            words += f" {self._within(rule, d)['paraphrase']}"
        elif not _word(lest, "FULFILLED"):
            raise L4Error(d.line, "DO with no WITHIN never reaches its LEST, so LEST names no rule")
        done = {"op": "atom", "kind": "fact", "rel": words}
        undone = {"op": "neg", "formulas": [done]}
        hence = _junction("and", [conditions, done]) if conditions else done
        otherwise = _junction("and", [conditions, undone]) if conditions else undone
        out = self._start(rule, head, d.hence, hence, "HENCE")
        return out + self._start(rule, head, d.lest, otherwise, "LEST")

    def _start(self, rule: Rule, parent: dict, node, condition: dict, word: str) -> list[dict]:
        """The rules that start when `condition` holds: written in place, or named. A named
        rule gets the condition once every rule is read (`_apply_starts`)."""
        if node is None or _word(node, "FULFILLED"):
            return []
        out = []
        for item in _chain(_unparen(node), "rand"):
            item = _unparen(item)
            if isinstance(item, Name) and item.text in self.ids:
                if not _regulative_rule(self.rules[item.text]):
                    raise L4Error(item.line, f"{word} names {item.text}, which is no PARTY rule")
                self._check_seen(item.text, item.line, self.rules[item.text])
                self.starts.setdefault(item.text, []).append((rule.name, condition, item.line))
            elif isinstance(item, Deontic):
                key = _unique(f"{parent['key']}.{word.lower()}", self.taken)
                head = {"key": key, "source": parent["source"]}
                out += self._deontic(rule, head, item, condition, None)
            else:
                raise L4Error(rule.line, f"{word} in {rule.name} names something other than a rule")
        return out

    def _lest(self, rule: Rule, parent: dict, node) -> list[dict]:
        """LEST: the rules that start when this one is breached (reparations). LEST
        on a permission is no breach: its rules start when the permission expires, and
        LEST FULFILLED is L4's default;
        on a duty it says that failing it has no consequence, which the model cannot say."""
        if node is None or isinstance(_unparen(node), Breach):
            return []
        if _word(node, "FULFILLED"):
            if parent["modality"] == "permission":
                return []
            raise L4Error(
                rule.line,
                f"LEST FULFILLED in {rule.name}: a duty whose breach is fulfilment is no duty "
                "the model can state",
            )
        sid, out = parent["key"], []
        if parent["modality"] == "permission":
            detail = (
                "LEST on a MAY: later versions of L4 take it when time runs out and the act is "
                "not done, and L4 1.6.114 never does; it is read as the step having expired"
            )
            expired = {"op": "atom", "kind": "holds", "rel": f"{sid} has expired", "target": sid}
            expired["outcome"] = "expired"
            self.pend(rule.line, "approximate", "L4 LEST", detail, ("mark", expired))
            return self._start(rule, parent, node, expired, "LEST")
        for item in _chain(_unparen(node), "rand"):
            item = _unparen(item)
            if (
                isinstance(item, Name)
                and item.text in self.ids
                and _regulative_rule(self.rules[item.text])
            ):
                self._check_seen(item.text, item.line, self.rules[item.text])
                self._relate(self.ids[item.text], _relation("reparation", sid), item.line)
            elif isinstance(item, Deontic):
                head = {
                    "key": _unique(f"{sid}.lest", self.taken),
                    "source": parent["source"],
                }
                head["relations"] = [_relation("reparation", sid)]
                out += self._deontic(rule, head, item, None, None)
            else:
                raise L4Error(
                    rule.line, f"LEST in {rule.name} names something the subset cannot read"
                )
        return out

    def _within(self, rule: Rule, d: Deontic) -> dict:
        """WITHIN n: a deadline (a period for a prohibition), with no unit, so no duration.
        n is a number, or an input or field that gives one, in its words."""
        value = _unparen(d.within)
        if isinstance(value, Literal) and value.kind == "number":
            amount = value.value
        elif self._value_type(rule, value) == ("NUMBER",):
            amount = self.code.words(d.within)
        else:
            raise L4Error(d.line, "WITHIN must give a number; the subset reads no other form")
        kind = "period" if d.modal in ("SHANT", "MUST NOT") else "deadline"
        return {
            "kind": kind,
            "paraphrase": f"WITHIN {amount}",
            "duration": None,
            "comment": _WITHIN_REASON,
        }

    # Conditions.

    def _condition(self, rule: Rule, node, depth: int = 0) -> dict:
        if depth > 50:
            raise L4Error(rule.line, f"the WHERE definitions of {rule.name} refer to each other")
        inner = _unparen(node)
        if isinstance(inner, Not):
            return {"op": "neg", "formulas": [self._condition(rule, inner.operand, depth)]}
        if isinstance(inner, Binary) and inner.op in ("and", "or"):
            items = _chain(inner, inner.op)
            return _junction(inner.op, [self._condition(rule, i, depth) for i in items])
        if isinstance(inner, Binary) and inner.op == "unless":
            left = [self._condition(rule, i, depth) for i in _chain(inner.left, "and")]
            right = {"op": "neg", "formulas": [self._condition(rule, inner.right, depth)]}
            return {"op": "and", "formulas": [*left, right]}
        if isinstance(inner, Name) and inner.text in rule.where:
            found = self._condition(rule, rule.where[inner.text], depth + 1)
            detail = f"the definition {inner.text} is read in place: the model keeps its "
            detail += "condition, not its name"
            self.pend(inner.line, "approximate", "L4 WHERE", detail, ("mark", found))
            return found
        if isinstance(inner, Name):
            return self._atom(rule, inner)
        if isinstance(inner, Field):
            return self._field(rule, inner)
        if isinstance(inner, Binary) and inner.op in COMPARISONS:
            return self._comparison(rule, inner)
        if isinstance(inner, (Literal, Percent)) or (
            isinstance(inner, Binary) and inner.op in ARITHMETIC
        ):
            raise L4Error(
                rule.line,
                f"{rule.name} uses the value {self.code.words(inner)!r} where a condition must "
                "be: the model holds rules, not computed values (DECISIONS D16)",
            )
        what = type(inner).__name__.lower() if not isinstance(inner, Binary) else inner.op.upper()
        raise L4Error(rule.line, f"{rule.name} uses a {what} where a condition must be")

    def _field(self, rule: Rule, node: Field) -> dict:
        """`record's field` as a condition: a BOOLEAN field, read as an input is."""
        text = self.code.words(node)
        kind = self._value_type(rule, node)
        if kind != ("BOOLEAN",):
            raise L4Error(
                node.line, f"{text} is a {' '.join(kind)}, not a BOOLEAN, so it is no condition"
            )
        record = self.records[" ".join(self._value_type(rule, node.record))]
        desc = record.descs.get(node.name.text)
        return self._input(text, [desc] if desc else [], None, node.line)

    def _comparison(self, rule: Rule, node: Binary) -> dict:
        """A comparison of inputs, fields and constants, with arithmetic inside it: one
        fact atom whose words are the code. A computed value in it is refused."""
        for side in (node.left, node.right):
            self._value_type(rule, side)
        atom = {"op": "atom", "kind": "fact", "rel": self.code.words(node)}
        self.pend(node.line, "approximate", "L4 comparison", _COMPARISON, ("mark", atom))
        return atom

    def _value_type(self, rule: Rule, node) -> tuple[str, ...]:
        """The type of a value a comparison or a field reads: an input, a field of one, a
        constant, or arithmetic over those. Anything the file computes is refused."""
        inner = _unparen(node)
        if isinstance(inner, Literal):
            return ("NUMBER",) if inner.kind == "number" else ("STRING",)
        if isinstance(inner, Percent):
            return ("NUMBER",)
        if isinstance(inner, Binary) and inner.op in ARITHMETIC:
            for side in (inner.left, inner.right):
                self._value_type(rule, side)
            return ("NUMBER",)
        if isinstance(inner, Field):
            return self._field_type(rule, inner)
        if isinstance(inner, Name):
            return self._name_type(rule, inner)
        what = type(inner).__name__.lower() if not isinstance(inner, Binary) else inner.op.upper()
        raise L4Error(
            rule.line,
            f"{rule.name} compares a {what}; a comparison may read only inputs, their fields, "
            "constants and arithmetic over them",
        )

    def _field_type(self, rule: Rule, node: Field) -> tuple[str, ...]:
        kind = " ".join(self._value_type(rule, node.record))
        record = self.records.get(kind)
        if record is None:
            raise L4Error(
                node.line,
                f"{self.code.words(node)} reads a field of a {kind}, which is no record type "
                "this file declares",
            )
        self._check_seen(f"the record type {kind}", node.line, record)
        if node.name.text not in record.fields:
            raise L4Error(node.line, f"the record type {kind} has no field {node.name.text}")
        return record.fields[node.name.text]

    def _name_type(self, rule: Rule, name: Name) -> tuple[str, ...]:
        text = name.text
        param = next((p for p in rule.givens if p.name == text), None)
        if param is not None:
            return param.type
        if text in self.assumes:
            self._check_seen(text, name.line, self.assumes[text])
            self.used.add(text)
            return self.assumes[text].type
        if not name.quoted and text in ("TRUE", "FALSE"):
            return ("BOOLEAN",)
        enum = self._constructor_type(name)
        if enum is not None:
            return (enum.name,)
        if text in rule.where or text in self.rules:
            raise L4Error(
                name.line,
                f"{text} is computed by the file; the model holds rules, not computed values, "
                "so a comparison may read only inputs, their fields and constants",
            )
        raise L4Error(name.line, f"{text} is not an input, a field or a constant of this file")

    def _constructor_type(self, name: Name) -> Declare | None:
        """The enumerated type of a constructor, out of those its file can see."""
        types = [e for e in self.enums.values() if name.text in e.constructors]
        seen = [e for e in types if self.program.sees(name.line, e.line)]
        if types and not seen:
            self._check_seen(name.text, name.line, types[0])
        return seen[0] if seen else None

    def _atom(self, rule: Rule, name: Name) -> dict:
        """A name in a condition: an input (ASSUME or GIVEN), or another boolean rule."""
        text = name.text
        if not name.quoted and text in ("TRUE", "FALSE"):
            raise L4Error(name.line, f"{text} as a condition has no model form (it is no input)")
        param = next((p for p in rule.givens if p.name == text), None)
        if param is not None:
            _boolean(name, param.type)
            return self._input(text, [param.desc] if param.desc else [], None, name.line)
        if text in self.assumes:
            self._check_seen(text, name.line, self.assumes[text])
            self.used.add(text)
            _boolean(name, self.assumes[text].type)
            notes = self.assumes[text].annotations
            source = self._source(notes.ref, self.assumes[text].line)
            return self._input(text, notes.desc, source, name.line)
        if text in self.scope_of:
            raise L4Error(
                name.line,
                f"{text} is the scope of {self.scope_of[text]}; the subset reads it only where "
                "panformal's writer tests it",
            )
        if text in self.helper_of:
            raise L4Error(
                name.line,
                f"{text} is the `applies` rule of {self.helper_of[text]}; the subset reads it "
                "only where panformal's writer tests it",
            )
        if text in self.ids and not _regulative_rule(self.rules[text]):
            self._check_seen(text, name.line, self.rules[text])
            return {"op": "atom", "kind": "holds", "rel": text, "target": self.ids[text]}
        raise L4Error(name.line, f"{text} is not a BOOLEAN input or a boolean rule of this file")

    def _input(self, text: str, desc: list[str], source: dict | None, line: int) -> dict:
        """An input's kind comes from its @desc: judgement, or holds if it says reference."""
        note = desc[-1] if desc else ""
        word = note.split(":", 1)[0].strip().lower()
        atom = {"op": "atom", "kind": "fact", "rel": text}
        if word in ("judgement", "judgment"):
            atom["kind"] = "judgement"
        elif word == "reference":
            ended = _ENDED.fullmatch(note)
            if ended:
                note, atom["outcome"] = ended.groups()
            atom["kind"], atom["target"] = "holds", self._referent(note, line)
            self.refs.append((atom["target"], line))
        if source is not None and "ref_id" in source:
            atom["source"] = source
        return atom

    def _referent(self, note: str, line: int) -> str:
        """The provision named in `@desc reference: decided by …`."""
        _, found, rest = note.partition("decided by ")
        if not found or not rest.strip():
            raise L4Error(line, f"@desc {note!r} says reference but names no provision")
        rest = rest.strip()
        reading = re.fullmatch(r"\S+, a reading of `([^`]*)` that is not carried", rest)
        if reading and reading.group(1) in self.ids:
            return self.ids[
                reading.group(1)
            ]  # the code holds only the statement, not its alternatives
        quoted = re.fullmatch(r"`([^`]*)`", rest)
        if quoted and quoted.group(1) in self.ids:
            return self.ids[quoted.group(1)]
        return rest


# Small pieces of the code route.


def _unfold(body) -> tuple[list[tuple], object]:
    """An IF … THEN … ELSE IF … chain as its (test, outcome) pairs and its last ELSE."""
    tests = []
    body = _unparen(body)
    while isinstance(body, If):
        tests.append((body.test, _unparen(body.then)))
        body = _unparen(body.otherwise)
    return tests, body


def _boolean(name: Name, kind: tuple[str, ...]) -> None:
    if kind != ("BOOLEAN",):
        raise L4Error(
            name.line,
            f"{name.text} is a {' '.join(kind)}, not a BOOLEAN, so it is no condition; the "
            "subset reads it only inside a comparison or through a field",
        )


def _closed(rule: Rule, otherwise) -> bool:
    """ELSE FULFILLED or FALSE: the conditions are closed. ELSE REFUSE: an open list."""
    if _word(otherwise, "FULFILLED") or _word(otherwise, "FALSE"):
        return True
    if isinstance(otherwise, Refuse):
        return False
    raise L4Error(rule.line, f"the last ELSE of {rule.name} is neither FULFILLED, FALSE nor REFUSE")


def _scope_name(rule: Rule) -> str | None:
    """The name a rule tests as `IF NOT name THEN REFUSE`, if it does."""
    for test, then in _unfold(rule.body)[0]:
        inner = _unparen(test)
        if isinstance(then, Refuse) and isinstance(inner, Not):
            operand = _unparen(inner.operand)
            return operand.text if isinstance(operand, Name) else None
    return None


def _word_named(node: object, text: str) -> bool:
    node = _unparen(node)
    return isinstance(node, Name) and node.text == text


def _helper_shaped(rule: Rule) -> bool:
    """The shape of the writer's `r applies` rule: a plain boolean DECIDE … IF."""
    return (
        not rule.givens
        and not rule.params
        and rule.giveth == ("BOOLEAN",)
        and rule.form == "IF"
        and not rule.where
        and rule.annotations == Annotations()
    )


def _tests_first(rule: Rule, name: str) -> bool:
    """Whether `rule` tests `name` where the writer tests a rule's `applies`: the last IF
    test of its chain, or else the first operand of its AND."""
    tests, _ = _unfold(rule.body)
    node = tests[-1][0] if tests else _chain(_unparen(rule.body), "and")[0]
    node = _unparen(node)
    return isinstance(node, Name) and node.text == name


def _regulative(node) -> bool:
    node = _unparen(node)
    if isinstance(node, Binary) and node.op in ("rand", "ror"):
        return _regulative(node.left) or _regulative(node.right)
    return isinstance(node, Deontic)


def _regulative_rule(rule: Rule) -> bool:
    return bool(rule.giveth and rule.giveth[0] == "DEONTIC") or bool(_deontics(rule.body))


def _deontics(node) -> list[Deontic]:
    """Every PARTY rule inside an expression."""
    node = _unparen(node)
    if isinstance(node, Deontic):
        inner = [node.hence, node.lest]
    elif isinstance(node, If):
        inner = [node.test, node.then, node.otherwise]
    elif isinstance(node, Binary):
        inner = [node.left, node.right]
    else:
        return []
    found = [node] if isinstance(node, Deontic) else []
    return found + [d for child in inner if child is not None for d in _deontics(child)]


def _relation(kind: str, target: str) -> dict:
    """A relation read from the code. It is inferred: no quote says it (as in D7)."""
    return {"type": kind, "target": target, "inferred": True}


def _junction(op: str, formulas: list[dict]) -> dict:
    return formulas[0] if len(formulas) == 1 else {"op": op, "formulas": formulas}


_ORDER = [
    "key",
    "description",
    "modality",
    "bearer",
    "action",
    "scope",
    "if",
    "closed",
    "requirements",
    "times",
    "relations",
    "source",
]


def _finish(statement: dict, head: dict, conditions, closed, requirements) -> dict:
    if conditions is not None:
        statement["if"] = dict(conditions)
        if closed:
            statement["closed"] = True
    if requirements is not None:
        statement["requirements"] = requirements
    for key in ("description", "scope", "relations", "source"):
        if key in head:
            statement[key] = head[key]
    return _reorder(statement)


def _standards(sid: str, tree: dict | None) -> tuple[dict | None, list[dict]]:
    """The writer puts a duty's time standard in PROVIDED as the judgement
    `<key> is done <words>`; each such conjunct is a time standard again."""
    if tree is None:
        return None, []
    prefix = f"{sid} is done "
    parts = tree["formulas"] if tree["op"] == "and" else [tree]
    rest, standards = [], []
    for part in parts:
        if part["op"] == "atom" and part["kind"] == "judgement" and part["rel"].startswith(prefix):
            item = {"kind": "standard", "paraphrase": part["rel"].removeprefix(prefix)}
            standards.append(item | {"duration": None, "comment": _STANDARD})
        else:
            rest.append(part)
    if not standards:
        return tree, []
    if not rest:
        return None, standards
    return (rest[0] if len(rest) == 1 else _junction("and", rest)), standards


def _breach(statement: dict, breach: Breach, party: str) -> None:
    """BREACH BY p BECAUSE "…": the end state of a duty that is not met, not a
    reparation (D19). Who is in breach and why are words for people, so they are a line
    of the statement's description (D20). With no reason, and nobody but the rule's own
    party in breach, it says what the model already implies."""
    by = _unparen(breach.by) if breach.by is not None else None
    if by is not None and not isinstance(by, Name):
        raise L4Error(breach.line, "BREACH BY must name a party")
    because = _unparen(breach.because) if breach.because is not None else None
    if because is not None and (not isinstance(because, Literal) or because.kind != "string"):
        raise L4Error(breach.line, "BECAUSE must give a string")
    if because is None and (by is None or by.text == party):
        return
    words = (
        "Breach"
        + (f" by {by.text}" if by else "")
        + (f" because {because.value}" if because else "")
    )
    lines = [statement["description"]] if statement.get("description") else []
    statement["description"] = "\n".join([*lines, words])


def _reorder(statement: dict) -> dict:
    return {key: statement[key] for key in _ORDER if key in statement}


def _marked(doc: dict) -> dict[int, list[tuple[str, str]]]:
    """Each marked node's places in the model, by the number of its pending entry."""
    found: dict[int, list[tuple[str, str]]] = {}
    trees = (("scope", "rule.scope"), ("if", "rule.if"), ("requirements", "requirements"))
    for i, statement in enumerate(doc["statements"]):
        for field, construct in trees:
            if field in statement:
                root = f"statements[{i}].{field}"
                _walk(statement[field], root, (construct, root), found)
    return found


def _walk(node: dict, where: str, tree: tuple[str, str], found: dict) -> None:
    """An atom or a negation is its own construct; a junction is its tree's (D22)."""
    for n in node.get("_marks", []):
        if node["op"] == "atom":
            place = (node["kind"], where)
        else:
            place = ("neg", where) if node["op"] == "neg" else tree
        if place not in found.setdefault(n, []):
            found[n].append(place)
    for k, child in enumerate(node.get("formulas", [])):
        _walk(child, f"{where}.formulas[{k}]", tree, found)
