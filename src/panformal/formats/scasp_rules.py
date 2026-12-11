"""Hand-written s(CASP) programs as a model document (see docs/DECISIONS.md D17).

Each clause is one constitutive statement: its head, in the words of its `#pred` text, is
what it makes hold, and its body is its conditions. A body literal of a predicate that
clauses define is a `holds` atom naming each clause whose head matches it; any other
literal is an input. Two published idioms are read as what they mean: an even loop
(`p :- not q.` with `q :- not p.`, the s(LAW) way to leave a vague concept to a person) is
a judgement, and `not ab(...)` or `not -p(...)` in a rule for p is an exception, an
override by each clause that defines it. Anything else outside the rule-shaped subset is
refused with its line.
"""

import base64
import hashlib
import re
from dataclasses import dataclass

from ..model import VERSION, canonical
from ..report import ImportLog
from .scasp_read import is_directive, split, text_of, unsigned
from .scasp_syntax import SYMBOL_CHARS, Atom, Clause, Compound, Num, ScaspError, Str, Term, Var
from .scasp_syntax import show as show_term

# Directives that change nothing a model holds: modules, flags, declarations.
_IGNORED_DIRECTIVES = {
    ("module", 2), ("use_module", 1), ("use_module", 2), ("style_check", 1),
    ("set_prolog_flag", 2), ("dynamic", 1), ("discontiguous", 1),
}  # fmt: skip
_BUILTIN_NAMES = """
true fail false call findall bagof setof forall aggregate_all assert asserta assertz
retract retractall member memberchk append length nth0 nth1 last msort sort predsort
between succ plus atom number integer float var nonvar compound callable is_list ground
write writeln print format nl tab halt once ignore dif sum_list sumlist max_list
min_list atom_concat atom_length sub_atom atom_codes atom_chars atom_number char_code
number_codes atom_string string_concat copy_term functor arg abs include exclude maplist
foldl nb_getval b_getval nb_setval b_setval tab read read_term
"""
_BUILTINS = set(_BUILTIN_NAMES.split())
_SUBSET = "outside the rule-shaped subset panformal reads (D17)"


@dataclass(frozen=True)
class Lit:
    """A literal: `not` (default negation), `-` (classical negation), name and arguments."""

    naf: bool
    neg: bool
    name: str
    args: tuple
    line: int

    @property
    def pred(self) -> tuple[bool, str, int]:
        return self.neg, self.name, len(self.args)


@dataclass
class _Rule:
    head: Lit
    body: list[Lit]
    line: int
    key: str = ""


def read_rules(text: str, clauses: list[Clause], log: ImportLog) -> dict:
    """The model of a hand-written program. What it cannot carry goes into `log`."""
    return _Program(clauses, _digest(text), log).document()


def _digest(text: str) -> str:
    """A named-information URI (RFC 6920) for the text: nothing in a program names its source."""
    raw = hashlib.sha256(text.encode("utf-8")).digest()
    return "ni:///sha-256;" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


# Checking the subset.


def _refuse(line: int, what: str) -> ScaspError:
    return ScaspError(line, f"{what} is {_SUBSET}")


def _check_arg(term: Term) -> None:
    if isinstance(term, Compound) and term.name == "[|]" or term == Atom("[]"):
        raise _refuse(term.line, "a list used as data")
    if isinstance(term, Str):
        raise _refuse(term.line, "a string")
    if isinstance(term, Compound):
        raise _refuse(term.line, f"a compound term as an argument ({show_term(term)})")


def literal(term: Term, *, in_head: bool = False) -> Lit:
    """A literal of the subset, or a refusal naming what it is."""
    naf = False
    if not in_head and isinstance(term, Compound) and term.name == "not" and len(term.args) == 1:
        naf, term = True, term.args[0]
    neg, inner = unsigned(term)
    if isinstance(inner, (Var, Num, Str)):
        raise _refuse(inner.line, f"a goal that is not a predicate ({show_term(inner)})")
    name = inner.name
    args = inner.args if isinstance(inner, Compound) else ()
    _check_name(name, len(args), inner.line, in_head)
    for arg in args:
        _check_arg(arg)
    return Lit(naf, neg, name, args, inner.line)


