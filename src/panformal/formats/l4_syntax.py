"""A parser for the subset of L4 that panformal reads (see docs/DECISIONS.md D12).

It follows L4's own parser (legalese/l4-ide, jl4-core/src/L4/Parser.hs) for the forms it
accepts, including the layout rules: an operator indented further than the one before it
binds tighter, and `NOT` reaches over every operator indented past it. Anything outside
the subset raises `L4Error` naming the line, so nothing is read by guesswork.
"""

import bisect
import re
import unicodedata
from collections.abc import Container
from dataclasses import dataclass, field

KEYWORDS = frozenset(
    (  # noqa: SIM905
        "GIVEN GIVETH GIVES DECIDE EXACTLY MEANS DECLARE IF BRANCH THEN ELSE OTHERWISE AND OR "
        "RAND ROR NOT IS ONE OF WITH A AN HAS THE YIELD CONSIDER WHERE LIST ASSUME WHEN TYPE "
        "PARTY DO DOES MUST MAY SHANT BREACH REFUSE REFUSED BECAUSE PROVIDED WITHIN HENCE LEST "
        "FUNCTION FROM TO EQUALS IMPLIES PLUS MINUS TIMES DIVIDED MODULO BY GREATER LESS THAN "
        "ABOVE BELOW AT STARTING LEAST MOST FOLLOWED FOR ALL AKA IMPORT FETCH POST ENV CONCAT AS "
        "LET IN BE MEAN UNLESS"
    ).split()
)
# Operators the subset reads, by their spelling: (name, L4's priority, whether it
# associates to the right). From Parser.hs `operator`; `...` and `..` are L4's asyndetic
# AND and OR. A comparison is read as a whole (DECISIONS D23), so the arithmetic inside
# one is parsed only to find where it ends.
_AND, _OR = ("and", 3, True), ("or", 2, True)
OPERATORS: dict[tuple[str, ...], tuple[str, int, bool]] = {
    ("UNLESS",): ("unless", 1, True),
    ("OR",): _OR, ("..",): _OR, ("||",): _OR,
    ("ROR",): ("ror", 2, True),
    ("AND",): _AND, ("...",): _AND, ("&&",): _AND,
    ("RAND",): ("rand", 3, True),
    ("EQUALS",): ("equals", 4, True), ("=",): ("equals", 4, True),
    ("AT", "MOST"): ("leq", 4, True), ("<=",): ("leq", 4, True),
    ("AT", "LEAST"): ("geq", 4, True), (">=",): ("geq", 4, True),
    ("LESS", "THAN"): ("lt", 4, True), ("BELOW",): ("lt", 4, True), ("<",): ("lt", 4, True),
    ("GREATER", "THAN"): ("gt", 4, True), ("ABOVE",): ("gt", 4, True),
    (">",): ("gt", 4, True),
    ("PLUS",): ("plus", 6, False), ("+",): ("plus", 6, False),
    ("MINUS",): ("minus", 6, False), ("-",): ("minus", 6, False),
    ("TIMES",): ("times", 7, False), ("*",): ("times", 7, False),
    ("DIVIDED", "BY"): ("divided", 7, False), ("/",): ("divided", 7, False),
    ("MODULO",): ("modulo", 7, False),
}  # fmt: skip
COMPARISONS = frozenset({"equals", "leq", "geq", "lt", "gt"})
ARITHMETIC = frozenset({"plus", "minus", "times", "divided", "modulo"})
# Operators L4 has and the subset refuses: implication, list construction, and `==`
# (which L4's lexer knows but no operator uses).
REFUSED_OPERATORS = frozenset({"IMPLIES", "=>", "FOLLOWED", "=="})


class L4Error(ValueError):
    """L4 that panformal does not read, or that is not L4 at all."""

    def __init__(self, line: int, message: str, module: str | None = None) -> None:
        place = f"line {line}" if module is None else f"line {line} of module `{module}`"
        super().__init__(f"L4 {place}: {message}")
        self.line = line
        self.message = message


