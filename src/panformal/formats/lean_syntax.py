"""Lexer and parser for the part of Lean 4 that panformal's Lean reader reads (D18).

The lexer splits any Lean file into tokens, keeping the comments that come before each
token. The parser reads commands and the expressions that data on Panformal.Kernel
needs, and refuses everything else with its line number.
"""

import re
from dataclasses import dataclass, field


class LeanError(ValueError):
    """Lean that panformal does not read, or that is not Lean at all."""

    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"Lean line {line}: {message}")
        self.line = line


@dataclass(frozen=True)
class Comment:
    kind: str  # "doc" (/--), "module" (/-!) or "block" (/-)
    text: str
    line: int


@dataclass(frozen=True)
class Token:
    kind: str  # ident, ctor (.name), string, number, symbol, command, scientific, char, eof
    text: str
    line: int
    col: int
    comments: tuple[Comment, ...] = ()


# Multi-character symbols, longest first; any other character is a symbol on its own.
_SYMBOLS = ("|>.", ":=", "<|", "|>", "=>", "->", "<;>", "@[", "..", "++", "&&", "||", "==", "!=")
_ESCAPES = {"\\": "\\", '"': '"', "'": "'", "n": "\n", "t": "\t", "r": "\r"}


def _ident_start(ch: str) -> bool:
    return ch == "_" or ch == "«" or (ch.isalpha() and ch not in "λΠΣ")


def _ident_rest(ch: str) -> bool:
    return ch.isalnum() or ch in "_'!?" or "₀" <= ch <= "ₜ"


# Runs the lexer takes at once. In a str pattern `\w` is exactly `ch.isalnum() or ch ==
# "_"` and `\s` exactly `ch.isspace()` (the runtime's Unicode tables, as str uses), so a
# run is what the character loops took: IDENT_REST is `_ident_rest`, SPACE `isspace`.
IDENT_REST = re.compile("[\\w'!?\u2080-\u209c]*")
SPACE = re.compile(r"\s+")
_NESTING = re.compile(r"/-|-/")
_STRING_PLAIN = re.compile(r'[^"\\]+')


