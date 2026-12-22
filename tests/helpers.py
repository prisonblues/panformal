"""Shared helpers for the tests: loading fixtures and comparing against expected files."""

import json
import re
from functools import cache
from pathlib import Path

from conftest import FIXTURES

from panformal import read


def load_reading(name: str) -> dict:
    """A fixture's reading: its canonical file, a panformal profile document.

    Reading it checks it against the profile, so each fixture is read once per test
    session and each caller gets its own copy.
    """
    return json.loads(_reading(name))


@cache
def _reading(name: str) -> str:
    return json.dumps(read((FIXTURES / name / "reading.lrml").read_text("utf-8"), "legalruleml"))


def parse_source(name: str) -> tuple[dict[str, str], str]:
    """Return the '- Key: value' header fields and the text after '## Text'."""
    content = (FIXTURES / name / "source.md").read_text("utf-8")
    head, _, text = content.partition("\n## Text\n")
    fields = dict(re.findall(r"^- ([A-Za-z]+): (.+)$", head, re.M))
    return fields, text


def normalise(text: str) -> str:
    """Collapse whitespace, including the no-break spaces in the Official Journal."""
    return re.sub(r"\s+", " ", text).strip()


def check_expected(path: Path, actual: str, update: bool) -> None:
    if update:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, "utf-8")
        return
    assert path.exists(), f"{path} is missing; run pytest --update-fixtures and review it"
    assert actual == path.read_text("utf-8"), f"{path} differs; run --update-fixtures to review"


def provisions(name: str) -> dict[str, str]:
    """Each '### <provision>' section of source.md's text, without its blank edges."""
    _, text = parse_source(name)
    text = text.split("\n## ", 1)[0]  # stop at a later section such as '## Notes'
    parts = re.split(r"^### (.+)$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1].strip("\n") for i in range(1, len(parts), 2)}


def provision_text(name: str, ref_id: str | None) -> str:
    """The source.md text a citation points into, whitespace collapsed.

    A citation may name a heading exactly, a point inside one ("Article 34(3)(a)"
    under "### Article 34(3)"), a heading with words after it ("Article 46" under
    "### Article 46, introductory words"), or a provision of another act ("Article
    4(4)" under "### Regulation (EU) 2016/679, Article 4(4)"). Every heading that
    matches counts; with none, the whole text does.
    """
    sections = provisions(name)
    found = [text for heading, text in sections.items() if _cites(heading, ref_id or "")]
    if not found:
        found = [parse_source(name)[1]]
    return normalise("\n\n".join(found))


def _cites(heading: str, ref_id: str) -> bool:
    if not ref_id:
        return False
    if heading.endswith(f", {ref_id}"):
        return True
    short, long = sorted((heading, ref_id), key=len)
    return long.startswith(short) and (len(long) == len(short) or not long[len(short)].isalnum())


def scope_document() -> dict:
    """A made-up reading that uses `scope` in every shape: closed and open statements, a
    scope with no conditions, a remedy, overrides both ways, a constitutive statement
    with requirements, and an ambiguous statement whose readings have scopes. Its words
    are invented, so it quotes nothing."""

    def atom(text: str, kind: str = "fact") -> dict:
        return {"op": "atom", "kind": kind, "rel": text}

    def statement(key: str, modality: str | None, action: str, **extra) -> dict:
        bearer = "provider" if modality else None
        body = {"key": key, "modality": modality, "bearer": bearer, "action": {"text": action}}
        return body | extra | {"source": {"system_source": "http://example.org/act"}}

    annex = atom("the system is listed in the annex")
    derogation = statement(
        "derogation",
        None,
        "the system is not high-risk",
        scope=annex,
        **{"if": {"op": "and", "formulas": [atom("the risk is small", "judgement"),
                                             atom("the task is narrow")]}},
        closed=True,
        relations=[{"type": "override", "target": "high-risk", "inferred": True}],
    )  # fmt: skip
    high_risk = statement("high-risk", None, "the system is high-risk", scope=annex)
    register = statement(
        "register",
        "obligation",
        "register the system",
        scope={"op": "or", "formulas": [annex, atom("the system is a safety component")]},
        **{"if": atom("the system is placed on the market")},
    )
    fine = statement(
        "fine",
        "obligation",
        "pay a fine",
        scope={"op": "neg", "formulas": [atom("the provider is a public body")]},
        relations=[{"type": "reparation", "target": "register", "inferred": True}],
    )
    reading = {"if": atom("the provider is established in the Union")}
    ambiguous = {
        "key": "label",
        "question": "Does the duty bind providers outside the Union?",
        "alternatives": [
            {"primary": True, "answer": "No", "statement": statement(
                "label.r1", "obligation", "label the system", scope=annex, closed=True,
                **reading)},
            {"primary": False, "answer": "Yes", "statement": statement(
                "label.r2", "obligation", "label the system", scope=annex)},
        ],
        "source": {"system_source": "http://example.org/act"},
    }  # fmt: skip
    constitutive = statement(
        "conformity",
        None,
        "the system conforms",
        scope=annex,
        requirements=atom("the documentation is complete"),
    )
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": "http://example.org/act", "title": "An invented act"},
        "roles": [{"key": "provider", "label": "Provider"}],
        "statements": [derogation, high_risk, register, fine, ambiguous, constitutive],
    }


def outcome_document() -> dict:
    """A made-up reading that uses `outcome` in every shape: each way one step can end
    under the same words, beside whether that step holds at all; a step of another
    document; and an ambiguous step. Its words are invented, so it quotes nothing."""

    def ended(target: str, outcome: str | None, words: str = "the notice is dealt with") -> dict:
        node = {"op": "atom", "kind": "holds", "rel": words, "target": target}
        return node | ({"outcome": outcome} if outcome else {})

    def statement(key: str, modality: str | None, action: str, **extra) -> dict:
        bearer = "tenant" if modality else None
        body = {"key": key, "modality": modality, "bearer": bearer, "action": {"text": action}}
        return body | extra | {"source": {"system_source": "http://example.org/act"}}

    any_end = [ended("notify", o) for o in (None, "performed", "expired", "breached")]
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": "http://example.org/act", "title": "An invented act"},
        "roles": [{"key": "tenant", "label": "tenant"}],
        "statements": [
            statement("notify", "obligation", "give notice"),
            statement("object", "permission", "object to the notice"),
            statement("leave", "obligation", "leave", **{"if": ended("notify", "performed")}),
            statement(
                "settled",
                None,
                "the notice is settled",
                closed=True,
                **{"if": {"op": "or", "formulas": [
                    ended("object", "expired", "nobody objected in time"),
                    {"op": "neg", "formulas": [ended("amb", "breached")]},
                    ended("http://example.org/other#s-1", "performed", "the fee is paid"),
                ]}},
            ),
            statement("record", None, "a record is due", requirements={
                "op": "and", "formulas": any_end}),
            {
                "key": "amb",
                "question": "Does “leave” include leaving goods?",
                "alternatives": [
                    {"primary": True, "answer": "No", "statement": statement(
                        "amb.r1", "obligation", "leave in person")},
                    {"primary": False, "answer": "Yes", "statement": statement(
                        "amb.r2", "obligation", "leave with all goods")},
                ],
                "source": {"system_source": "http://example.org/act"},
            },
        ],
    }  # fmt: skip