@dataclass(frozen=True)
class Token:
    # name, keyword, string, number, operator, symbol, annotation, section, directive,
    # genitive (`'s`), percent, or bad: text the subset cannot lex, whose `text` is the
    # message. A bad token refuses the file only where the parser reads it, so a test
    # block it skips cannot refuse the file, and the first problem is the one reported.
    kind: str
    text: str
    line: int
    col: int
    quoted: bool = False  # a `backquoted` name
    extra: str = ""  # an annotation's text
    start: int = 0  # offsets in the text
    end: int = 0


@dataclass(frozen=True)
class Comment:
    line: int
    text: str


_TOKEN = re.compile(
    r"""(?P<space>[ \t\r]+|\n)
    |(?P<linecomment>(?:--|//)[^\n]*)
    |(?P<block>\{-)
    |(?P<quoted>`[^`\n]*`)
    |(?P<string>"(?:[^"\\]|\\.)*")
    |(?P<number>\d[\d_]*(?:\.\d+)?)
    |(?P<genitive>'s(?!\w))
    |(?P<word>[^\W\d]\w*)
    |(?P<annotation>@[A-Za-z][A-Za-z0-9:-]*)
    |(?P<section>§+)
    |(?P<directive>\#[A-Z]+)
    |(?P<operator>\.\.\.?|<=|>=|==|=>|&&|\|\||[<>=+*/-])
    |(?P<percent>%)
    |(?P<symbol>[(),])
    """,
    re.X,
)

# What a character the subset cannot lex starts, for a refusal that names it.
_UNLEXED = {
    "^": "the ditto mark ^ (it repeats the word above)",
    "'": "an apostrophe outside a name (only the genitive 's is read)",
    '"': "a string that is not closed on its line",
    "[": "a list in brackets",
    ";": "a semicolon",
}


def lex(text: str) -> tuple[list[Token], list[Comment]]:
    """Tokens and line comments, with 1-based lines and columns as L4 counts them."""
    tokens, comments = [], []
    pos, line, col = 0, 1, 1
    while pos < len(text):
        token, end = _next_token(text, pos, line, col)
        if token is not None and token.kind == "linecomment":
            comments.append(Comment(line, token.text[2:].strip()))
        elif token is not None:
            tokens.append(token)
        line += text.count("\n", pos, end)
        newline = text.rfind("\n", pos, end)
        col = _advance(col, text[pos:end]) if newline < 0 else _advance(1, text[newline + 1 : end])
        pos = end
    return tokens, comments


def _next_token(text: str, pos: int, line: int, col: int) -> tuple[Token | None, int]:
    """The token at `pos` (None for space) and where it ends."""
    match = _TOKEN.match(text, pos)
    if match is None:
        what = _UNLEXED.get(text[pos], repr(text[pos : pos + 12]))
        return _bad(f"the subset does not read {what}", line, col, pos, pos + 1), pos + 1
    kind, value, end = match.lastgroup, match.group(), match.end()
    if kind == "space":
        return None, end
    if kind == "block":
        end = _block_end(text, pos)
        if end < 0:
            return _bad("a {- comment is never closed", line, col, pos, len(text)), len(text)
        return None, end
    if kind in ("annotation", "section"):
        end = text.find("\n", pos)
        end = len(text) if end < 0 else end
        extra = text[match.end() : end].strip()
        return Token(kind, value, line, col, False, extra, pos, end), end
    return _token(kind, value, line, col, pos, end), end


def _bad(message: str, line: int, col: int, start: int, end: int) -> Token:
    return Token("bad", message, line, col, False, "", start, end)


def _advance(col: int, text: str) -> int:
    """The column after `text`. A tab moves to the column after the next multiple of 8,
    as in L4's lexer (Megaparsec's default tab width)."""
    for char in text:
        col = col + 8 - (col - 1) % 8 if char == "\t" else col + 1
    return col