class _Lexer:
    def __init__(self, text: str) -> None:
        self.text = text
        self.i = 0
        self.line = 1
        self.line_start = 0
        self.comments: list[Comment] = []
        self.all_comments: list[Comment] = []

    def error(self, message: str) -> LeanError:
        return LeanError(self.line, message)

    def peek(self, k: int = 0) -> str:
        j = self.i + k
        return self.text[j] if j < len(self.text) else ""

    def advance(self, n: int = 1) -> str:
        chunk = self.text[self.i : self.i + n]
        if newlines := chunk.count("\n"):
            self.line += newlines
            self.line_start = self.i + chunk.rfind("\n") + 1
        self.i += n
        return chunk

    def run(self) -> list[Token]:
        out = []
        while True:
            self.skip_trivia()
            line, col = self.line, self.i - self.line_start
            kind, text = self.token()
            out.append(Token(kind, text, line, col, tuple(self.comments)))
            self.comments = []
            if kind == "eof":
                return out

    def skip_trivia(self) -> None:
        while self.i < len(self.text):
            ch = self.peek()
            if space := SPACE.match(self.text, self.i):
                self.advance(space.end() - self.i)
            elif ch == "-" and self.peek(1) == "-":
                end = self.text.find("\n", self.i)
                self.advance((len(self.text) if end < 0 else end) - self.i)
            elif ch == "/" and self.peek(1) == "-":
                self.block_comment()
            else:
                return

    def block_comment(self) -> None:
        line = self.line
        kind = {"-": "doc", "!": "module"}.get(self.peek(2), "block")
        self.advance(3 if kind != "block" else 2)
        start, depth = self.i, 1
        while depth:
            # The next `/-` or `-/`: the two cannot start at one place, so the first
            # match is where a scan character by character would find one.
            found = _NESTING.search(self.text, self.i)
            if found is None:
                raise LeanError(line, "a comment is not closed")
            self.advance(found.end() - self.i)
            depth += 1 if found.group() == "/-" else -1
        comment = Comment(kind, self.text[start : self.i - 2].strip(), line)
        self.comments.append(comment)
        self.all_comments.append(comment)

    def token(self) -> tuple[str, str]:
        ch = self.peek()
        if not ch:
            return "eof", ""
        if ch == '"':
            return "string", self.string()
        if ch == "r" and (self.peek(1) == '"' or self.peek(1) == "#"):
            raw = self.raw_string()
            if raw is not None:
                return "string", raw
        if ch.isdigit():
            return self.number()
        if ch == "'":
            return "char", self.char()
        if _ident_start(ch):
            name = self.ident()
            if name.endswith("!") and self.peek() == '"':
                self.string()  # s!"…", an interpolated string: read past it
                return "symbol", name + '"…"'
            return "ident", name
        if ch == "." and _ident_start(self.peek(1)) and not self.joined():
            self.advance()
            return "ctor", self.ident()
        if ch == "#" and self.peek(1).isalpha():
            self.advance()
            return "command", "#" + self.ident()
        for symbol in _SYMBOLS:
            if self.text.startswith(symbol, self.i):
                return "symbol", self.advance(len(symbol))
        return "symbol", self.advance()

    def joined(self) -> bool:
        """Whether the character before the dot ends a term, as in `x.y` or `(e).y`."""
        before = self.text[self.i - 1] if self.i else " "
        return _ident_rest(before) or before in ')]}⟩»"'

    def ident(self) -> str:
        parts = [self.segment()]
        while self.peek() == "." and _ident_start(self.peek(1)):
            self.advance()
            parts.append(self.segment())
        return ".".join(parts)

    def segment(self) -> str:
        if self.peek() == "«":
            end = self.text.find("»", self.i)
            if end < 0:
                raise self.error("a «name» is not closed")
            return self.advance(end + 1 - self.i)[1:-1]
        start = self.i
        self.advance()
        self.advance(IDENT_REST.match(self.text, self.i).end() - self.i)
        return self.text[start : self.i]

    def number(self) -> tuple[str, str]:
        match = re.compile(r"0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|[0-9][0-9_]*").match(
            self.text, self.i
        )
        assert match is not None
        text = self.advance(len(match.group()))
        scientific = re.compile(r"\.[0-9]|[eE][-+]?[0-9]").match(self.text, self.i)
        if scientific and text.isdigit():
            rest = re.compile(r"(\.[0-9]+)?([eE][-+]?[0-9]+)?").match(self.text, self.i)
            assert rest is not None
            return "scientific", text + self.advance(len(rest.group()))
        return "number", str(int(text.replace("_", ""), 0))

    def string(self) -> str:
        line = self.line
        self.advance()
        out = []
        while True:
            if run := _STRING_PLAIN.match(self.text, self.i):
                out.append(self.advance(run.end() - self.i))
            ch = self.peek()
            if not ch:
                raise LeanError(line, "a string is not closed")
            self.advance()
            if ch == '"':
                return "".join(out)
            out.append(self.escape() if ch == "\\" else ch)

    def escape(self) -> str:
        ch = self.peek()
        if ch in _ESCAPES:
            self.advance()
            return _ESCAPES[ch]
        if ch == "\n":  # a string gap: the newline and the spaces after it vanish
            while self.peek().isspace():
                self.advance()
            return ""
        for prefix, width in (("x", 2), ("u", 4)):
            digits = self.text[self.i + 1 : self.i + 1 + width]
            if ch == prefix and re.fullmatch(f"[0-9a-fA-F]{{{width}}}", digits):
                self.advance(1 + width)
                return chr(int(digits, 16))
        raise self.error(f"Lean has no string escape \\{ch}")

    def raw_string(self) -> str | None:
        match = re.compile(r'r(#*)"').match(self.text, self.i)
        if match is None:
            return None
        closing = '"' + match.group(1)
        end = self.text.find(closing, match.end())
        if end < 0:
            raise self.error("a raw string is not closed")
        body = self.text[match.end() : end]
        self.advance(end + len(closing) - self.i)
        return body

    def char(self) -> str:
        match = re.compile(r"'(\\.[0-9a-fA-F]*|[^'\\])'").match(self.text, self.i)
        if match is None:  # a quoted name such as 'x is not a character literal
            return self.advance()
        return self.advance(len(match.group()))


