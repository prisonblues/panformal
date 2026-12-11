"""A reader for the Prolog terms of s(CASP) programs (see docs/DECISIONS.md D17).

It follows ISO Prolog as SWI-Prolog reads it: names, variables, numbers, quoted atoms
with their escapes, strings, comments, lists, curly terms and operators, with SWI-Prolog's
default operator table plus the operators s(CASP) adds (`not`, `::`, `#`, `pred`,
`abducible` and the rest). It turns text into clauses of terms; what the clauses mean is
for scasp_read and scasp_rules. Text that is not Prolog raises `ScaspError` with its line.
"""

import re
from dataclasses import dataclass, field


class ScaspError(ValueError):
    """An s(CASP) program that panformal does not read, or that is not Prolog at all."""

    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"s(CASP) line {line}: {message}")
        self.line = line


# Terms. Every term knows the line it starts on, for error messages.


@dataclass(frozen=True)
class Atom:
    name: str
    line: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Var:
    name: str
    line: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Num:
    text: str
    line: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Str:
    """A double-quoted or back-quoted text."""

    text: str
    line: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Compound:
    name: str
    args: tuple
    line: int = field(default=0, compare=False)


Term = Atom | Var | Num | Str | Compound


@dataclass(frozen=True)
class Clause:
    """One clause or directive, with the `%` comments on the lines just before it."""

    term: Term
    line: int
    comments: tuple[str, ...]


# Operators: SWI-Prolog's defaults (manual section 4.25) and those s(CASP) adds
# (prolog/scasp/ops.pl and prolog/scasp.pl in the pack).
PREFIX = {
    ":-": (1200, "fx"), "?-": (1200, "fx"), "#": (1200, "fx"),
    "dynamic": (1150, "fx"), "discontiguous": (1150, "fx"), "initialization": (1150, "fx"),
    "meta_predicate": (1150, "fx"), "module_transparent": (1150, "fx"),
    "multifile": (1150, "fx"), "public": (1150, "fx"), "thread_local": (1150, "fx"),
    "table": (1150, "fx"), "pred": (1150, "fx"), "show": (1150, "fx"),
    "abducible": (1150, "fx"), "include": (1150, "fx"), "compute": (1150, "fx"),
    "describe": (1150, "fx"), "sld": (1150, "fx"), "scasp_dynamic": (1150, "fx"),
    "?": (1150, "fx"), "??": (1150, "fx"),
    "\\+": (900, "fy"), "not": (900, "fy"),
    "-": (200, "fy"), "+": (200, "fy"), "\\": (200, "fy"),
    "$": (1, "fx"),
}  # fmt: skip
INFIX = {
    ":-": (1200, "xfx"), "-->": (1200, "xfx"),
    "|": (1100, "xfy"), ";": (1100, "xfy"),
    "->": (1050, "xfy"), "*->": (1050, "xfy"), ",": (1000, "xfy"),
    ":=": (990, "xfx"), "::": (950, "xfx"),
    **{
        op: (700, "xfx")
        for op in (
            "=", "\\=", "==", "\\==", "@<", "@>", "@=<", "@>=", "=..", "is", "=:=", "=\\=",
            "<", ">", "=<", ">=", ">:<", ":<", "as", "#=", "#<>", "#<", "#>", "#=<", "#>=",
            "#\\=", "~>", "<~", "\u2209",
        )
    },
    "+": (500, "yfx"), "-": (500, "yfx"), "/\\": (500, "yfx"), "\\/": (500, "yfx"),
    "xor": (500, "yfx"),
    "*": (400, "yfx"), "/": (400, "yfx"), "//": (400, "yfx"), "rem": (400, "yfx"),
    "mod": (400, "yfx"), "div": (400, "yfx"), "<<": (400, "yfx"), ">>": (400, "yfx"),
    "divmod": (400, "yfx"), "rdiv": (400, "yfx"),
    "**": (200, "xfx"), "^": (200, "xfy"),
}  # fmt: skip
INFIX[":"] = (200, "xfy")  # module qualification

# Tokens.

SYMBOL_CHARS = set("#$&*+-./:<=>?@^~\\")
SOLO = set("!,;|")
PUNCT = set("()[]{}")
# A run of word characters: in a str pattern `\w` is exactly `ch.isalnum() or ch == "_"`
# (both use the runtime's Unicode tables), so a run is what a character loop would take.
WORD = re.compile(r"\w*")
# A run of a quoted text's characters that need no attention: not its quote, a backslash
# or a line end.
_PLAIN = {q: re.compile(f"[^{q}\\\\\n]+") for q in "'\"`"}
_ESCAPES = {
    "n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v",
    "0": "\0", "e": "\x1b", "s": " ", "\\": "\\", "'": "'", '"': '"', "`": "`",
}  # fmt: skip