def _token(kind: str, value: str, line: int, col: int, start: int, end: int) -> Token:
    if kind == "quoted":
        return Token("name", value[1:-1], line, col, True, "", start, end)
    if kind == "word":
        kind = "keyword" if value in KEYWORDS else "name"
    elif kind == "string":
        problem = _string_problem(value[1:-1])
        if problem:
            return _bad(problem, line, col, start, end)
        value = re.sub(r"\\(.)", r"\1", value[1:-1])
    return Token(kind, value, line, col, False, "", start, end)


def _string_problem(raw: str) -> str | None:
    """Why the subset cannot read a string, if it cannot. L4 reads every Haskell escape
    (\\n, \\t, \\65, \\&, …); the subset reads only \\" and \\\\, the two the writer
    makes. The model holds no control characters."""
    if any(unicodedata.category(c) == "Cc" for c in set(raw)):
        return "a string holds a control character, which the model does not hold"
    if any(e not in '"\\' for e in re.findall(r"\\(.)", raw)):
        return 'the subset reads only the string escapes \\" and \\\\'
    return None


def _block_end(text: str, pos: int) -> int:
    """The end of a nested {- … -} comment that starts at `pos`, or -1 if it never ends."""
    depth, i = 0, pos
    while i < len(text):
        if text.startswith("{-", i):
            depth, i = depth + 1, i + 2
        elif text.startswith("-}", i):
            depth, i = depth - 1, i + 2
            if depth == 0:
                return i
        else:
            i += 1
    return -1


def words(text: str, tokens: list[Token], starts: list[int], span: tuple[int, int]) -> str:
    """The code between two offsets as written, with comments left out and each run of
    space made one space: the words of a condition read as a whole."""
    out, last = [], None
    for token in tokens[bisect.bisect_left(starts, span[0]) :]:
        if token.end > span[1]:
            break
        if last is not None and token.start > last:
            out.append(" ")
        out.append(text[token.start : token.end])
        last = token.end
    return "".join(out)


# The syntax tree: only what the subset reads.


@dataclass
class Name:
    text: str
    line: int
    quoted: bool = False
    start: int = 0
    end: int = 0


@dataclass
class Literal:
    value: str
    kind: str  # string or number
    line: int
    start: int = 0
    end: int = 0


@dataclass
class Field:
    """`record's field`, L4's genitive."""

    record: object
    name: Name
    line: int
    start: int
    end: int


@dataclass
class Percent:
    """`n%`: L4's percent, n divided by 100."""

    value: object
    line: int
    start: int
    end: int


@dataclass
class Not:
    operand: object
    line: int


@dataclass
class Binary:
    op: str  # and, or, rand, ror, unless, a comparison or arithmetic (OPERATORS)
    left: object
    right: object
    line: int  # the operator's line


@dataclass
class Paren:
    inner: object
    start: int = 0
    end: int = 0


@dataclass
class If:
    test: object
    then: object
    otherwise: object
    line: int


@dataclass
class Deontic:
    party: Name
    modal: str  # MUST, MUST NOT, SHANT, MAY, DO
    action: Name
    provided: object | None
    within: object | None
    hence: object | None
    lest: object | None
    line: int


@dataclass
class Breach:
    by: object | None
    because: object | None
    line: int


@dataclass
class Refuse:
    reason: str
    line: int


@dataclass
class Consider:
    subject: object
    branches: list[tuple[Name, object]]
    otherwise: object | None
    line: int


@dataclass
class Just:
    value: object
    line: int


@dataclass
class Annotations:
    desc: list[str] = field(default_factory=list)
    ref: list[str] = field(default_factory=list)
    nlg: list[str] = field(default_factory=list)
    at: list[tuple[str, int]] = field(default_factory=list)  # (kind, line), in order


@dataclass
class Declare:
    name: str
    constructors: list[str]
    line: int
    notes: Annotations = field(default_factory=Annotations)  # on its constructors


@dataclass
class Record:
    """`DECLARE name HAS`: a record type, with each field's type words."""

    name: str
    fields: dict[str, tuple[str, ...]]
    descs: dict[str, str]  # a field's last @desc, which gives its kind as an input's does
    line: int


@dataclass
class Import:
    module: str
    line: int