def tokens(text: str) -> tuple[list[Token], list[Comment]]:
    """Every token of `text`, each with the comments just before it, and every comment."""
    lexer = _Lexer(text)
    return lexer.run(), lexer.all_comments


# --- syntax ----------------------------------------------------------------------------

Type = str | tuple[str, "Type"]  # "Cond", ("List", "Cond"), ("Option", ("List", "Cond"))


@dataclass(frozen=True)
class Field:
    name: str
    value: "Node"
    line: int
    col: int
    comments: tuple[Comment, ...]


@dataclass(frozen=True)
class Node:
    kind: str  # name, ctor, string, number, app, list, struct, anon, typed
    line: int
    comments: tuple[Comment, ...] = ()
    text: str = ""  # a name, a constructor, a string's value or a number's digits
    items: tuple["Node", ...] = ()  # app (head first), list and anon
    fields: tuple[Field, ...] = ()  # struct
    base: str = ""  # struct: the name before `with`
    type: Type | None = None  # typed


@dataclass(frozen=True)
class Def:
    name: str  # in full, with its namespace
    type: Type
    body: Node
    line: int
    comments: tuple[Comment, ...]
    scope: tuple[str, ...]  # namespaces to look names up in, innermost first


@dataclass
class Module:
    imports: list[tuple[str, int]] = field(default_factory=list)
    defs: list[Def] = field(default_factory=list)
    comments: list[Comment] = field(default_factory=list)
    skipped: list[tuple[str, int]] = field(default_factory=list)  # (command, line)


# Commands that hold proofs or checks, not data: skipped to the next command.
SKIPPED = frozenset({"theorem", "example"})
COMMANDS = frozenset(
    """
    import open namespace section end def theorem example abbrev structure inductive class
    instance axiom opaque variable universe set_option attribute noncomputable private
    protected partial unsafe mutual macro macro_rules syntax notation infix infixl infixr
    prefix postfix elab deriving lemma
    """.split()  # noqa: SIM905 (a word list reads better as text)
)
_STOP = frozenset({",", "]", ")", "}", "⟩", ":=", ":", "where", "with", "in"})
_WHY = {
    "<|": "`<|`; write the argument in brackets",
    "|>": "`|>`; write the argument in brackets",
    "|>.": "`|>.` (a function call)",
    "fun": "functions",
    "let": "`let`",
    "if": "`if`",
    "match": "`match`",
    "do": "`do`",
    "by": "tactics",
    "++": "`++`",
}


def _outside(token: Token) -> LeanError:
    what = _WHY.get(token.text, f"`{token.text}`")
    if token.text.endswith('!"…"'):
        what = f"an interpolated string ({token.text})"
    return LeanError(token.line, f"{what} is outside the Lean that panformal reads")