def _check_name(name: str, arity: int, line: int, in_head: bool) -> None:
    if name == "!":
        raise _refuse(line, "a cut")
    if name in (";", "->", "*->", "|"):
        raise _refuse(line, f"a disjunction or condition ({name})")
    if name in ("\\+", "not"):
        raise _refuse(line, f"{name} here" if in_head else "a nested negation")
    if name in ("[]", "[|]", "{}"):
        raise _refuse(line, "a list or curly term as a goal")
    if set(name) <= SYMBOL_CHARS or name in ("is", "rem", "mod", "div", "xor"):
        raise _refuse(line, f"arithmetic or a comparison ({name})")
    if name.startswith(("assert", "retract")):
        raise _refuse(line, f"the built-in {name}/{arity}")


# Words: a literal in its #pred text, or as written.


def _arg_text(term: Term) -> str:
    if isinstance(term, (Var, Atom)):
        return term.name
    return term.text  # a Num


def _bind(pattern: tuple, args: tuple) -> dict[str, str] | None:
    """The variables of a #pred head bound to a literal's arguments, if they match."""
    binding: dict[str, str] = {}
    for p, a in zip(pattern, args, strict=True):
        if isinstance(p, Var):
            if binding.setdefault(p.name, _arg_text(a)) != _arg_text(a):
                return None
        elif not isinstance(a, Var) and p != a:
            return None
    return binding


def _fill(template: str, binding: dict[str, str]) -> str:
    def one(match: re.Match) -> str:
        return binding.get(match.group(1), match.group(1))

    words = re.sub(r"@\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^)]*)?\)", one, template)
    return " ".join(words.split())


def _written(neg: bool, name: str, args: tuple) -> str:
    text = name if not args else f"{name}({', '.join(_arg_text(a) for a in args)})"
    return f"-{text}" if neg else text


# The program.


