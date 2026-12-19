"""The part of Catala's surface syntax that panformal's Catala reader reads (DECISIONS D16).

`split` cuts a literate Catala file (English dialect) into code blocks, each with the
heading and law text above it, as Catala's own lexer does. `parse` reads the blocks into
declarations and scope items. It knows a subset of Catala 1.3: enumerations, structures
and scope declarations; definitions and rules with labels, exceptions and conditions;
and the expressions conditions are built from. Anything else stops with a CatalaError
that names its line. The grammar follows Catala 1.3.2's `compiler/surface/parser.mly`
and `lexer.cppo.ml`, including their operator priorities.
"""

import re
from dataclasses import dataclass, field

_FENCE = re.compile(r"[ \t]*```catala(-metadata)?[ \t]*")
_RAW = re.compile(r"[ \t]*```[\w-]*")
_END = re.compile(r"[ \t]*```[ \t]*")
_HEADING = re.compile(r"(#+)[ \t]*(.*?)[ \t]*")

_TOKEN = re.compile(
    r"""
     (?P<ws>\s+)
    |(?P<doc>\#\#[^\n]*)
    |(?P<attr>\#\[)
    |(?P<comment>\#[^\n]*)
    |(?P<string>"(?:[^"\\\n]|\\.)*")
    |(?P<date>\|\d{4}-\d{2}-\d{2}\|)
    |(?P<money>\$[ \t]*\d[\d,]*(?:\.\d+)?)
    |(?P<number>\d+(?:\.\d+)?)
    |(?P<word>[a-z_][A-Za-z0-9_']*)
    |(?P<upper>[A-Z][A-Za-z0-9_']*)
    |(?P<op>--|\+\+|(?:>=|<=|<|>|\+|-|\*|/)(?:[$!@^]|\.(?=\s))?|!=|[=%()\[\]{};:.,])
    """,
    re.X,
)

COMPARISONS = frozenset({"=", "!=", "<", "<=", ">", ">="})
LOGIC = frozenset({"and", "or", "xor"})
# Words that begin a construct the reader refuses, and what to call it.
_REFUSED_WORDS = {
    "let": "a `let` expression",
    "exists": "an `exists` test over a list",
    "for": "a `for all` test over a list",
    "map": "a `map each` over a list",
    "list": "a list comprehension",
    "sum": "a `sum` over a list",
    "maximum": "a `maximum` of a list",
    "minimum": "a `minimum` of a list",
    "combine": "a `combine` over a list",
    "sort": "a `sort` of a list",
    "output": "a direct scope call (`output of`)",
    "impossible": "`impossible`",
    "round": "rounding",
    "decimal": "a conversion",
    "money": "a conversion",
    "integer": "a conversion",
}


class CatalaError(ValueError):
    """Catala the reader cannot read, with the line it is on."""

    def __init__(self, line: int, message: str) -> None:
        self.line = line
        super().__init__(f"line {line}: {message}")


@dataclass(frozen=True)
class Token:
    kind: str  # word, upper, number, money, date, string, op, doc, attr, end
    text: str
    line: int
    start: int  # offset in the block's code
    end: int


@dataclass
class Block:
    """One code block, with the heading and law text above it."""

    line: int  # the line of the fence that opens it
    code: str
    heading: str | None
    law: str
    comments: list[tuple[int, str]] = field(default_factory=list)
    outer: tuple[str, ...] = ()  # the headings above `heading`, outermost first

    def words(self, node: "Node") -> str:
        """The code a node spans, whitespace runs made one space."""
        return " ".join(self.code[node.start : node.end].split())


@dataclass
class Literate:
    blocks: list[Block]
    title: str | None  # the first level-one heading, if it comes before any code
    first_law: str | None  # the first line of law text, if it comes before any code


@dataclass(frozen=True)
class Node:
    """An expression. `kind` is one of var, ctor, lit, not, minus, bin, call, list,
    paren, dot, test, if, match; `text` is the name, operator or literal."""

    kind: str
    text: str
    line: int
    start: int
    end: int
    args: tuple["Node", ...] = ()
    extra: str = ""  # a literal's kind; an enumeration's name; a match arm's constructor