@dataclass
class Assume:
    name: str
    annotations: Annotations
    line: int
    type: tuple[str, ...] = ("BOOLEAN",)


@dataclass
class Param:
    name: str
    type: tuple[str, ...]
    desc: str | None
    notes: Annotations = field(default_factory=Annotations)


@dataclass
class Rule:
    name: str
    params: list[str]
    givens: list[Param]
    giveth: tuple[str, ...] | None
    form: str  # IF, IS or MEANS
    body: object
    where: dict[str, object]
    annotations: Annotations
    line: int


Decl = Declare | Record | Import | Assume | Rule


# The parser.

_DIRECTIVES = frozenset({"#EVAL", "#ASSERT", "#CHECK", "#TRACE", "#EVALTRACE"})
# L4's built-in modules: importing one brings in library functions, not rules. A file of
# the same name takes its place, as it does in L4.
BUILT_IN_MODULES = frozenset({"prelude", "daydate"})


@dataclass
class _Cont:
    op: str
    prio: int
    right: bool  # associates to the right
    line: int  # the line of the operand after the operator
    col: int  # the operator's column
    arg: object


class Parser:
    """Recursive descent over the token list, one top-level declaration at a time.

    What the reader must log but the parser finds (tests, file-level annotations) is kept
    in `skipped` and `langs`, for the reader to log once the file is read: a refusal
    comes first (DECISIONS D23).
    """

    def __init__(self, tokens: list[Token], modules: Container[str] = ()) -> None:
        self.tokens = tokens
        self.modules = modules  # the names of the modules an IMPORT can find
        self.i = 0
        self.skipped: list[tuple[str, int]] = []  # (directive, line)
        self.langs: list[tuple[str, int]] = []  # (@lang's text, line)

    # Token helpers.

    def peek(self, ahead: int = 0) -> Token | None:
        token = self.raw(ahead)
        if token is not None and token.kind == "bad":
            raise L4Error(token.line, token.text)
        return token

    def raw(self, ahead: int = 0) -> Token | None:
        j = self.i + ahead
        return self.tokens[j] if j < len(self.tokens) else None

    def next(self) -> Token:
        token = self.peek()
        if token is None:
            last = self.tokens[-1].line if self.tokens else 1
            raise L4Error(last, "the file ends in the middle of a declaration")
        self.i += 1
        return token

    def at(self, *texts: str) -> bool:
        token = self.peek()
        return token is not None and token.kind == "keyword" and token.text in texts

    def at_kind(self, kind: str, ahead: int = 0) -> bool:
        token = self.peek(ahead)
        return token is not None and token.kind == kind

    def expect(self, *texts: str) -> Token:
        token = self.next()
        if token.kind != "keyword" or token.text not in texts:
            raise L4Error(token.line, f"expected {' or '.join(texts)}, found {_show(token)}")
        return token

    def name(self) -> Name:
        token = self.next()
        if token.kind != "name":
            raise L4Error(token.line, f"expected a name, found {_show(token)}")
        return Name(token.text, token.line, token.quoted, token.start, token.end)

    def note(self, notes: Annotations, token: Token) -> None:
        """An annotation: @desc, @ref and @nlg are kept; @lang is the file's."""
        if token.text == "@lang":
            self.langs.append((token.extra, token.line))
        else:
            _note(notes, token)

    # Top level.

    def declarations(self) -> list[Decl]:
        decls: list[Decl] = []
        notes = Annotations()
        while (token := self.peek()) is not None:
            if token.col != 1:
                raise L4Error(token.line, f"the subset does not read {_show(token)} here")
            if token.kind == "annotation":
                self.note(notes, self.next())
            elif token.kind == "section":
                self.next()
                notes = Annotations()
            elif token.kind == "directive":
                self.skip_directive()
            else:
                decls.append(self.declaration(notes))
                notes = Annotations()
        return decls

    def skip_directive(self) -> None:
        """#EVAL, #ASSERT and the like are tests of the rules, not rules: skip them,
        whatever their tokens, and let the reader log them."""
        token = self.next()
        if token.text not in _DIRECTIVES:
            raise L4Error(token.line, f"the subset does not read the directive {token.text}")
        self.skipped.append((token.text, token.line))
        body = []
        while (after := self.raw()) is not None and after.col != 1:
            body.append(after)
            self.i += 1
        if token.text == "#ASSERT":
            _check_assert_refused(body)

    def declaration(self, notes: Annotations) -> Decl:
        token = self.peek()
        assert token is not None
        if token.kind == "keyword" and token.text == "DECLARE":
            return self.declare()
        if token.kind == "keyword" and token.text == "ASSUME":
            return self.assume(notes)
        if token.kind == "keyword" and token.text == "IMPORT":
            return self.import_()
        if token.kind == "name" or (token.kind == "keyword" and token.text in _RULE_START):
            return self.rule(notes)
        raise L4Error(
            token.line, f"the subset does not read a declaration that starts {_show(token)}"
        )

    def import_(self) -> Import:
        start = self.next()
        module = self.name()
        if module.text not in self.modules and module.text not in BUILT_IN_MODULES:
            raise L4Error(
                start.line,
                f"the file imports the module `{module.text}`, which is not here: put "
                f"{module.text}.l4 beside the file, or give its text as one of the modules",
            )
        return Import(module.text, start.line)

    def declare(self) -> Declare | Record:
        start = self.next()
        name = self.name()
        if self.at("HAS"):
            self.next()
            fields, descs = self.fields()
            return Record(name.text, fields, descs, start.line)
        self.expect("IS")
        self.expect("ONE")
        self.expect("OF")
        constructors, notes = [], Annotations()
        while (token := self.peek()) is not None and token.col > 1:
            if token.kind == "symbol" and token.text == ",":
                self.next()
                continue
            if token.kind == "annotation":
                self.note(notes, self.next())
                continue
            constructor = self.name()
            if self.at("HAS"):
                raise L4Error(
                    token.line, f"{constructor.text} has fields; the subset does not read them"
                )
            constructors.append(constructor.text)
        return Declare(name.text, constructors, start.line, notes)

    def fields(self) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
        """A record's fields, `name IS A type`, each type the words on its line, and their
        @desc. A field whose type the subset cannot use is refused where it is read."""
        found: dict[str, tuple[str, ...]] = {}
        descs: dict[str, str] = {}
        while (token := self.peek()) is not None and token.col > 1:
            if token.kind == "symbol" and token.text == ",":
                self.next()
                continue
            name = self.name()
            self.expect("IS")
            article = self.expect("A", "AN")
            words = []
            while (word := self.peek()) is not None and word.line == article.line:
                if word.kind == "annotation" or (word.kind == "symbol" and word.text == ","):
                    break
                words.append(self.next().text)
            notes = Annotations()
            self.inline_notes(notes)
            found[name.text] = tuple(words)
            if notes.desc:
                descs[name.text] = notes.desc[-1]
        return found, descs

    def assume(self, notes: Annotations) -> Assume:
        start = self.next()
        name = self.name()
        kind = self.type_after_is(start.line)
        self.inline_notes(notes)
        return Assume(name.text, notes, start.line, kind)

    def type_after_is(self, line: int) -> tuple[str, ...]:
        """`IS A type`: the type's words, which must all be names on one line."""
        self.expect("IS")
        article = self.expect("A", "AN")
        words = []
        while (token := self.peek()) is not None and token.line == article.line:
            if token.kind == "annotation" or (token.kind == "symbol" and token.text == ","):
                break
            if token.kind != "name":
                raise L4Error(line, f"the subset does not read the type word {_show(token)}")
            words.append(self.next().text)
        return tuple(words)

    def inline_notes(self, notes: Annotations) -> None:
        while (token := self.peek()) is not None and token.kind == "annotation" and token.col > 1:
            self.note(notes, self.next())

    def rule(self, notes: Annotations) -> Rule:
        start = self.peek()
        assert start is not None
        givens: list[Param] = []
        giveth = None
        while True:
            token = self.peek()
            if token is not None and token.kind == "annotation":
                self.note(notes, self.next())
            elif self.at("GIVEN"):
                self.next()
                givens += self.params()
            elif self.at("GIVETH"):
                giveth = self.giveth()
            else:
                break
        return self.decide(notes, givens, giveth, start.line)

    def params(self) -> list[Param]:
        params = []
        while (token := self.peek()) is not None and token.kind == "name":
            if params and token.col == 1:
                break
            name = self.next().text
            kind = self.type_after_is(token.line)
            notes = Annotations()
            self.inline_notes(notes)
            desc = notes.desc[-1] if notes.desc else None
            params.append(Param(name, kind, desc, notes))
            if (comma := self.peek()) is not None and comma.kind == "symbol" and comma.text == ",":
                self.next()
        return params

    def giveth(self) -> tuple[str, ...]:
        token = self.next()
        article = self.expect("A", "AN")
        words = []
        while (word := self.peek()) is not None and word.line == article.line:
            if word.kind != "name":
                raise L4Error(token.line, f"the subset does not read the type word {_show(word)}")
            words.append(self.next().text)
        return tuple(words)

    def decide(
        self, notes: Annotations, givens: list[Param], giveth: tuple | None, line: int
    ) -> Rule:
        decide = self.at("DECIDE")
        if decide:
            self.next()
        name = self.name()
        params = []
        while (token := self.peek()) is not None and token.kind in ("name", "annotation"):
            if token.kind == "annotation":
                self.note(notes, self.next())
            else:
                params.append(self.name().text)
        form = self.expect(*(("IS", "IF") if decide else ("MEANS",))).text
        body = self.expr(1)
        where = self.where() if self.at("WHERE") else {}
        return Rule(name.text, params, givens, giveth, form, body, where, notes, line)

    def where(self) -> dict[str, object]:
        """WHERE: local definitions `name MEANS expression`, all in one column."""
        self.next()
        local: dict[str, object] = {}
        first = self.peek()
        while (token := self.peek()) is not None and first is not None and token.col == first.col:
            name = self.name()
            self.expect("MEANS", "IS")
            local[name.text] = self.expr(token.col)
        return local

    # Expressions.

    def expr(self, p: int) -> object:
        """L4's `indentedExpr p`: a base expression, then every operator right of column p."""
        first = self.peek()
        if first is None or first.col <= p:
            line = first.line if first else self.tokens[-1].line
            raise L4Error(line, "expected an expression here")
        conts: list[tuple[_Cont, int]] = []
        head = self.base()
        while (op := self.peek()) is not None and op.kind in ("keyword", "operator"):
            if op.col <= p:
                break
            if op.text in REFUSED_OPERATORS:
                raise L4Error(op.line, f"the subset does not read the operator {op.text}")
            found = self.operator()
            if found is None:
                break
            name, prio, right = found
            operand = self.peek()
            if operand is None:
                raise L4Error(op.line, f"{op.text} has nothing after it")
            cont = _Cont(name, prio, right, operand.line, op.col, self.base())
            conts.append((cont, op.line))
        return _combine(first.line, head, conts)

    def operator(self) -> tuple[str, int, bool] | None:
        """The operator at the cursor, of one or two words, consumed; or None."""
        for size in (2, 1):
            spelt = tuple(t.text for k in range(size) if (t := self.raw(k)) is not None)
            if len(spelt) == size and spelt in OPERATORS:
                self.i += size
                return OPERATORS[spelt]
        return None

    def base(self) -> object:
        token = self.peek()
        assert token is not None
        if token.kind == "symbol" and token.text == "(":
            self.next()
            inner = self.expr(0)
            close = self.next()
            if close.text != ")":
                raise L4Error(close.line, f"expected ), found {_show(close)}")
            return self.fields_of(Paren(inner, token.start, close.end))
        if token.kind == "keyword":
            parse = _BASE.get(token.text)
            if parse is None:
                raise L4Error(token.line, f"the subset does not read {token.text} here")
            return parse(self)
        if token.kind in ("string", "number"):
            self.next()
            literal = Literal(token.text, token.kind, token.line, token.start, token.end)
            if token.kind == "number" and self.at_kind("percent"):
                sign = self.next()
                return Percent(literal, token.line, token.start, sign.end)
            return literal
        if token.kind == "name":
            return self.reference()
        raise L4Error(token.line, f"the subset does not read {_show(token)} here")

    def fields_of(self, node: object) -> object:
        """`node's field's field …`: L4's genitive, binding tighter than any operator."""
        while self.at_kind("genitive"):
            self.next()
            name = self.name()
            node = Field(node, name, name.line, _span(node)[0], name.end)
        return node

    def reference(self) -> object:
        name = self.name()
        if name.text == "JUST" and not name.quoted:
            return Just(self.base(), name.line)
        node = self.fields_of(name)
        after = self.peek()
        if after is not None and after.line == name.line and _starts_argument(after):
            raise L4Error(
                name.line, f"{name.text} is applied to arguments; the subset does not read that"
            )
        return node

    def negation(self) -> Not:
        token = self.next()
        operand = self.expr(token.col)
        if _reaches_over(operand, token.line):
            raise L4Error(
                token.line,
                "on one line, NOT reaches to the end of the line, over a connective; L4 refuses "
                "this too (check/negation-reaches-over-connective). Use brackets",
            )
        return Not(operand, token.line)

    def conditional(self) -> If:
        token = self.next()
        test = self.expr(token.col)
        self.expect("THEN")
        then = self.expr(token.col)
        self.expect("ELSE")
        return If(test, then, self.expr(token.col), token.line)

    def deontic(self) -> Deontic:
        before = self.raw(-1) if self.i > 0 else None
        bracketed = before is not None and before.kind == "symbol" and before.text == "("
        token = self.next()
        c = token.col
        party = self.expr(c)
        if not isinstance(party, Name):
            raise L4Error(token.line, "PARTY must name one party; the subset reads no other form")
        modal = self.expect("MUST", "MAY", "SHANT", "DO")
        text = modal.text
        if text == "MUST" and self.at("NOT"):
            self.next()
            text = "MUST NOT"
        action = self.name()
        after = self.peek()
        if after is not None and after.col > c and _starts_argument(after):
            raise L4Error(
                action.line,
                f"the action {action.text} has arguments; the subset does not read them",
            )
        words = ("PROVIDED", "WITHIN", "HENCE", "LEST")
        clauses = [self.clause(word, c, bracketed) for word in words]
        return Deontic(party, text, action, *clauses, token.line)

    def clause(self, word: str, c: int, bracketed: bool) -> object | None:
        """A clause of the PARTY rule at column c. L4 gives a clause to the innermost
        PARTY still open. One left of that PARTY is read only when the PARTY opens a
        bracket, which the clause is inside, so the layout cannot mislead."""
        token = self.peek()
        if not self.at(word):
            return None
        assert token is not None
        if token.col < c and not bracketed:
            raise L4Error(
                token.line,
                f"{word} is left of its PARTY; the layout does not show which rule it belongs to",
            )
        self.next()
        return self.expr(c)

    def breach(self) -> Breach:
        token = self.next()
        by = self.expr(token.col) if self.at("BY") and self.next() else None
        because = self.expr(token.col) if self.at("BECAUSE") and self.next() else None
        return Breach(by, because, token.line)

    def refuse(self) -> Refuse:
        token = self.next()
        reason = self.next()
        if reason.kind != "string":
            raise L4Error(token.line, "REFUSE takes a string")
        return Refuse(reason.text, token.line)

    def consider(self) -> Consider:
        token = self.next()
        subject = self.expr(token.col)
        branches, otherwise = [], None
        while self.at("WHEN", "OTHERWISE") or (
            (comma := self.peek()) is not None and comma.kind == "symbol" and comma.text == ","
        ):
            word = self.next()
            if word.text == "WHEN":
                pattern = self.name()
                self.expect("THEN")
                branches.append((pattern, self.expr(word.col)))
            elif word.text == "OTHERWISE":
                otherwise = self.expr(word.col)
        return Consider(subject, branches, otherwise, token.line)


