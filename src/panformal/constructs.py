"""The model constructs that coverage tables and loss reports talk about.

Each writer says, for every name in CONSTRUCTS, whether it carries it in full, in
part or not at all. `occurrences` finds where each construct appears in a document,
so a loss report can name every place something was not carried. The names follow
the LegalRuleML metamodel (docs/DECISIONS.md D13). Every field a document has, other
than keys and the profile version, lies inside the place of some construct (D20), so a
writer's table is the whole account of what writing and reading back can change.
"""

from collections.abc import Iterator

CONSTRUCTS: dict[str, str] = {
    "base": "The reading's own IRI (the xml:base of its profile document)",
    "legal_source": "The document's source identifier, title, version and language",
    "role": "The roles the rules bind",
    "role.sub_class_of": "A role that is a kind of another role",
    "role.source": "Where a role is defined in the source",
    "term": "Defined terms",
    "term.defined_by": "A term defined in another document",
    "obligation": "A statement that something must be done",
    "prohibition": "A statement that something must not be done",
    "permission": "A statement that something may be done",
    "right": "A statement that a party is entitled to something",
    "constitutive_statement": "A statement that creates a status or entity",
    "description": "Words for people describing a statement (the Comment on its Rule)",
    "paraphrase": "The modal as written, where it differs from the modality",
    "presumption": "A statement whose conclusion the law presumes, and whether it can be rebutted",
    "presumption.burden": "Who must prove the contrary of a presumption",
    "bearer": "Who the norm binds",
    "no_bearer": "A norm with no stated bearer",
    "action": "The words of what a statement's bearer does, or of what it establishes",
    "object": "What the action is done to",
    "auxiliary_party": "The party a norm is owed to",
    "rule.scope": (
        "The scope a statement speaks to; outside it the statement says nothing, even when closed"
    ),
    "rule.if": "When a statement applies (and/or/xor trees)",
    "neg": "A negated condition",
    "fact": "A condition a supplied fact decides",
    "judgement": "An open-textured condition a person decides",
    "holds": "A condition decided by another provision",
    "outcome": "How the statement a condition names ended: performed, expired or breached",
    "rule.closed": (
        "Conditions that are necessary as well as sufficient ('only if', 'means'), within "
        "the statement's scope"
    ),
    "requirements": "The compound content of a duty",
    "time.deadline": "A time limit with a bound",
    "time.standard": "A time word with no number, such as 'without undue delay'",
    "time.period": "A period of time",
    "time.recurring": "Something repeated at an interval",
    "time.from_date": "A date from which something applies",
    "time.until": "A date until which something applies",
    "time.duration": "The value, unit and comparator of a time limit",
    "time.has_beginning": "The event a period runs from",
    "time.beginnings": "The events a period runs from the latest or the earliest of",
    "time.conforms_to": "How a period is counted",
    "time.qualifier": "A qualification of a time limit, such as 'where feasible'",
    "time.date": "A calendar date stated in the text",
    "override": "One statement taking precedence over another",
    "reparation": "A statement that applies when another is breached",
    "inferred": "A relation the reading's author inferred, not stated in the text",
    "external_rule": "A relation to a statement in another document (a URI target)",
    "alternatives": "Alternative readings of an ambiguous statement, and its question",
    "association": (
        "Where a part of a rule comes from: the LegalReference (the source's IRI and the "
        "citation) and the exact words quoted, with the words before them if they recur"
    ),
    "jurisdiction": "The territory a statement extends to",
}

# What a comment says of each kind of presumption, in the targets that have no other place.
PRESUMPTION_WORDS = {
    "rebuttable": "Presumed, not proved: the text lets the contrary be proved.",
    "conclusive": "Presumed, not proved: the text does not let the contrary be proved.",
    "unstated": "Presumed, not proved: the text does not say whether the contrary can be proved.",
}

Occurrence = tuple[str, str]  # (construct, where)

TIME_FIELDS = {
    "duration": "time.duration",
    "has_beginning": "time.has_beginning",
    "beginnings": "time.beginnings",
    "conforms_to": "time.conforms_to",
    "qualifier": "time.qualifier",
    "date": "time.date",
}