@dataclass
class VarDecl:
    name: str
    io: str  # input, output, internal, context, input output, context output
    type: str
    line: int
    docs: list[str]
    doc_line: int = 0  # the line of the first docstring, if any


@dataclass
class ScopeDecl:
    name: str
    line: int
    test: bool
    vars: dict[str, VarDecl] = field(default_factory=dict)


@dataclass
class Enum:
    name: str
    line: int
    ctors: list[tuple[str, bool, int]]  # name, whether it has content, line
    block: Block


@dataclass
class Function:
    name: str
    line: int
    tokens: tuple[str, ...]  # its code, token by token, for comparing with a known one
    body: Node
    block: Block


@dataclass
class Definition:
    var: str
    line: int
    label: str | None
    exception: str | None  # None: not an exception; "": an exception to the unlabelled ones
    condition: Node | None
    value: Node
    block: Block


@dataclass
class Program:
    literate: Literate
    enums: dict[str, Enum] = field(default_factory=dict)
    structures: set[str] = field(default_factory=set)
    functions: dict[str, Function] = field(default_factory=dict)
    scopes: dict[str, ScopeDecl] = field(default_factory=dict)
    definitions: list[tuple[str, Definition]] = field(default_factory=list)  # (scope, def)
    errors: list[CatalaError] = field(default_factory=list)  # one per block that failed
    # Docstrings and attributes on items the model has no place for: (line, kind, text).
    unread: list[tuple[int, str, str]] = field(default_factory=list)


# The literate file.


def split(text: str) -> Literate:
    """Code blocks with their headings and law text, as Catala's law-mode lexer sees them."""
    blocks: list[Block] = []
    heading, law, title, first_law = None, [], None, None
    stack: list[tuple[int, str]] = []  # (level, heading) of the headings in force
    lines = text.split("\n")
    n = 0
    while n < len(lines):
        line = lines[n]
        if _FENCE.fullmatch(line):
            end = _close(lines, n)
            outer = tuple(h for _, h in stack[:-1])
            code = "\n".join(lines[n + 1 : end])
            blocks.append(Block(n + 1, code, heading, _law(law), outer=outer))
            law, n = [], end + 1
            continue
        if _RAW.match(line):
            end = _close(lines, n)
            law += lines[n : end + 1]
            n = end + 1
            continue
        if line.startswith(">"):
            raise CatalaError(
                n + 1, "a `>` directive (a module or an include) is outside the subset"
            )
        found = _HEADING.fullmatch(line)
        if found:
            heading, law = found.group(2), []
            level = len(found.group(1))
            stack = [*(item for item in stack if item[0] < level), (level, heading)]
            if title is None and not blocks and len(found.group(1)) == 1:
                title = heading
        else:
            law.append(line)
            if first_law is None and not blocks and line.strip():
                first_law = line.strip()
        n += 1
    return Literate(blocks, title, first_law)


def _close(lines: list[str], start: int) -> int:
    for n in range(start + 1, len(lines)):
        if _END.fullmatch(lines[n]):
            return n
    raise CatalaError(start + 1, "a code block that is never closed")


def _law(lines: list[str]) -> str:
    return "\n".join(lines).strip("\n")


# Lexing one block.


def lex(block: Block) -> list[Token]:
    """The block's tokens. Comments go to `block.comments`, with their lines."""
    tokens: list[Token] = []
    code, pos, line = block.code, 0, block.line + 1
    while pos < len(code):
        found = _TOKEN.match(code, pos)
        if not found:
            raise CatalaError(line, f"cannot read {code[pos]!r} here")
        kind, text, end = found.lastgroup or "", found.group(), found.end()
        if kind == "attr":
            end = _attribute_end(code, pos, line)
            tokens.append(Token("attr", code[pos + 2 : end - 1].strip(), line, pos, end))
        elif kind == "comment":
            block.comments.append((line, text[1:].removeprefix(" ")))
        elif kind == "doc":
            tokens.append(Token("doc", text[2:].removeprefix(" "), line, pos, end))
        elif kind != "ws":
            tokens.append(Token(kind, text, line, pos, end))
        line += code.count("\n", pos, end)
        pos = end
    return [*tokens, Token("end", "", line, len(code), len(code))]


