"""An L4 file and the modules it imports, read as one program (DECISIONS D34).

The files are laid end to end in one line space, the file read first, so every line and
offset in a declaration names one place in one file. `Program` turns such a line back
into its file and line, and says which file may use the names of which.
"""

import base64
import hashlib
from bisect import bisect_right
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace

from .l4_syntax import Comment, Decl, Import, L4Error, Parser, Token, lex


@dataclass
class File:
    """One file. `name` is None for the file read, whose text does not say its name."""

    name: str | None
    lines_before: int  # the lines of the files laid before it
    text: str
    tokens: list[Token]
    comments: list[Comment]
    parser: Parser
    decls: list[Decl] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)  # those of its imports that are files

    def __post_init__(self) -> None:
        urls = [t for t in self.tokens if _url_ref(t)]
        self.urls = [(t.extra[4:].strip(), t.line) for t in urls]  # each @ref url, its line
        self.source = self.urls[0][0] if self.urls else _digest(self.text)


class Program:
    def __init__(self, text: str, modules: Mapping[str, str]) -> None:
        self.modules = modules
        self.text = ""
        self.files: list[File] = []
        self.starts: list[int] = []  # each file's lines_before
        self.by_name: dict[str, File] = {}
        try:
            self._read(text)
        except L4Error as exc:
            raise self.placed(exc) from exc
        self.visible = {f.name: self._reached(f) for f in self.files}

    @property
    def decls(self) -> list[Decl]:
        return [d for f in self.files for d in f.decls]

    @property
    def tokens(self) -> list[Token]:
        return [t for f in self.files for t in f.tokens]

    def _read(self, text: str) -> None:
        """The file, then every module it reaches, each once, as it is first imported.
        Imports that go round in a ring are refused, as L4 refuses them."""
        path = [self._add(None, text)]
        while path:
            file, imports = path[-1]
            step = next(imports, None)
            if step is None:
                path.pop()
                continue
            file.imports.append(step.module)
            names = [f.name for f, _ in path]
            if step.module in names:
                ring = [*names[names.index(step.module) :], step.module]
                arrows = " -> ".join(f"`{n}`" for n in ring)
                raise L4Error(step.line, f"these files import each other in a ring: {arrows}")
            if step.module not in self.by_name:
                path.append(self._add(step.module, self.modules[step.module]))

    def _add(self, name: str | None, text: str) -> tuple[File, Iterator[Import]]:
        """Lay a file after the others and parse it: the file, and its imports to follow."""
        lines, chars = self.text.count("\n"), len(self.text)
        self.text += text + "\n"
        tokens, comments = lex(text)
        tokens = [
            replace(t, line=t.line + lines, start=t.start + chars, end=t.end + chars)
            for t in tokens
        ]
        comments = [replace(c, line=c.line + lines) for c in comments]
        file = File(name, lines, text, tokens, comments, Parser(tokens, self.modules))
        self.files.append(file)
        self.starts.append(lines)
        if name is not None:
            self.by_name[name] = file
        file.decls = file.parser.declarations()
        return file, (d for d in file.decls if isinstance(d, Import) and d.module in self.modules)

    def _reached(self, file: File) -> set[str | None]:
        """The file and all it imports, directly or not: L4 lets it use the names of each."""
        seen, todo = {file.name}, list(file.imports)
        while todo:
            name = todo.pop()
            if name not in seen:
                seen.add(name)
                todo += self.by_name[name].imports
        return seen

    def file_at(self, line: int) -> File:
        return self.files[bisect_right(self.starts, line - 1) - 1]

    def where(self, line: int) -> str:
        file = self.file_at(line)
        place = f"line {line - file.lines_before}"
        return place if file.name is None else f"{place} of module `{file.name}`"

    def sees(self, line: int, other: int) -> bool:
        """Whether the file at `line` may use a name that `other` declares."""
        return self.file_at(other).name in self.visible[self.file_at(line).name]

    def placed(self, exc: L4Error) -> L4Error:
        """The refusal, with its line in its own file."""
        file = self.file_at(exc.line)
        return L4Error(exc.line - file.lines_before, exc.message, file.name)


def imports(text: str) -> list[str]:
    """The modules an L4 text imports, whatever else the text holds. A module that is not
    given is refused by the reader, not here."""
    tokens, _ = lex(text)
    pairs = zip(tokens, tokens[1:], strict=False)
    found = [
        after.text
        for token, after in pairs
        if (token.kind, token.text, token.col) == ("keyword", "IMPORT", 1) and after.kind == "name"
    ]
    return list(dict.fromkeys(found))


def _url_ref(token: Token) -> bool:
    return token.kind == "annotation" and token.text == "@ref" and token.extra.startswith("url ")


def _digest(text: str) -> str:
    """A named-information URI (RFC 6920) for the text, when nothing names its source."""
    raw = hashlib.sha256(text.encode("utf-8")).digest()
    return "ni:///sha-256;" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