_RULE_START = frozenset({"GIVEN", "GIVETH", "DECIDE"})
_BASE = {
    "NOT": Parser.negation,
    "IF": Parser.conditional,
    "PARTY": Parser.deontic,
    "BREACH": Parser.breach,
    "REFUSE": Parser.refuse,
    "CONSIDER": Parser.consider,
}
_CONNECTIVES = frozenset({"and", "or", "rand", "ror", "unless"})


def _check_assert_refused(body: list[Token]) -> None:
    """L4 refuses `#ASSERT REFUSED … BREACH BECAUSE …` with that BECAUSE outside brackets:
    it could be the BREACH's reason or the directive's. The subset skips tests, but not
    one that L4 rejects."""
    if not body or body[0].text != "REFUSED" or body[0].kind != "keyword":
        return
    depth, breach = 0, False
    for token in body:
        if token.kind == "symbol" and token.text in "()":
            depth += 1 if token.text == "(" else -1
        elif depth == 0 and token.kind == "keyword" and token.text == "BREACH":
            breach = True
        elif depth == 0 and breach and token.kind == "keyword" and token.text == "BECAUSE":
            raise L4Error(
                token.line,
                "in #ASSERT REFUSED, a BECAUSE after BREACH and outside brackets could be the "
                "BREACH's reason or the test's; L4 refuses it too. Use brackets",
            )


