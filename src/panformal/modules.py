"""The files an input imports, found and read before a reader needs them (DECISIONS D34).

A reader never opens a file. A host gathers the modules with `load_modules` and passes
them on, so what a reading was made from is known, and is part of its cache key.
"""

from collections.abc import Callable
from pathlib import Path

from . import formats

Load = Callable[[str], str | None]


def load_modules(text: str, from_: str, where: str | Path | Load) -> dict[str, str]:
    """The modules `text` imports, directly or not, each name with its text.

    `where` is the folder that holds them, or a function that gives a module's text by
    name and None for one it has not. A module that is not found is left out: the reader
    then refuses the import, naming it. A format without modules gives none.
    """
    fmt = formats.get(from_)
    if fmt.modules is None:
        return {}
    load = where if callable(where) else _folder(Path(where), fmt.extensions[0])
    found: dict[str, str] = {}
    asked: set[str] = set()
    todo = [text]
    while todo:
        for name in fmt.modules.imports(todo.pop()):
            if name in asked:
                continue
            asked.add(name)
            module = load(name)
            if module is not None:
                found[name] = module
                todo.append(module)
    return found


def _folder(folder: Path, extension: str) -> Load:
    """Modules as files of one folder. A name that would lead out of it finds nothing."""

    def load(name: str) -> str | None:
        path = folder / f"{name}{extension}"
        if not name.isprintable() or path.name != f"{name}{extension}" or not path.is_file():
            return None
        try:
            return path.read_text("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"the module {path} is not UTF-8 text: {exc}") from exc

    return load