@dataclass(frozen=True)
class Token:
    kind: str  # name, qname, var, num, str, bq, punct, end
    text: str
    line: int
    layout_before: bool  # whitespace or a comment just before it
    functional: bool = False  # a name followed at once by `(`


class _Lexer:
    def __init__(self, text: str) -> None:
        self.text, self.pos, self.line = text, 0, 1
        self.tokens: list[Token] = []
        self.comments: list[tuple[int, str]] = []

    def run(self) -> tuple[list[Token], list[tuple[int, str]]]:
        while True:
            layout = self._skip_layout()
            if self.pos >= len(self.text):
                return self.tokens, self.comments
            self._token(layout)

    def _skip_layout(self) -> bool:
        start = self.pos
        text = self.text
        while self.pos < len(text):
            ch = text[self.pos]
            if ch == "\n":
                self.line += 1
                self.pos += 1
            elif ch.isspace():
                self.pos += 1
            elif ch == "%":
                end = text.find("\n", self.pos)
                end = len(text) if end < 0 else end
                self.comments.append((self.line, text[self.pos + 1 : end]))
                self.pos = end
            elif text.startswith("/*", self.pos):
                end = text.find("*/", self.pos + 2)
                if end < 0:
                    raise ScaspError(self.line, "a /* comment is never closed")
                self.line += text.count("\n", self.pos, end)
                self.pos = end + 2
            else:
                break
        return self.pos > start or self.pos == 0

    def _add(self, kind: str, text: str, line: int, layout: bool) -> None:
        functional = kind in ("name", "qname") and self.text.startswith("(", self.pos)
        self.tokens.append(Token(kind, text, line, layout, functional))

    def _token(self, layout: bool) -> None:
        text, start, line = self.text, self.pos, self.line
        ch = text[start]
        if ch.isdigit():
            self._add("num", self._number(), line, layout)
        elif ch == "_" or ch.isupper():
            self._add("var", self._word(), line, layout)
        elif ch.isalpha():
            self._add("name", self._word(), line, layout)
        elif ch in "'\"`":
            body = self._quoted(ch)
            self._add({"'": "qname", '"': "str", "`": "bq"}[ch], body, line, layout)
        elif ch in PUNCT:
            self.pos += 1
            kind = "punct" if ch != "(" or layout else "open_ct"
            self.tokens.append(Token(kind, ch, line, layout))
        elif ch in SOLO:
            self.pos += 1
            self._add("name", ch, line, layout)
        elif ch in SYMBOL_CHARS:
            self._symbol(line, layout)
        else:
            raise ScaspError(line, f"unexpected character {ch!r}")

    def _word(self) -> str:
        start = self.pos
        self.pos = WORD.match(self.text, start).end()
        return self.text[start : self.pos]

    def _symbol(self, line: int, layout: bool) -> None:
        start = self.pos
        while self.pos < len(self.text) and self.text[self.pos] in SYMBOL_CHARS:
            self.pos += 1
        word = self.text[start : self.pos]
        after = self.text[self.pos : self.pos + 1]
        if word == "." and (after == "" or after.isspace() or after == "%"):
            self.tokens.append(Token("end", ".", line, layout))
            return
        self._add("name", word, line, layout)

    def _number(self) -> str:
        text, start = self.text, self.pos
        if text.startswith("0'", start):
            return self._char_code(start)
        if text[start : start + 2] in ("0x", "0o", "0b"):
            self.pos += 2
            self._word()
            return text[start : self.pos]
        self._digits()
        if self._peek(0) == "." and self._peek(1).isdigit():
            self.pos += 1
            self._digits()
            if self._peek(0) in "eE" and (
                self._peek(1).isdigit() or (self._peek(1) in "+-" and self._peek(2).isdigit())
            ):
                self.pos += 2
                self._digits()
        return text[start : self.pos]

    def _char_code(self, start: int) -> str:
        self.pos += 2
        if self._peek(0) == "\\":
            self.pos += 1
        self.pos += 1
        return self.text[start : self.pos]

    def _peek(self, k: int) -> str:
        return self.text[self.pos + k : self.pos + k + 1]

    def _digits(self) -> None:
        while self._peek(0).isdigit() or (self._peek(0) == "_" and self._peek(1).isdigit()):
            self.pos += 1

    def _quoted(self, quote: str) -> str:
        out, line = [], self.line
        plain = _PLAIN[quote]
        self.pos += 1
        while True:
            if self.pos >= len(self.text):
                raise ScaspError(line, f"a {quote} quoted text is never closed")
            if run := plain.match(self.text, self.pos):
                out.append(run.group())
                self.pos = run.end()
                continue
            ch = self.text[self.pos]
            if ch == quote:
                if self._peek(1) == quote:
                    out.append(quote)
                    self.pos += 2
                    continue
                self.pos += 1
                return "".join(out)
            if ch == "\\":
                out.append(self._escape())
                continue
            raise ScaspError(self.line, "a quoted text runs over a line end")

    def _escape(self) -> str:
        nxt = self._peek(1)
        if nxt == "\n":
            self.pos += 2
            self.line += 1
            return ""
        if nxt in _ESCAPES:
            self.pos += 2
            return _ESCAPES[nxt]
        if nxt == "x" or nxt.isdigit():
            return self._numeric_escape(nxt)
        if nxt in "uU":
            width = 4 if nxt == "u" else 8
            digits = self.text[self.pos + 2 : self.pos + 2 + width]
            if len(digits) != width or any(c not in "0123456789abcdefABCDEF" for c in digits):
                raise ScaspError(self.line, f"\\{nxt} needs {width} hexadecimal digits")
            self.pos += 2 + width
            return chr(int(digits, 16))
        raise ScaspError(self.line, f"unknown escape \\{nxt} in a quoted text")

    def _numeric_escape(self, nxt: str) -> str:
        base, start = (16, self.pos + 2) if nxt == "x" else (8, self.pos + 1)
        end = self.text.find("\\", start)
        digits = self.text[start:end] if end > start else ""
        try:
            code = int(digits, base)
        except ValueError:
            raise ScaspError(self.line, "a numeric escape must end with \\") from None
        self.pos = end + 1
        return chr(code)