class _Parser:
    def __init__(self, text: str) -> None:
        self.tokens, comments = tokens(text)
        self.pos = 0
        self.module = Module(comments=comments)
        self.namespaces: list[str] = []
        self.sections: list[tuple[str, str]] = []  # (kind, name)
        self.opens: list[list[str]] = [[]]
        self.scoped_open: list[str] = []

    @property
    def tok(self) -> Token:
        return self.tokens[self.pos]

    def at(self, k: int = 1) -> Token:
        return self.tokens[min(self.pos + k, len(self.tokens) - 1)]

    def take(self) -> Token:
        token = self.tok
        self.pos = min(self.pos + 1, len(self.tokens) - 1)
        return token

    def expect(self, text: str) -> Token:
        if self.tok.text != text or self.tok.kind not in ("symbol", "ident"):
            raise LeanError(self.tok.line, f"expected `{text}`, found {self.describe()}")
        return self.take()

    def describe(self, token: Token | None = None) -> str:
        token = token or self.tok
        return "the end of the file" if token.kind == "eof" else f"`{token.text}`"

    def is_command(self, token: Token | None = None) -> bool:
        token = token or self.tok
        if token.kind == "command":
            return True
        return token.kind == "ident" and token.text in COMMANDS

    # --- commands ------------------------------------------------------------------

    def parse(self) -> Module:
        while self.tok.kind != "eof":
            self.command()
        return self.module  # Lean closes what is still open at the end of the file

    def command(self) -> None:
        token = self.tok
        if not self.is_command():
            raise LeanError(token.line, f"expected a command, found {self.describe()}")
        if token.text in SKIPPED or token.kind == "command":
            self.skip()
            return
        handler = {
            "import": self.import_,
            "open": self.open_,
            "namespace": self.namespace,
            "section": self.section,
            "end": self.end,
            "def": self.definition,
        }.get(token.text)
        if handler is None:
            what = f"`{token.text}`"
            raise LeanError(token.line, f"{what} is outside the Lean that panformal reads")
        handler()

    def skip(self) -> None:
        """Skip a theorem, example or # command: up to the next command at column 0."""
        token = self.take()
        self.module.skipped.append((token.text, token.line))
        while self.tok.kind != "eof" and not (self.tok.col == 0 and self.is_command()):
            self.take()
        self.scoped_open = []

    def import_(self) -> None:
        line = self.take().line
        if self.module.defs or self.namespaces or self.sections:
            raise LeanError(line, "`import` must come before every other command")
        while self.tok.kind == "ident" and self.tok.line == line and not self.is_command():
            self.module.imports.append((self.take().text, line))

    def open_(self) -> None:
        line = self.take().line
        names = []
        while self.tok.kind == "ident" and self.tok.line == line and not self.is_command():
            if self.tok.text in ("in", "hiding", "renaming"):
                break
            names.append(self.take().text)
        if not names or self.tok.text in ("hiding", "renaming", "("):
            raise LeanError(line, "only `open A B` and `open A in` are read")
        if self.tok.text == "in":
            self.take()
            self.scoped_open = names
        else:
            self.opens[-1].extend(names)

    def namespace(self) -> None:
        self.take()
        name = self.name_token("a namespace").text
        self.sections.append(("namespace", name))
        self.namespaces.append(name)
        self.opens.append([])

    def section(self) -> None:
        line = self.take().line
        name = self.take().text if self.tok.kind == "ident" and self.tok.line == line else ""
        self.sections.append(("section", name))
        self.opens.append([])

    def end(self) -> None:
        line = self.take().line
        name = self.take().text if self.tok.kind == "ident" and self.tok.line == line else ""
        if not self.sections or self.sections[-1][1] != name:
            closes = f"end {name}".strip()
            raise LeanError(line, f"`{closes}` closes nothing that is open")
        kind, _ = self.sections.pop()
        self.opens.pop()
        if kind == "namespace":
            self.namespaces.pop()

    def name_token(self, what: str) -> Token:
        if self.tok.kind != "ident" or self.is_command():
            raise LeanError(self.tok.line, f"expected {what}, found {self.describe()}")
        return self.take()

    def scope(self) -> tuple[str, ...]:
        """Where a name used here is looked up: enclosing namespaces, then opened ones."""
        inner = [".".join(self.namespaces[:k]) for k in range(len(self.namespaces), 0, -1)]
        opened = [name for level in reversed(self.opens) for name in level]
        return tuple(inner + self.scoped_open + opened + [""])

    def definition(self) -> None:
        keyword = self.take()
        comments = keyword.comments
        name = self.name_token("a name").text
        if self.tok.text != ":":
            bare = "a definition without a type"
            what = "parameters" if self.tok.text in ("(", "{", "[") else bare
            raise LeanError(keyword.line, f"{what} is outside the Lean that panformal reads")
        self.take()
        type_ = self.type_()
        if self.tok.text == "where":
            self.take()
            body = self.where_fields(keyword.line)
        else:
            self.expect(":=")
            body = self.expr()
        if not self.is_command() and self.tok.kind != "eof":
            raise _outside(self.tok)
        full = ".".join(self.namespaces + [name])
        self.module.defs.append(Def(full, type_, body, keyword.line, comments, self.scope()))
        self.scoped_open = []

    def where_fields(self, line: int) -> Node:
        fields: list[Field] = []
        while self.tok.kind == "ident" and self.at().text == ":=" and self.tok.col > 0:
            fields.append(self.field(fields))
        return Node("struct", line, fields=tuple(fields))

    # --- types and expressions -------------------------------------------------------

    def type_(self) -> Type:
        if self.tok.text == "(":
            self.take()
            inner = self.type_()
            self.expect(")")
            return inner
        token = self.name_token("a type")
        name = token.text.removeprefix("Panformal.")
        if name in ("List", "Option"):
            return (name, self.type_atom())
        return name

    def type_atom(self) -> Type:
        if self.tok.text == "(":
            return self.type_()
        token = self.name_token("a type")
        return token.text.removeprefix("Panformal.")

    def ends_argument(self) -> bool:
        token = self.tok
        if token.kind == "eof" or self.is_command():
            return True
        if token.kind in ("symbol", "ident") and token.text in _STOP:
            return True
        return token.kind == "ident" and self.at().text == ":="

    def expr(self) -> Node:
        head = self.atom()
        args = []
        while not self.ends_argument():
            args.append(self.atom())
        if not args:
            return head
        if head.kind not in ("name", "ctor"):
            raise LeanError(head.line, "only a constructor or `some` can be applied")
        return Node("app", head.line, head.comments, items=(head, *args))

    def atom(self) -> Node:
        token = self.tok
        comments = token.comments
        if token.kind == "ident" and token.text not in _WHY and not self.is_command():
            self.take()
            return Node("name", token.line, comments, text=token.text)
        if token.kind in ("ctor", "string", "number"):
            self.take()
            return Node(token.kind, token.line, comments, text=token.text)
        openers = {"(": self.paren, "[": self.list_, "{": self.struct, "⟨": self.anon}
        opener = openers.get(token.text)
        if token.kind == "symbol" and opener is not None:
            self.take()
            return opener(token)
        if token.kind == "scientific":
            message = (
                f"the kernel has no decimal literals such as {token.text}; write ⟨digits, places⟩"
            )
            raise LeanError(token.line, message)
        raise _outside(token)

    def paren(self, opener: Token) -> Node:
        inner = self.expr()
        if self.tok.text == ":":
            self.take()
            inner = Node("typed", inner.line, inner.comments, items=(inner,), type=self.type_())
        self.expect(")")
        return Node(inner.kind, inner.line, opener.comments + inner.comments, inner.text,
                    inner.items, inner.fields, inner.base, inner.type)  # fmt: skip

    def separated(self, closer: str) -> tuple[Node, ...]:
        items = []
        while self.tok.text != closer:
            items.append(self.expr())
            if self.tok.text != ",":
                break
            self.take()
        self.expect(closer)
        return tuple(items)

    def list_(self, opener: Token) -> Node:
        return Node("list", opener.line, opener.comments, items=self.separated("]"))

    def anon(self, opener: Token) -> Node:
        return Node("anon", opener.line, opener.comments, items=self.separated("⟩"))

    def struct(self, opener: Token) -> Node:
        base = ""
        if self.tok.kind == "ident" and self.at().text == "with":
            base = self.take().text
            self.take()
        fields = []
        while self.tok.text != "}":
            if self.tok.kind != "ident" or self.at().text != ":=":
                found = self.describe()
                raise LeanError(self.tok.line, f"expected `field := value`, found {found}")
            fields.append(self.field(fields))
            if self.tok.text == ",":
                self.take()
        self.expect("}")
        return Node("struct", opener.line, opener.comments, fields=tuple(fields), base=base)

    def field(self, before: list[Field]) -> Field:
        """One `name := value`. As in Lean, no field starts left of the first one."""
        name = self.take()
        if before and name.col < before[0].col:
            message = f"the field `{name.text}` starts left of the first field, as Lean forbids"
            raise LeanError(name.line, message)
        self.take()  # :=
        value = self.expr()
        return Field(name.text, value, name.line, name.col, name.comments)


def parse(text: str) -> Module:
    """The commands of a Lean file, or a LeanError naming the first line it cannot read."""
    return _Parser(text).parse()