def _attribute_end(code: str, start: int, line: int) -> int:
    """The offset just after the `]` that closes the attribute opened at `start`."""
    depth, pos, quoted = 0, start + 1, False
    while pos < len(code):
        ch = code[pos]
        if quoted:
            quoted = ch != '"' or code[pos - 1] == "\\"
        elif ch == '"':
            quoted = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return pos + 1
        pos += 1
    raise CatalaError(line, "an attribute that is never closed")


# Parsing.


def parse(text: str) -> Program:
    literate = split(text)
    program = Program(literate)
    for block in literate.blocks:
        try:
            _Parser(lex(block), block, program).items()
        except CatalaError as error:
            program.errors.append(error)
    return program


class _Parser:
    def __init__(self, tokens: list[Token], block: Block, program: Program) -> None:
        self.tokens = tokens
        self.pos = 0
        self.block = block
        self.program = program

    # Token helpers.

    @property
    def tok(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, k: int = 1) -> Token:
        return self.tokens[min(self.pos + k, len(self.tokens) - 1)]

    def at(self, *texts: str) -> bool:
        return self.tok.kind in ("word", "op", "upper") and self.tok.text in texts

    def take(self) -> Token:
        tok = self.tok
        self.pos += 1
        return tok

    def expect(self, text: str) -> Token:
        if not self.at(text):
            raise self.refuse(f"expected `{text}`")
        return self.take()

    def name(self, kind: str = "word") -> Token:
        if self.tok.kind != kind:
            raise self.refuse("expected a name")
        return self.take()

    def refuse(self, why: str = "") -> CatalaError:
        found = f"`{self.tok.text}`" if self.tok.kind != "end" else "the end of the block"
        detail = f" ({why})" if why else ""
        return CatalaError(self.tok.line, f"{found} is outside the subset the reader reads{detail}")

    def leading(self) -> tuple[list[Token], list[Token]]:
        """Docstrings and attributes before an item."""
        docs: list[Token] = []
        attrs: list[Token] = []
        while self.tok.kind in ("doc", "attr"):
            (docs if self.tok.kind == "doc" else attrs).append(self.take())
        return docs, attrs

    def unread(self, *groups: list[Token]) -> None:
        """Note docstrings or attributes on an item the model has no place for."""
        for group in groups:
            if group:
                kind = "docstring" if group[0].kind == "doc" else "attribute"
                text = "\n".join(t.text for t in group)
                self.program.unread.append((group[0].line, kind, text))

    def member(self, *words: str) -> bool:
        """Whether a member of a declaration, starting with one of `words`, comes next.
        Its docstrings and attributes are noted as unread; if no member comes, they are
        left for the item that follows."""
        start = self.pos
        docs, attrs = self.leading()
        if self.at(*words):
            self.unread(docs, attrs)
            return True
        self.pos = start
        return False

    # Items.

    def items(self) -> None:
        while self.tok.kind != "end":
            docs, attrs = self.leading()
            if self.at("declaration"):
                self.take()
                self.declaration(docs, attrs)
            elif self.at("scope"):
                self.unread(docs, attrs)
                self.take()
                self.scope_use()
            elif self.tok.kind != "end":
                raise self.refuse()
            else:
                self.unread(docs, attrs)

    def declaration(self, docs: list[Token], attrs: list[Token]) -> None:
        if self.at("scope"):
            self.unread(docs, [a for a in attrs if a.text != "test"])
            self.take()
            self.scope_declaration(any(a.text == "test" for a in attrs))
            return
        self.unread(docs, attrs)
        if self.at("enumeration"):
            self.take()
            self.enumeration()
        elif self.at("structure"):
            self.take()
            self.structure()
        elif self.tok.kind == "word":
            self.function()
        else:
            raise self.refuse()

    def enumeration(self) -> None:
        name = self.name("upper")
        self.expect(":")
        ctors = []
        while self.member("--"):
            self.take()
            ctor = self.name("upper")
            content = self.at("content")
            if content:
                self.take()
                self.type()
            ctors.append((ctor.text, content, ctor.line))
        self.program.enums[name.text] = Enum(name.text, name.line, ctors, self.block)

    def structure(self) -> None:
        name = self.name("upper")
        self.expect(":")
        while self.member("data"):
            self.take()
            self.name()
            if self.at("condition"):
                self.take()
            else:
                self.expect("content")
                self.type()
        self.program.structures.add(name.text)

    def scope_declaration(self, test: bool) -> None:
        name = self.name("upper")
        self.expect(":")
        scope = ScopeDecl(name.text, name.line, test)
        while True:
            start = self.pos
            docs, attrs = self.leading()
            if not self.at("input", "output", "internal", "context"):
                sub = self.tok.kind == "word" and self.tok.text != "declaration"
                if sub and self.peek().text == "scope":
                    raise self.refuse("a sub-scope")
                self.pos = start  # they belong to the item that follows
                break
            self.unread(attrs)
            var = self.scope_variable([t.text for t in docs], docs[0].line if docs else 0)
            scope.vars[var.name] = var
        self.program.scopes[name.text] = scope

    def scope_variable(self, docs: list[str], doc_line: int) -> VarDecl:
        io = [self.take().text]
        if self.at("output") and io[0] != "output":
            io.append(self.take().text)
        name = self.name()
        if self.at("condition"):
            self.take()
            kind = "condition"
        elif self.at("scope"):
            raise self.refuse("a sub-scope")
        else:
            self.expect("content")
            kind = self.type()
        if self.at("depends"):
            raise self.refuse("a variable that is a function")
        if self.at("state"):
            raise self.refuse("a variable with states")
        return VarDecl(name.text, " ".join(io), kind, name.line, docs, doc_line)

    def type(self) -> str:
        if self.at("list", "optional"):
            outer = self.take().text
            self.expect("of")
            return f"{outer} of {self.type()}"
        if self.at("("):
            raise self.refuse("a tuple type")
        if self.tok.kind == "upper":
            name = self.take().text
            while self.at("."):
                self.take()
                name += "." + self.name("upper").text
            return name
        return self.name().text

    def function(self) -> None:
        start = self.pos
        name = self.name()
        if self.at("condition"):
            self.take()
        else:
            self.expect("content")
            self.type()
        if self.at("depends"):
            self.take()
            self.expect("on")
            self.parameters()
        self.expect("equals")
        if name.text == "one_of":
            while self.tok.kind != "end" and not self.at("declaration", "scope"):
                self.take()
            body = Node("var", "one_of", name.line, name.start, name.end)
        else:
            body = self.expression()
        texts = tuple(t.text for t in self.tokens[start : self.pos])
        self.program.functions[name.text] = Function(name.text, name.line, texts, body, self.block)

    def parameters(self) -> None:
        while True:
            self.name()
            self.expect("content")
            self.type()
            if not self.at(","):
                return
            self.take()

    def scope_use(self) -> None:
        scope = self.name("upper").text
        condition = None
        if self.at("under"):
            self.take()
            self.expect("condition")
            condition = self.expression()
        self.expect(":")
        while True:
            start = self.pos
            docs, attrs = self.leading()
            if self.at("assertion"):
                raise self.refuse("an assertion is a check, not a rule")
            if self.at("date"):
                raise self.refuse("date rounding")
            if not self.at("label", "exception", "definition", "rule"):
                self.pos = start  # they belong to the item that follows
                return
            self.unread(docs, attrs)
            item = self.scope_item()
            if condition is not None:
                item.condition = _conjoin(condition, item.condition)
            self.program.definitions.append((scope, item))

    def scope_item(self) -> Definition:
        label = exception = None
        line = self.tok.line
        if self.at("label"):
            self.take()
            label = self.name().text
        if self.at("exception"):
            self.take()
            labelled = self.tok.kind == "word" and not self.at("definition", "rule")
            exception = self.take().text if labelled else ""
        if self.at("rule"):
            self.take()
            var, condition = self.head()
            self.expect("consequence")
            value = self.fulfilled()
        else:
            self.expect("definition")
            var, condition = self.head()
            if condition is not None:
                self.expect("consequence")
            self.expect("equals")
            value = self.expression()
        return Definition(var, line, label, exception, condition, value, self.block)

    def head(self) -> tuple[str, Node | None]:
        var = self.name()
        if self.at("."):
            raise self.refuse("a definition of a sub-scope's variable")
        if self.at("of"):
            raise self.refuse("a definition of a function")
        if self.at("state"):
            raise self.refuse("a definition of a state")
        if not self.at("under"):
            return var.text, None
        self.take()
        self.expect("condition")
        return var.text, self.expression()

    def fulfilled(self) -> Node:
        tok = self.tok
        negated = self.at("not")
        if negated:
            self.take()
        end = self.expect("fulfilled").end
        text = "not fulfilled" if negated else "fulfilled"
        return Node("lit", text, tok.line, tok.start, end, extra="bool")

    # Expressions, by Catala's priorities: and/or/xor, then comparison, then + and -,
    # then * and /, then `of`, `contains` and `with pattern`, then not and unary minus,
    # then `.`.

    def expression(self) -> Node:
        if self.tok.kind == "attr":
            raise self.refuse("an attribute inside an expression")
        if self.at("if"):
            return self.conditional()
        if self.at("match"):
            return self.match()
        return self.logic()

    def logic(self) -> Node:
        left = self.comparison()
        if not self.at(*LOGIC):
            return left
        op = self.take()
        right = self.expression()
        if right.kind == "bin" and right.text in LOGIC and right.text != op.text:
            raise CatalaError(op.line, "`and`, `or` and `xor` mixed without brackets")
        return _node("bin", op.text, left, right)

    def comparison(self) -> Node:
        left = self.additive()
        if not self.at(*COMPARISONS):
            return left
        op = self.take()
        return _node("bin", op.text.rstrip("$!@^."), left, self.additive())

    def additive(self) -> Node:
        left = self.multiplicative()
        while self.tok.kind == "op" and self.tok.text.rstrip("$!@^.") in ("+", "-"):
            op = self.take().text.rstrip("$!@^.")
            left = _node("bin", op, left, self.multiplicative())
        return left

    def multiplicative(self) -> Node:
        left = self.applied()
        while self.tok.kind == "op" and self.tok.text.rstrip("$!@^.") in ("*", "/"):
            op = self.take().text.rstrip("$!@^.")
            left = _node("bin", op, left, self.applied())
        return left

    def applied(self) -> Node:
        node = self.unary()
        while True:
            if self.at("of"):
                self.take()
                args = [self.applied()]
                while self.at(","):
                    self.take()
                    args.append(self.applied())
                node = _node("call", "", node, *args)
            elif self.at("contains"):
                self.take()
                node = _node("bin", "contains", node, self.applied())
            elif self.at("with") and self.peek().text == "pattern" and self.peek(2).kind == "upper":
                node = self.pattern_test(node)
            else:
                return node

    def pattern_test(self, subject: Node) -> Node:
        self.take()
        self.take()
        enum, ctor = self.constructor()
        if self.at("content"):
            raise self.refuse("a pattern that binds a variable")
        return Node("test", ctor.text, subject.line, subject.start, ctor.end, (subject,), enum)

    def constructor(self) -> tuple[str, Token]:
        first = self.name("upper")
        if self.at(".") and self.peek().kind == "upper":
            self.take()
            return first.text, self.take()
        return "", first

    def unary(self) -> Node:
        tok = self.tok
        if self.at("not") or (tok.kind == "op" and tok.text.rstrip("$!@^.") == "-"):
            self.take()
            operand = self.unary()
            kind = "not" if tok.text == "not" else "minus"
            return Node(kind, tok.text, tok.line, tok.start, operand.end, (operand,))
        node = self.primary()
        while self.at(".") and self.peek().kind == "word":
            self.take()
            name = self.take()
            node = Node("dot", name.text, node.line, node.start, name.end, (node,))
        return node

    def primary(self) -> Node:
        tok = self.tok
        if tok.kind in ("number", "money", "date", "string"):
            return self.literal()
        if self.at("true", "false"):
            self.take()
            return Node("lit", tok.text, tok.line, tok.start, tok.end, extra="bool")
        if tok.kind == "upper":
            return self.injection()
        if self.at("(", "["):
            return self.bracketed()
        if tok.kind == "word" and tok.text in _REFUSED_WORDS:
            raise self.refuse(_REFUSED_WORDS[tok.text])
        if tok.kind == "word" and tok.text not in _CLOSERS:
            self.take()
            return Node("var", tok.text, tok.line, tok.start, tok.end)
        raise self.refuse()

    def literal(self) -> Node:
        tok = self.take()
        kind, end = tok.kind, tok.end
        if kind == "number" and self.at("%"):
            kind, end = "percent", self.take().end
        elif kind == "number" and self.at("day", "week", "month", "year"):
            kind, end = "duration", self.take().end
        text = self.block.code[tok.start : end]
        return Node("lit", text, tok.line, tok.start, end, extra=kind)

    def injection(self) -> Node:
        tok = self.tok
        enum, ctor = self.constructor()
        if self.at("{"):
            raise self.refuse("a structure value")
        if not self.at("content"):
            return Node("ctor", ctor.text, tok.line, tok.start, ctor.end, extra=enum)
        self.take()
        arg = self.unary()
        return Node("ctor", ctor.text, tok.line, tok.start, arg.end, (arg,), enum)

    def bracketed(self) -> Node:
        open_ = self.take()
        if open_.text == "(":
            inner = self.expression()
            if self.at(","):
                raise self.refuse("a tuple")
            close = self.expect(")")
            return Node("paren", "", open_.line, open_.start, close.end, (inner,))
        items = []
        while not self.at("]"):
            items.append(self.expression())
            if not self.at(";"):
                break
            self.take()
        close = self.expect("]")
        return Node("list", "", open_.line, open_.start, close.end, tuple(items))

    def conditional(self) -> Node:
        tok = self.take()
        test = self.expression()
        self.expect("then")
        then = self.expression()
        self.expect("else")
        other = self.expression()
        return Node("if", "if", tok.line, tok.start, other.end, (test, then, other))

    def match(self) -> Node:
        tok = self.take()
        subject = self.expression()
        self.expect("with")
        self.expect("pattern")
        arms = [subject]
        while self.at("--"):
            self.take()
            if self.at("anything"):
                arm_tok, enum = self.take(), ""
            else:
                enum, arm_tok = self.constructor()
                if self.at("content"):
                    raise self.refuse("a pattern that binds a variable")
            self.expect(":")
            body = self.expression()
            arm = Node("arm", arm_tok.text, arm_tok.line, arm_tok.start, body.end, (body,), enum)
            arms.append(arm)
        return Node("match", "match", tok.line, tok.start, arms[-1].end, tuple(arms))


# Words that end an expression rather than name a variable.
_CLOSERS = frozenset(
    """then else consequence equals label exception definition rule assertion declaration
    scope with pattern content of contains and or xor not fulfilled under condition""".split()  # noqa: SIM905
)


def _node(kind: str, text: str, *args: Node) -> Node:
    return Node(kind, text, args[0].line, args[0].start, args[-1].end, args)


def _conjoin(first: Node, second: Node | None) -> Node:
    """A scope-wide condition and an item's own: both must hold."""
    if second is None:
        return first
    return Node("bin", "and", second.line, second.start, second.end, (first, second))