def lex(text: str) -> tuple[list[Token], list[tuple[int, str]]]:
    """The tokens of a program, and its `%` comments as (line, text after the `%`)."""
    return _Lexer(text).run()


# Terms from tokens: operator precedence parsing, as ISO Prolog describes it.


def _can_start_term(token: Token) -> bool:
    if token.kind == "end":
        return False
    if token.kind == "punct":
        return token.text in "([{"
    if token.kind == "name":
        return not (token.text in INFIX and token.text not in PREFIX) and token.text not in ",|"
    return True


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens, self.i = tokens, 0

    def peek(self) -> Token:
        return self.tokens[self.i] if self.i < len(self.tokens) else self._eof()

    def _eof(self) -> Token:
        line = self.tokens[-1].line if self.tokens else 1
        return Token("eof", "", line, True)

    def take(self) -> Token:
        token = self.peek()
        self.i += 1
        return token

    def expect(self, text: str) -> Token:
        token = self.take()
        if token.text != text or token.kind in ("qname", "str", "bq"):
            found = token.text or "the end of the text"
            raise ScaspError(token.line, f"expected {text!r}, found {found!r}")
        return token

    def clause(self) -> Term:
        term, _ = self.parse(1200)
        token = self.take()
        if token.kind != "end":
            found = token.text or "the end of the text"
            raise ScaspError(
                token.line, f"expected an operator or the end of a clause, found {found!r}"
            )
        return term

    def parse(self, max_prec: int) -> tuple[Term, int]:
        left, prec = self._primary(max_prec)
        return self._infix(left, prec, max_prec)

    def _infix(self, left: Term, left_prec: int, max_prec: int) -> tuple[Term, int]:
        while True:
            token = self.peek()
            if token.kind != "name" or token.text not in INFIX:
                return left, left_prec
            pri, kind = INFIX[token.text]
            left_max = pri if kind == "yfx" else pri - 1
            if pri > max_prec or left_prec > left_max:
                return left, left_prec
            self.take()
            right, _ = self.parse(pri if kind == "xfy" else pri - 1)
            name = "|" if token.text == "|" else token.text
            left, left_prec = Compound(name, (left, right), left.line), pri

    def _primary(self, max_prec: int) -> tuple[Term, int]:
        token = self.take()
        kind, text, line = token.kind, token.text, token.line
        if kind == "num":
            return Num(text, line), 0
        if kind == "var":
            return Var(text, line), 0
        if kind in ("str", "bq"):
            return Str(text, line), 0
        if kind in ("punct", "open_ct"):
            return self._bracket(token)
        if kind in ("name", "qname"):
            return self._name(token, max_prec)
        found = text or "the end of the text"
        raise ScaspError(line, f"expected a term, found {found!r}")

    def _bracket(self, token: Token) -> tuple[Term, int]:
        if token.text == "(":
            inner, _ = self.parse(1200)
            self.expect(")")
            return inner, 0
        if token.text == "[":
            return self._list(token.line), 0
        if token.text == "{":
            if self.peek().text == "}" and self.peek().kind == "punct":
                self.take()
                return Atom("{}", token.line), 0
            inner, _ = self.parse(1200)
            self.expect("}")
            return Compound("{}", (inner,), token.line), 0
        raise ScaspError(token.line, f"unexpected {token.text!r}")

    def _list(self, line: int) -> Term:
        if self.peek().text == "]" and self.peek().kind == "punct":
            self.take()
            return Atom("[]", line)
        items = [self.parse(999)[0]]
        while self.peek().text == "," and self.peek().kind == "name":
            self.take()
            items.append(self.parse(999)[0])
        tail: Term = Atom("[]", line)
        if self.peek().text == "|" and self.peek().kind == "name":
            self.take()
            tail = self.parse(999)[0]
        self.expect("]")
        for item in reversed(items):
            tail = Compound("[|]", (item, tail), line)
        return tail

    def _name(self, token: Token, max_prec: int) -> tuple[Term, int]:
        text, line = token.text, token.line
        if token.functional and self.peek().kind == "open_ct":
            self.take()
            args = [self.parse(999)[0]]
            while self.peek().text == "," and self.peek().kind == "name":
                self.take()
                args.append(self.parse(999)[0])
            self.expect(")")
            return Compound(text, tuple(args), line), 0
        nxt = self.peek()
        if text == "-" and token.kind == "name" and nxt.kind == "num" and not nxt.layout_before:
            self.take()
            return Num("-" + nxt.text, line), 0
        infix_next = nxt.kind == "name" and nxt.text in INFIX and not _prefix_operand(nxt)
        if token.kind == "name" and text in PREFIX and _can_start_term(nxt) and not infix_next:
            return self._prefix(token, max_prec)
        prec = max(PREFIX.get(text, (0,))[0], INFIX.get(text, (0,))[0])
        return Atom(text, line), (prec if token.kind == "name" and prec <= max_prec else 0)

    def _prefix(self, token: Token, max_prec: int) -> tuple[Term, int]:
        pri, kind = PREFIX[token.text]
        if pri > max_prec:
            pri = 999
        operand, _ = self.parse(pri if kind == "fy" else pri - 1)
        return Compound(token.text, (operand,), token.line), pri