class _Program:
    def __init__(self, clauses: list[Clause], source: str, log: ImportLog) -> None:
        self.source = source
        self.log = log
        self.notes: list[tuple[str, str, str, str]] = []  # logged once the program is read
        self.preds: list[tuple[Lit, str]] = []
        self.abducible: set[tuple[bool, str, int]] = set()
        self.rules: list[_Rule] = []
        for clause in clauses:
            self._clause(clause)
        self._variables(clauses)
        self.defined: dict[tuple[bool, str, int], list[_Rule]] = {}
        for rule in self.rules:
            self.defined.setdefault(rule.head.pred, []).append(rule)
        self._check_builtins()
        self.judgements = self._even_loops()
        self._keys()

    def _clause(self, clause: Clause) -> None:
        term = clause.term
        if is_directive(term):
            self._directive(term, clause.line)
            return
        head, body = split(term)
        if isinstance(head, Compound) and head.name == "-->":
            raise _refuse(clause.line, "a grammar rule")
        rule = _Rule(literal(head, in_head=True), [literal(b) for b in body], clause.line)
        self.rules.append(rule)

    def _variables(self, clauses: list[Clause]) -> None:
        """Log the first rule with a variable: atoms become propositions in words."""
        for clause in clauses:
            term = clause.term
            directive = isinstance(term, Compound) and len(term.args) == 1
            if _has_var(term) and not (directive and term.name in ("?-", ":-", "#")):
                self.notes.append(
                    (
                        "approximate",
                        "s(CASP) variable",
                        f"line {clause.line}",
                        "variables are read as their names: each literal becomes one proposition "
                        "in words, not a rule over every value (this line and any later ones)",
                    )
                )
                return

    def _directive(self, term: Compound, line: int) -> None:
        if term.name == "?-":
            self.notes.append(
                (
                    "lose",
                    "s(CASP) query",
                    f"line {line}",
                    "a query tests the program and is not a rule: the model holds rules only "
                    "(DECISIONS D21)",
                )
            )
            return
        inner = term.args[0]
        if term.name == ":-":
            name = inner.name if isinstance(inner, (Atom, Compound)) else ""
            arity = len(inner.args) if isinstance(inner, Compound) else 0
            if (name, arity) in _IGNORED_DIRECTIVES:
                return
            raise _refuse(line, f"the directive or constraint :- {show_term(inner)}")
        if not isinstance(inner, Compound) or len(inner.args) != 1:
            raise _refuse(line, f"the directive #{show_term(inner)}")
        if inner.name == "pred":
            self._pred(inner.args[0], line)
        elif inner.name == "abducible":
            self.abducible.add(literal(inner.args[0], in_head=True).pred)
        elif inner.name != "show":
            raise _refuse(line, f"the directive #{inner.name}")

    def _pred(self, term: Term, line: int) -> None:
        if not (isinstance(term, Compound) and term.name == "::" and len(term.args) == 2):
            raise ScaspError(line, "a #pred directive needs `Head :: 'text'`")
        head, words = term.args
        if isinstance(head, Compound) and head.name == "not" and len(head.args) == 1:
            return  # words for `not p`: the model words a negation itself
        neg, inner = unsigned(head)
        if isinstance(inner, (Atom, Compound)):
            args = inner.args if isinstance(inner, Compound) else ()
            template = words.text if isinstance(words, Str) else text_of(words)
            self.preds.append((Lit(False, neg, inner.name, args, line), template))

    def words(self, lit: Lit, neg: bool | None = None) -> str:
        neg = lit.neg if neg is None else neg
        for pattern, template in self.preds:
            if (pattern.neg, pattern.name, len(pattern.args)) != (neg, lit.name, len(lit.args)):
                continue
            binding = _bind(pattern.args, lit.args)
            if binding is not None:
                filled = _fill(template, binding)
                if filled:
                    return filled
        return _written(neg, lit.name, lit.args)

    def _check_builtins(self) -> None:
        """A built-in the program does not define for itself is Prolog, not a rule."""
        for rule in self.rules:
            for lit in rule.body:
                if lit.name in _BUILTINS and lit.pred not in self.defined:
                    raise _refuse(lit.line, f"the built-in {lit.name}/{len(lit.args)}")

    def _even_loops(self) -> dict[tuple[bool, str, int], tuple[Lit, bool]]:
        """Pairs `p :- not q.` and `q :- not p.`, each the only clause for its head and with
        the same arguments: p is a judgement, q its negation. Maps each to (p's head, sign)."""
        found: dict[tuple[bool, str, int], tuple[Lit, bool]] = {}
        for rule in self.rules:
            other = _loop_partner(rule, self.defined)
            if other is None or rule.head.pred in found:
                continue
            found[rule.head.pred] = (rule.head, True)
            found[other.head.pred] = (rule.head, False)
        return found

    def _keys(self) -> None:
        taken: set[str] = set()
        for pred, rules in self.defined.items():
            if pred in self.judgements:
                continue
            base = _key_base(pred)
            for k, rule in enumerate(rules, 1):
                key = f"{base}.{k}" if len(rules) > 1 else base
                n, unique = 1, key
                while unique in taken:
                    n += 1
                    unique = f"{key}_{n}"
                taken.add(unique)
                rule.key = unique

    def document(self) -> dict:
        statements = [self._statement(r) for r in self.rules if r.head.pred not in self.judgements]
        overrides = self._exceptions()
        for statement in statements:
            statement["relations"] = overrides.get(statement["key"], [])
        doc = {
            "profile_version": VERSION,
            "primary_source": {"same_as": self.source},
            "statements": statements,
        }
        for kind, construct, where, detail in self.notes:
            getattr(self.log, kind)(construct, where, detail)
        return canonical(doc)

    def _statement(self, rule: _Rule) -> dict:
        body = [lit for lit in rule.body if not self._exception_of(rule, lit)]
        conditions = [self._condition(lit) for lit in body]
        statement = {
            "key": rule.key,
            "modality": None,
            "bearer": None,
            "action": {"text": self.words(rule.head)},
        }
        if conditions:
            statement["if"] = conditions[0] if len(conditions) == 1 else _and(conditions)
            only = len(self.defined[rule.head.pred]) == 1
            statement["closed"] = only and rule.head.pred not in self.abducible
        statement["source"] = {"system_source": self.source}
        return statement

    def _exception_of(self, rule: _Rule, lit: Lit) -> list[_Rule]:
        """The clauses an exception literal names: `not ab...(...)`, or `not -p(...)` in a
        rule for p. Other literals name none."""
        if not lit.naf:
            return []
        is_ab = not lit.neg and (lit.name == "ab" or lit.name.startswith("ab_"))
        own = lit.neg and not rule.head.neg and lit.name == rule.head.name
        own = own and len(lit.args) == len(rule.head.args)
        if not (is_ab or own):
            return []
        return [r for r in self.defined.get(lit.pred, []) if _unify(r.head.args, lit.args)]

    def _exceptions(self) -> dict[str, list[dict]]:
        """Override relations: each clause an exception literal names overrides the rule."""
        relations: dict[str, list[dict]] = {}
        for rule in self.rules:
            if rule.head.pred in self.judgements:
                continue
            for lit in rule.body:
                for exception in self._exception_of(rule, lit):
                    item = {"type": "override", "target": rule.key, "inferred": True}
                    if item not in relations.setdefault(exception.key, []):
                        relations[exception.key].append(item)
        return relations

    def _condition(self, lit: Lit) -> dict:
        if lit.pred in self.judgements:
            head, positive = self.judgements[lit.pred]
            atom = _atom("judgement", self.words(Lit(False, False, head.name, lit.args, 0)))
            return atom if positive != lit.naf else _neg(atom)
        rules = [r for r in self.defined.get(lit.pred, []) if _unify(r.head.args, lit.args)]
        if rules:
            words = self.words(lit)
            holds = [_atom("holds", words, r.key) for r in rules]
            node = holds[0] if len(holds) == 1 else {"op": "or", "formulas": holds}
            if lit.pred in self.abducible:
                node = {"op": "or", "formulas": [_atom("fact", words), node]}
            return _neg(node) if lit.naf else node
        if lit.naf and lit.neg:
            raise _refuse(lit.line, f"not -{lit.name} on an input (whether it was not told false)")
        atom = _atom("fact", self.words(lit, neg=False))
        return _neg(atom) if lit.naf or lit.neg else atom


