"""Questions worth asking about a reading that is valid (DECISIONS D36).

`validate` says whether a document is one. `lint` looks for places where a reading that
is one may still not say what its author meant, most of all a legal question entered as a
plain fact. It cannot know, so each finding is a warning: a question for the author, who
may be right as things stand.
"""

import re
from collections.abc import Iterator

from .model import Issue, canonical

# Words that leave the answer to somebody's evaluation. Each is a common standard in
# English-language statutes; a fact that uses one is often a judgement.
_STANDARDS = re.compile(
    r"\b(un)?(reasonabl[ey]|appropriate(ly)?|adequate(ly)?|undue|unduly|proportionate(ly)?"
    r"|disproportionate(ly)?|likely|fair(ly)?|sufficient(ly)?|significant(ly)?"
    r"|substantial(ly)?|excessive(ly)?|material(ly)?|good faith|honest(ly)?)\b",
    re.I,
)
# Words that say what the law makes of something: a conclusion, which some rule reaches.
_CONCLUSIONS = re.compile(
    r"\b(is|are|was|were|be|been) (not )?(liable|entitled|obliged|required to|permitted"
    r"|prohibited|exempt|(un)?lawful|illegal|valid|void|voidable|in breach|guilty)\b"
    r"|\b(has|have|had) (a|the|no) (legal )?(right|duty|obligation) to\b"
    r"|\b(un)?lawfully\b",
    re.I,
)


def lint(doc: dict) -> list[Issue]:
    """The questions, in document order. The document must be valid; see `validate`."""
    doc = canonical(doc)
    language = doc["primary_source"].get("language") or "en"
    english = language.split("-")[0].lower() == "en"
    atoms = list(_atoms(doc))
    issues = _same_words(atoms) + _established(doc, atoms) + _required(doc)
    if english:
        issues += _worded(atoms)
    order = {where: n for n, (where, _) in enumerate(_nodes(doc))}
    return sorted(issues, key=lambda i: order[i.where])


def _bodies(doc: dict) -> Iterator[tuple[str, dict]]:
    """Each statement, then each of its readings, with its place."""
    for n, statement in enumerate(doc["statements"]):
        yield f"statements[{n}]", statement
        for k, reading in enumerate(statement.get("alternatives", [])):
            yield f"statements[{n}].alternatives[{k}].statement", reading["statement"]


def _nodes(doc: dict) -> Iterator[tuple[str, dict]]:
    """Each node of every formula, with its place, a parent before its children."""
    for place, body in _bodies(doc):
        for part in ("scope", "if", "requirements"):
            if body.get(part):
                yield from _walk(f"{place}.{part}", body[part])


def _atoms(doc: dict) -> Iterator[tuple[str, dict]]:
    return ((where, node) for where, node in _nodes(doc) if node["op"] == "atom")


def _walk(place: str, node: dict) -> Iterator[tuple[str, dict]]:
    todo = [(place, node)]
    while todo:
        where, current = todo.pop()
        yield where, current
        if current["op"] != "atom":
            children = enumerate(current["formulas"])
            todo += reversed([(f"{where}.formulas[{i}]", c) for i, c in children])


def _plain(text: str) -> str:
    """Words alone: case, spacing and punctuation do not make a different question."""
    return " ".join(re.findall(r"\w+", text.casefold()))


def _warn(where: str, message: str) -> Issue:
    return Issue("warning", where, message)


def _worded(atoms: list[tuple[str, dict]]) -> list[Issue]:
    """Facts whose words ask for an evaluation or state a legal conclusion."""
    issues = []
    for where, atom in atoms:
        if atom["kind"] == "holds":
            continue
        text = atom["rel"]
        if found := _CONCLUSIONS.search(text):
            message = (
                f"{text!r} says {found.group()!r}, which is a legal conclusion. If a rule decides "
                "it, name that rule with a `holds` condition"
            )
            issues.append(_warn(where, message))
        elif atom["kind"] == "fact" and (found := _STANDARDS.search(text)):
            message = (
                f"the fact {text!r} turns on {found.group()!r}. If somebody must weigh that, it "
                "is a `judgement`"
            )
            issues.append(_warn(where, message))
    return issues


def _same_words(atoms: list[tuple[str, dict]]) -> list[Issue]:
    """Inputs that differ only in kind or in spelling: two inputs, so answering one leaves
    the other unknown."""
    first: dict[str, tuple[str, dict]] = {}
    issues, said = [], set()
    for where, atom in atoms:
        if atom["kind"] == "holds":
            continue
        place, seen = first.setdefault(_plain(atom["rel"]), (where, atom))
        this = (atom["kind"], atom["rel"])
        if this == (seen["kind"], seen["rel"]) or this in said:
            continue
        said.add(this)
        differ = "kind" if atom["rel"] == seen["rel"] else "spelling"
        message = (
            f"the {atom['kind']} {atom['rel']!r} and the {seen['kind']} {seen['rel']!r} at "
            f"{place} differ only in {differ}, so they are two inputs"
        )
        issues.append(_warn(where, message))
    return issues


def _established(doc: dict, atoms: list[tuple[str, dict]]) -> list[Issue]:
    """Inputs that ask what a statement of the reading establishes."""
    made = {}
    for statement in doc["statements"]:
        for body in [statement, *(a["statement"] for a in statement.get("alternatives", []))]:
            if body.get("modality") is None and body.get("action"):
                made.setdefault(_plain(body["action"]["text"]), statement["key"])
    issues = []
    for where, atom in atoms:
        key = made.get(_plain(atom["rel"]))
        if atom["kind"] != "holds" and key is not None:
            message = (
                f"the {atom['kind']} {atom['rel']!r} is what {key} establishes. A `holds` "
                f"condition with target {key} would say that {key} decides it"
            )
            issues.append(_warn(where, message))
    return issues


def _required(doc: dict) -> list[Issue]:
    """Requirements on a statement that nobody has to perform. They are part of the test
    for what it establishes, or a duty of their own, and the targets differ on which."""
    message = (
        "a constitutive statement has requirements, and targets differ on whether it holds "
        "when they are not met. If it does not, they are conditions: move them to `if`. If it "
        "does, they are a duty: give it a statement of its own"
    )
    return [
        _warn(f"{place}.requirements", message)
        for place, body in _bodies(doc)
        if body.get("requirements") and "alternatives" not in body and body["modality"] is None
    ]