def occurrences(doc: dict, all_alternatives: bool = True) -> Iterator[Occurrence]:
    """Yield (construct, where) for each construct in a valid document, in order.

    With all_alternatives False, only the primary alternative of an ambiguous
    statement is walked: the view of a writer that cannot carry alternatives.
    """
    if doc.get("base"):
        yield "base", "base"
    if doc.get("primary_source"):
        yield "legal_source", "primary_source"
    for i, role in enumerate(doc.get("roles", [])):
        where = f"roles[{i}]"
        yield "role", where
        if role.get("sub_class_of"):
            yield "role.sub_class_of", f"{where}.sub_class_of"
        if role.get("source"):
            yield "role.source", f"{where}.source"
    for i, term in enumerate(doc.get("terms", [])):
        where = f"terms[{i}]"
        yield "term", where
        defined_by = term.get("is_defined_by")
        if defined_by and defined_by["system_source"] != doc["primary_source"]["same_as"]:
            yield "term.defined_by", f"{where}.is_defined_by"
    for i, statement in enumerate(doc["statements"]):
        yield from _statement(statement, f"statements[{i}]", all_alternatives)


def _statement(statement: dict, where: str, all_alternatives: bool) -> Iterator[Occurrence]:
    if "alternatives" in statement:
        # The ambiguous statement itself: its question and readings, which a format
        # without alternatives gives back as some other shape of statement.
        yield "alternatives", where
        for k, alternative in enumerate(statement["alternatives"]):
            if all_alternatives or alternative["primary"]:
                inner = f"{where}.alternatives[{k}].statement"
                yield from _statement(alternative["statement"], inner, all_alternatives)
    else:
        yield from _statement_body(statement, where)
    yield from _source(statement["source"], f"{where}.source")
    if statement.get("jurisdiction"):
        yield "jurisdiction", f"{where}.jurisdiction"


def _statement_body(statement: dict, where: str) -> Iterator[Occurrence]:
    yield statement["modality"] or "constitutive_statement", f"{where}.modality"
    if statement.get("description"):
        yield "description", f"{where}.description"
    if statement.get("paraphrase"):
        yield "paraphrase", f"{where}.paraphrase"
    if statement.get("presumption"):
        yield "presumption", f"{where}.presumption"
        if statement["presumption"].get("burden"):
            yield "presumption.burden", f"{where}.presumption.burden"
        if "source" in statement["presumption"]:
            yield from _source(statement["presumption"]["source"], f"{where}.presumption.source")
    if statement["bearer"] is None:
        yield "no_bearer", f"{where}.bearer"
    else:
        yield "bearer", f"{where}.bearer"
    if statement.get("auxiliary_party"):
        yield "auxiliary_party", f"{where}.auxiliary_party"
    yield "action", f"{where}.action.text"
    yield from _text(statement["action"], f"{where}.action")
    if statement.get("object"):
        yield "object", f"{where}.object"
        yield from _text(statement["object"], f"{where}.object")
    if statement.get("scope"):
        yield "rule.scope", f"{where}.scope"
        yield from _formula(statement["scope"], f"{where}.scope")
    if statement.get("if"):
        yield "rule.if", f"{where}.if"
        yield from _formula(statement["if"], f"{where}.if")
        if statement.get("closed"):
            yield "rule.closed", f"{where}.closed"
    if statement.get("requirements"):
        yield "requirements", f"{where}.requirements"
        yield from _formula(statement["requirements"], f"{where}.requirements")
    for j, item in enumerate(statement.get("times", [])):
        yield from _time(item, f"{where}.times[{j}]")
    for j, relation in enumerate(statement.get("relations", [])):
        rel_where = f"{where}.relations[{j}]"
        yield relation["type"], rel_where
        if relation["inferred"]:
            yield "inferred", f"{rel_where}.inferred"
        if ":" in relation["target"]:
            yield "external_rule", f"{rel_where}.target"
        if "source" in relation:
            yield from _source(relation["source"], f"{rel_where}.source")


def _formula(node: dict, where: str) -> Iterator[Occurrence]:
    if node["op"] == "atom":
        yield node["kind"], where
        if node.get("outcome"):
            yield "outcome", f"{where}.outcome"
        if "source" in node:
            yield from _source(node["source"], f"{where}.source")
        return
    if node["op"] == "neg":
        yield "neg", where
    for k, child in enumerate(node["formulas"]):
        yield from _formula(child, f"{where}.formulas[{k}]")


def _time(item: dict, where: str) -> Iterator[Occurrence]:
    yield f"time.{item['kind']}", where
    for field, construct in TIME_FIELDS.items():
        if item.get(field):
            yield construct, f"{where}.{field}"
    if "source" in item:
        yield from _source(item["source"], f"{where}.source")


def _text(value: dict, where: str) -> Iterator[Occurrence]:
    if "source" in value:
        yield from _source(value["source"], f"{where}.source")


def _source(link: dict, where: str) -> Iterator[Occurrence]:
    yield "association", where