def _starts_argument(token: Token) -> bool:
    return token.kind in ("name", "string", "number") or token.text == "("


def _span(node: object) -> tuple[int, int]:
    """Where a value expression starts and ends in the text."""
    if isinstance(node, Binary):
        return _span(node.left)[0], _span(node.right)[1]
    start, end = getattr(node, "start", None), getattr(node, "end", None)
    if start is None or end is None:
        raise L4Error(getattr(node, "line", 1), "the subset reads no such value here")
    return start, end


span = _span


def _reaches_over(node: object, line: int) -> bool:
    """Whether a connective outside brackets sits on `line` (where a NOT began)."""
    if isinstance(node, Binary):
        here = node.op in _CONNECTIVES and node.line == line
        return here or _reaches_over(node.left, line) or _reaches_over(node.right, line)
    return False


def _combine(line: int, head: object, conts: list[tuple[_Cont, int]]) -> object:
    """L4's `combine`: operator precedence, with layout deciding between lines.

    On one line, priority decides. Across lines, the operator further right binds
    tighter, and priority decides only between operators in the same column.
    """
    stack: list[tuple[object, _Cont, int, int]] = []  # (left, operator, its line, operand line)
    focus, rest = head, list(conts)
    while rest or stack:
        if rest and (not stack or _stronger(rest[0][0], stack[-1][1], stack[-1][3])):
            cont, op_line = rest.pop(0)
            stack.append((focus, cont, op_line, line))
            focus, line = cont.arg, cont.line
            continue
        left, cont, op_line, line = stack.pop()
        focus = Binary(cont.op, left, focus, op_line)
    return focus


def _stronger(new: _Cont, old: _Cont, old_line: int) -> bool:
    if new.line == old_line:
        return _prio_stronger(new, old)
    return new.col > old.col or (new.col == old.col and _prio_stronger(new, old))


def _prio_stronger(new: _Cont, old: _Cont) -> bool:
    return new.prio > old.prio or (new.prio == old.prio and old.right)


def _note(notes: Annotations, token: Token) -> None:
    kind = token.text[1:]
    base = kind.split(":", 1)[0]  # `@nlg:en`, a wording tagged with its language
    if base in ("desc", "ref", "nlg") and (base == "nlg" or base == kind):
        getattr(notes, base).append(token.extra)
    elif kind != "export":
        raise L4Error(token.line, f"the subset does not read the annotation {token.text}")
    notes.at.append((kind, token.line))


def _show(token: Token) -> str:
    return f"`{token.text}`" if token.quoted else repr(token.text)