def _loop_partner(rule: _Rule, defined: dict) -> _Rule | None:
    """The other half of an even loop through `rule`, if it is one."""
    if len(rule.body) != 1 or len(defined[rule.head.pred]) != 1:
        return None
    lit = rule.body[0]
    if not lit.naf or lit.neg or lit.args != rule.head.args or lit.pred == rule.head.pred:
        return None
    if any(not isinstance(a, Var) for a in lit.args) or len(set(lit.args)) != len(lit.args):
        return None
    others = defined.get(lit.pred, [])
    if len(others) != 1 or len(others[0].body) != 1:
        return None
    back = others[0].body[0]
    if not back.naf or back.pred != rule.head.pred or others[0].head.args != back.args:
        return None
    return others[0] if back.args == rule.head.args else None


def _key_base(pred: tuple[bool, str, int]) -> str:
    neg, name, _ = pred
    base = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
    if not re.match(r"[A-Za-z]", base):
        base = f"p_{base}"
    return f"neg_{base}" if neg else base


def _unify(a: tuple, b: tuple) -> bool:
    """Whether two argument lists of variables and constants unify. Each side's variables
    are its own, and each `_` is a fresh variable."""
    if len(a) != len(b):
        return False
    parent: dict[tuple, tuple] = {}

    def find(node: tuple) -> tuple:
        while parent.get(node, node) != node:
            node = parent[node]
        return node

    for k, (x, y) in enumerate(zip(a, b, strict=True)):
        rx, ry = find(_node(x, 0, k)), find(_node(y, 1, k))
        if rx == ry:
            continue
        if rx[0] == "const" and ry[0] == "const":
            return False
        if rx[0] == "const":
            rx, ry = ry, rx
        parent[rx] = ry
    return True


def _node(term: Term, side: int, position: int) -> tuple:
    if isinstance(term, Var):
        return ("var", side, term.name if term.name != "_" else f"_{position}")
    return ("const", type(term).__name__, _arg_text(term))


def _atom(kind: str, words: str, target: str | None = None) -> dict:
    node = {"op": "atom", "kind": kind, "rel": words}
    if target is not None:
        node["target"] = target
    return node


def _and(children: list[dict]) -> dict:
    return {"op": "and", "formulas": children}


def _neg(node: dict) -> dict:
    return {"op": "neg", "formulas": [node]}


def _has_var(term: object) -> bool:
    if isinstance(term, Var):
        return True
    return isinstance(term, Compound) and any(_has_var(a) for a in term.args)