def _prefix_operand(token: Token) -> bool:
    """Whether an operator name after a prefix operator starts its operand: `- - a`."""
    return token.text in PREFIX


def parse(text: str) -> list[Clause]:
    """Every clause and directive in a program, in order."""
    tokens, comments = lex(text)
    parser = _Parser(tokens)
    clauses: list[Clause] = []
    previous_end, c = 0, 0
    while parser.i < len(tokens):
        start = parser.peek().line
        before = []
        while c < len(comments) and comments[c][0] <= start:
            if comments[c][0] > previous_end or not clauses:
                before.append(comments[c][1])
            c += 1
        term = parser.clause()
        previous_end = tokens[parser.i - 1].line
        clauses.append(Clause(term, start, tuple(before)))
    return clauses


# Printing terms back, for messages and for comparing programs.


def show(term: Term) -> str:
    """A term as canonical text: quoted where needed, operators written as functions."""
    if isinstance(term, Atom):
        return show_atom(term.name)
    if isinstance(term, Var):
        return term.name
    if isinstance(term, Num):
        return term.text
    if isinstance(term, Str):
        return '"' + term.text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    args = ", ".join(show(a) for a in term.args)
    return f"{show_atom(term.name)}({args})"


def show_atom(name: str) -> str:
    if name and name[0].isalpha() and name[0].islower() and WORD.fullmatch(name):
        return name
    if name in ("[]", "{}", "!", ";", ",", "|") or (name and set(name) <= SYMBOL_CHARS):
        return name
    escaped = name.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")
    return f"'{escaped}'"
