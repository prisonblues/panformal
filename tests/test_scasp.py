"""The s(CASP) writer: atoms and strings, every fixture in s(CASP), and queries on them.

The solver tests need the `scasp` executable built from the SWI-Prolog pack (see
DECISIONS D11). Set PANFORMAL_SCASP to its path, or put `scasp` on PATH; without it
those tests are skipped.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import fixture_names
from helpers import load_reading

from panformal import convert, validate
from panformal.formats import scasp

SOLVER = os.environ.get("PANFORMAL_SCASP") or shutil.which("scasp")
needs_solver = pytest.mark.skipif(
    SOLVER is None,
    reason="[needs:scasp] s(CASP) is missing: set PANFORMAL_SCASP, or put `scasp` (built from the "
    "SWI-Prolog scasp pack) on PATH",
)

SOURCE = "http://example.org/act"


def solve(program: str, facts: list[str], query: str, tmp_path: Path, *flags: str) -> dict:
    """Run a query on a program plus some facts; return s(CASP)'s JSON answer.

    `--unknown=error` makes a call to an undefined predicate an error, so a program
    that loads here has no dangling names."""
    (tmp_path / "program.pl").write_text(program, "utf-8")
    lines = ["#include('program.pl')."] + facts + [f"?- {query}."]
    (tmp_path / "query.pl").write_text("\n".join(lines) + "\n", "utf-8")
    out = subprocess.run(
        [SOLVER, "--unknown=error", "-s0", *flags, "--json=-", "query.pl"],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=tmp_path,
    )
    assert out.returncode == 0, out.stderr
    assert "ERROR" not in out.stderr and "Warning" not in out.stderr.replace(
        "Warning: [Thread main] s(CASP): No models", ""
    ), out.stderr
    return json.loads(out.stdout)


def term(value: dict) -> str:
    """A JSON term from s(CASP) as text, with atoms bare: applies(art34-1)."""
    if value["type"] == "compound":
        return f"{value['functor']}({','.join(term(a) for a in value['args'])})"
    return str(value.get("value", value.get("name")))


def models(result: dict) -> list[set[str]]:
    """Each answer's model: the literals that hold, a classical negation as -p."""
    out = []
    for answer in result["answers"]:
        held = set()
        for item in answer["model"]:
            if item["truth"] is True:
                held.add(term(item["value"]))
            elif item["truth"] is False:
                held.add("-" + term(item["value"]))
        out.append(held)
    return out


def proved(program: str, facts: list[str], query: str, tmp_path: Path) -> bool:
    return bool(solve(program, facts, query, tmp_path)["answers"])


# Atoms and strings.


def test_quoted_escapes_quotes_backslashes_and_invisible_characters():
    assert scasp.quoted("it's") == "'it\\'s'"
    assert scasp.quoted("a\\b") == "'a\\\\b'"
    assert scasp.quoted("72 hours") == "'72\\xA0\\hours'"
    assert scasp.quoted("“quoted” café") == "'“quoted” café'"


def test_description_breaks_up_what_pred_reads_as_placeholders():
    assert scasp.description("100% of @(X) and {{Y}} ~") == "'100% of @ (X) and { {Y}} (tilde)'"
    assert scasp.description("email@(example) {{ lower") == "'email@(example) {{ lower'"


def test_safe_avoids_atoms_scasp_would_change():
    assert scasp.safe("paragraph_3") == "paragraph3"
    assert scasp.safe("article_6_1_a") == "article_6_1_a"
    assert scasp.safe("point_1e5") == "point1e5"
    assert scasp.safe("n_items") == "cn_items"
    assert scasp.safe("o_chk") == "co_chk"
    assert scasp.safe("c_section") == "cc_section"
    assert scasp.safe("d_day") == "cd_day"
    assert scasp.safe("3_days") == "c3_days"
    assert scasp.safe("") == "condition"


def test_slug_is_short_lower_case_ascii():
    text = "the Café is open for at least 13 hours, 7 days a week, all year round"
    assert scasp.slug(text) == "the_cafe_is_open_for_at_least_13_hours_7_days_a"
    assert scasp.slug("Article 6(1)") == "article61"


def test_texts_scasp_would_change_are_padded():
    assert (
        scasp.quoted("http://example.org/oj#art_16") == "padded(' http://example.org/oj#art_16 ')"
    )
    assert scasp.quoted("c_x") == "padded(' c_x ')"
    assert scasp.quoted("_x") == "padded(' _x ')"
    assert scasp.quoted("x_ 1") == "'x_ 1'"
    assert scasp.quoted("a_x") == "'a_x'"
    assert scasp.description("see section_12") == "' see section_12 '"


ODD_TEXTS = [
    *("c_x", "d_x", "n_x", "_x", "_c_x", "c__x", "n_", "_", "x_1", "x_-1", "x_+1"),
    *("x_1.5", "x_0x1F", "x_\u0661", "x__1", "x_1e5", "x_0'a", "x_1_2", "s(CASP)_2"),
    *("http://data.europa.eu/eli/dir/2011/83/oj#art_16", "x_", "x_1 ", "-x", "a_x", ""),
]


@needs_solver
def test_every_text_comes_back_from_the_solver_exactly(tmp_path):
    facts = [f"text({n}, {scasp.quoted(t)})." for n, t in enumerate(ODD_TEXTS)]
    result = solve("", facts, "text(N, T)", tmp_path)
    back = {}
    for answer in result["answers"]:
        n, t = answer["bindings"]["N"]["value"], answer["bindings"]["T"]["value"]
        back[n["numerator"]] = t["value"] if t["type"] == "atom" else t["args"][0]["value"][1:-1]
    assert [back.get(n) for n in range(len(ODD_TEXTS))] == ODD_TEXTS


def test_safe_never_leaves_a_number_as_the_last_part():
    """s(CASP) drops a last `_<number>` part, so £1,000 and £10,000 would be one atom."""
    assert scasp.slug("the debt is less than £1,000") == "the_debt_is_less_than1000"
    assert scasp.slug("the debt is less than £10,000") == "the_debt_is_less_than10000"
    assert scasp.safe("within_1_000_000") == "within1000000"
    assert scasp.safe("1_000") == "c1000"


def test_names_keep_ids_readable_and_unique():
    names = scasp.Names()
    assert names.add("statement", "art34", "art34") == "art34"
    assert names.add("statement", "art34-1", "art34-1") == "'art34-1'"
    assert names.add("statement", "art34_1", scasp.atom_for_id("art34_1")) == "'art34-1-2'"
    assert names.add("role", "unstated", "unstated") == "'unstated-2'"
    assert names.add("input", "a", "paragraph", "_v") == "paragraph"
    assert names.add("input", "b", "paragraph", "_v") == "paragraph_v2"
    assert names.add("input", "a", "ignored") == "paragraph"


def test_comment_is_one_line():
    assert scasp.comment("a b") == "% a b"


# A made-up document with every construct the writer handles.


def link(quote: str, ref_id: str = "Section 1") -> dict:
    return {"system_source": SOURCE, "ref_id": ref_id, "quote": quote}


def atom(text: str, kind: str = "fact", **extra) -> dict:
    return {"op": "atom", "kind": kind, "rel": text, "source": link(text), **extra}


def norm(sid: str, modality: str | None, **extra) -> dict:
    statement = {"key": sid, "modality": modality, "bearer": None, "action": {"text": f"do {sid}"}}
    return {**statement, "source": link(f"Rule {sid}."), **extra}


def kitchen_sink() -> dict:
    return {
        "profile_version": "0.1",
        "primary_source": {
            "same_as": SOURCE,
            "title": "An Act",
            "version_date": "2020-01-01",
            "language": "en",
        },
        "roles": [
            {"key": "person", "label": "person", "sub_class_of": None},
            {"key": "seller_1", "label": "seller", "sub_class_of": "person", "source": link("x")},
            {"key": "unstated", "label": "the buyer", "sub_class_of": "person"},
        ],
        "terms": [
            {
                "key": "goods",
                "label": "goods",
                "is_defined_by": {"system_source": "http://example.org/other", "ref_id": "s 2"},
            }
        ],
        "statements": [_s1(), _s2(), _s3(), _s4(), _s5(), *_cycles()],
    }


def _s1() -> dict:
    conditions = {
        "op": "and",
        "formulas": [
            atom("the goods are delivered under paragraph 1"),
            {"op": "neg", "formulas": [atom("the goods are faulty", "judgement")]},
        ],
    }
    times = [
        {
            "kind": "deadline",
            "paraphrase": "within 1.5 weeks of delivery",
            "duration": {"numeric_duration": 1.5, "unit_type": "week"},
            "comparator": "<=",
            "has_beginning": "delivery",
            "conforms_to": "uk-interpretation-act-1978",
            "source": link("within 14 days"),
        },
        {"kind": "standard", "paraphrase": "promptly", "duration": None, "comment": "no number"},
        {
            "kind": "until",
            "paraphrase": "until 2030",
            "duration": None,
            "comment": "a date",
            "date": "2030-12-31",
        },
    ]
    return norm(
        "s1",
        "obligation",
        bearer="unstated",
        auxiliary_party="seller_1",
        action={"text": "pay the price", "source": link("pay the price")},
        object={"text": "the 'price' at ~100% of @(X) {{Y}} agreed", "source": link("p")},
        **{"if": conditions},
        closed=True,
        requirements=atom("the payment is in full under paragraph 2"),
        times=times,
        jurisdiction="https://w3id.org/panformal/ns/profile#extentEW",
    )


def _s2() -> dict:
    repairs = {"type": "reparation", "target": "s1", "inferred": False, "source": link("if")}
    return norm("s2", "obligation", action={"text": "pay a late fee"}, relations=[repairs])


def _s3() -> dict:
    relations = [
        {"type": "reparation", "target": "s1", "inferred": True},
        {
            "type": "override",
            "target": "http://example.org/other#s9",
            "inferred": False,
            "source": link("despite section 9"),
        },
        {"type": "reparation", "target": "s5", "inferred": True},
    ]
    return norm("s3", "prohibition", bearer="seller_1", relations=relations)


def _s4() -> dict:
    r1 = norm(
        "s4.r1",
        "right",
        bearer="unstated",
        **{
            "if": {
                "op": "or",
                "formulas": [
                    atom("the goods are faulty", "judgement"),
                    atom("see s5", "holds", target="s5"),
                ],
            }
        },
        relations=[{"type": "override", "target": "s1", "inferred": True}],
    )
    r2 = norm("s4.r2", "permission", bearer="unstated")
    alternatives = [
        {"primary": True, "answer": "yes", "statement": r1},
        {"primary": False, "answer": "no", "statement": r2},
    ]
    source = link("The buyer may reject.")
    return {"key": "s4", "question": "A right?", "alternatives": alternatives, "source": source}


def _s5() -> dict:
    return norm(
        "s5",
        None,
        action={"text": "the seller is a trader"},
        **{"if": atom("n items are sold in the course of business")},
        closed=True,
        requirements=atom("the seller is registered"),
        relations=[{"type": "override", "target": "s4.r1", "inferred": True}],
    )


def _cycles() -> list[dict]:
    def over(target: str) -> list[dict]:
        return [{"type": "override", "target": target, "inferred": True}]

    when = {"if": atom("the cycle starts")}
    return [
        norm("c1", "permission", **when, relations=over("c2")),
        norm("c2", "prohibition", **when, relations=over("c1")),
        norm("t1", "permission", **when, relations=over("t2")),
        norm("t2", "permission", **when, relations=over("t3")),
        norm("t3", "permission", **when, relations=over("t1")),
    ]


def test_kitchen_sink_is_a_valid_model():
    issues = validate(kitchen_sink())
    assert [i for i in issues if i.level == "error"] == []


def test_kitchen_sink_carries_each_construct():
    text = convert(kitchen_sink(), "scasp").text
    expected = [
        "party('seller-1', padded(' seller_1 '), 'seller').",
        "kind_of('seller-1', person).",
        "party('unstated-2', 'unstated', 'the buyer').",
        "term(goods, 'goods', 'goods').",
        "owed_to(s1, 'seller-1').",
        "object(s1, 'the \\'price\\' at ~100% of @(X) {{Y}}\\xA0\\agreed').",
        "time_bound(s1, 1, 1.5, week, '<=').",
        "time_runs_from(s1, 1, 'delivery').",
        "time_convention(s1, 1, 'uk-interpretation-act-1978').",
        "time_date(s1, 3, date(2030, 12, 31)).",
        '% Section 1: "within 14 days"',
        "% Jurisdiction: https://w3id.org/panformal/ns/profile#extentEW",
        "must('unstated-2', s1) :- applies(s1).",
        "must_not('seller-1', s3) :- applies(s3).",
        "-applies(s1) :- -met(s1).",
        "-met(s1) :- judgement(the_goods_are_faulty).",
        "met(s1) :- fact(the_goods_are_delivered_under_paragraph1), "
        "-judgement(the_goods_are_faulty).",
        "breached(s1) :- applies(s1), -requirements_met(s1).",
        "met(s2) :- breached(s1).",
        "relation(s3, override, 'http://example.org/other#s9', text).",
        "% Repairs s5, which is not a duty or right: no breach to apply on.",
        "met(s3) :- breached(s1).",
        "ab(s1) :- exception('s4.r1').",
        "-ab(s1) :- -exception('s4.r1').",
        "exception('s4.r1') :- reading(s4, 's4.r1'), met('s4.r1'), -ab('s4.r1').",
        "-exception('s4.r1') :- reading(s4, 's4.r1'), -met('s4.r1').",
        "-exception('s4.r1') :- reading(s4, 's4.r1'), ab('s4.r1').",
        "-exception('s4.r1') :- reading(s4, 's4.r2').",
        "applies(s1) :- met(s1), -ab(s1).",
        "applies('s4.r1') :- reading(s4, 's4.r1'), met('s4.r1'), -ab('s4.r1').",
        "reading_of(s4, 's4.r1', primary, 'r1', 'A right?', 'yes').",
        "time_bound_reason(s1, 2, 'no number').",
        "reading(s4, 's4.r2') :- choose(reading(s4, 's4.r2')).",
        "entitled('unstated-2', 's4.r1') :- applies('s4.r1').",
        "applies(s5) :- met(s5), requirements_met(s5).",
        "-applies(s5) :- -requirements_met(s5).",
        "fact(cn_items_are_sold_in_the_course_of_business)",
        "conflict(c1, c2) :- applies(c1), applies(c2).",
        "conflict(t1, t3) :- applies(t1), applies(t3).",
    ]
    for line in expected:
        assert line in text, line


def test_every_statement_is_its_own_fragment():
    result = convert(kitchen_sink(), "scasp")
    for fragment in result.fragments.values():
        assert fragment in result.text


# s(CASP) itself.


@needs_solver
@pytest.mark.parametrize("name", fixture_names())
def test_fixture_program_loads_and_each_statement_can_apply(name, tmp_path):
    """Every program loads with no undefined names. With inputs assumed, every
    statement applies under some inputs, unless an exception always blocks it (an
    unconditional overriding statement): no rule is dead or contradictory."""
    doc = load_reading(name)
    program = convert(doc, "scasp").text
    switches = ["choose(abduction).", "choose(primary_readings)."]
    for statement in doc["statements"]:
        sid = scasp.atom_text(scasp.atom_for_id(statement["key"]))
        if solve(program, switches, f"applies({sid})", tmp_path)["answers"]:
            continue
        blocked = solve(program, switches, f"ab({sid})", tmp_path)
        assert blocked["answers"], f"{statement['key']} can neither apply nor be overridden"


@needs_solver
def test_kitchen_sink_loads_and_explains_in_words(tmp_path):
    program = convert(kitchen_sink(), "scasp").text
    facts = ["choose(abduction).", PRIMARY]
    result = solve(program, facts, "breached(s1)", tmp_path)
    assert result["answers"]
    flags = ("--human", "--tree")
    (tmp_path / "program.pl").write_text(program, "utf-8")
    (tmp_path / "query.pl").write_text(
        "#include('program.pl').\nchoose(abduction).\nchoose(primary_readings).\n"
        "?- must('unstated-2', s1).\n",
        "utf-8",
    )
    out = subprocess.run(
        [SOLVER, "-s1", *flags, "query.pl"], capture_output=True, text=True, cwd=tmp_path
    )
    assert "ERROR" not in out.stderr, out.stderr
    assert "the buyer is obliged to pay the price" in out.stdout


@needs_solver
def test_overrides_in_a_cycle_are_a_conflict_not_a_lost_program(tmp_path):
    program = convert(kitchen_sink(), "scasp").text
    facts = ["fact(the_cycle_starts)."]
    assert proved(program, facts, "conflict(c1, c2)", tmp_path)
    assert proved(program, facts, "conflict(t1, t3)", tmp_path)
    assert proved(program, facts, "applies(t2)", tmp_path)


@needs_solver
def test_a_reparation_applies_on_a_breach_only(tmp_path):
    program = convert(kitchen_sink(), "scasp").text
    delivered = [
        PRIMARY,
        "fact(the_goods_are_delivered_under_paragraph1).",
        "-judgement(the_goods_are_faulty).",
        "-reference(see_s5).",
    ]
    paid = ["performed(s1).", "fact(the_payment_is_in_full_under_paragraph2)."]
    assert not proved(program, delivered, "applies(s2)", tmp_path)
    assert not proved(program, delivered + paid, "applies(s2)", tmp_path)
    assert proved(program, delivered + ["-performed(s1)."], "applies(s2)", tmp_path)


# Queries on the GDPR fixtures.

PRIMARY = "choose(primary_readings)."
HIGH_RISK = "judgement(the_breach_is_likely_to_result_in_a_high_risk_to)."
SUBSEQUENT = "judgement(the_controller_has_taken_subsequent_measures)."
NO_EXCEPTION = [
    "-judgement(the_controller_has_implemented_appropriate).",
    "-judgement(the_controller_has_taken_subsequent_measures).",
    "-judgement(communicating_to_each_data_subject_would_involve).",
]


@pytest.fixture
def art34() -> str:
    return convert(load_reading("gdpr-art34-3"), "scasp").text


@needs_solver
def test_an_unsupplied_judgement_leaves_the_duty_unproved_not_false(art34, tmp_path):
    assert not proved(art34, [], "must(controller, 'art34-1')", tmp_path)
    assert not proved(art34, [], "-applies('art34-1')", tmp_path)


@needs_solver
def test_a_supplied_judgement_proves_the_duty(art34, tmp_path):
    facts = [PRIMARY, HIGH_RISK, *NO_EXCEPTION]
    assert proved(art34, facts, "must(controller, 'art34-1')", tmp_path)


@needs_solver
def test_an_override_blocks_the_overridden_duty(art34, tmp_path):
    facts = [PRIMARY, HIGH_RISK, SUBSEQUENT]
    assert not proved(art34, facts, "must(controller, 'art34-1')", tmp_path)
    assert proved(art34, facts, "-applies('art34-1')", tmp_path)


@needs_solver
def test_another_reading_changes_the_answer(art34, tmp_path):
    measures = [
        PRIMARY,
        HIGH_RISK,
        "judgement(the_controller_has_implemented_appropriate).",
        "fact(those_measures_were_applied_to_the_personal_data).",
    ]
    assert not proved(art34, measures, "must(controller, 'art34-1')", tmp_path)
    other = measures[1:] + [
        "choose(reading('art34-3', 'art34-3.r2')).",
        "-fact(the_measures_render_the_personal_data).",
        *NO_EXCEPTION[1:],
    ]
    assert proved(art34, other, "must(controller, 'art34-1')", tmp_path)


@needs_solver
def test_abduction_lists_the_judgements_a_conclusion_depends_on(art34, tmp_path):
    facts = ["choose(abduction).", PRIMARY]
    result = solve(art34, facts, "must(controller, 'art34-1')", tmp_path)
    answers = models(result)
    assert answers
    high_risk = "assume_true(judgement(the_breach_is_likely_to_result_in_a_high_risk_to))"
    for model in answers:
        assert high_risk in model
        assert "assume_true(judgement(the_controller_has_taken_subsequent_measures))" not in model


@pytest.fixture
def art8() -> str:
    return convert(load_reading("gdpr-art8-child-consent"), "scasp").text


@needs_solver
def test_closed_conditions_make_a_statement_false_when_they_fail(art8, tmp_path):
    under_16 = "-applies('art8-1-under-16')"
    in_scope = [
        "reference(point_a_of_article_6_1_consent_is_the_lawful).",
        "fact(information_society_services_are_offered).",
        "fact(the_child_is_below_the_age_of_16_years).",
    ]
    no_consent = "-fact(consent_is_given_or_authorised_by_the_holder_of)."
    assert not proved(art8, in_scope, under_16, tmp_path)
    assert not proved(art8, [no_consent], under_16, tmp_path)
    assert proved(art8, [*in_scope, no_consent], under_16, tmp_path)


@needs_solver
def test_open_conditions_never_make_a_statement_false(art8, tmp_path):
    facts = ["-fact(the_child_is_at_least_16_years_old)."]
    assert not proved(art8, facts, "-applies('art8-1-16')", tmp_path)
    assert not proved(art8, facts, "applies('art8-1-16')", tmp_path)


@needs_solver
def test_an_exception_to_an_exception_restores_the_rule(tmp_path):
    """AI Act Article 6: 6(3) derogates from 6(2), and profiling overrides 6(3). The
    derogation counts only once profiling is judged absent."""
    program = convert(load_reading("ai-act-art6"), "scasp").text
    derogation = [
        PRIMARY,
        "reference(the_ai_system_is_referred_to_in_annex_iii).",
        "judgement(the_ai_system_does_not_pose_a_significant_risk).",
        "judgement(the_ai_system_is_intended_to_perform_a_narrow).",
    ]
    assert not proved(program, derogation, "-applies('art6-2')", tmp_path)
    not_profiling = derogation + ["-fact(the_ai_system_performs_profiling_of_natural)."]
    assert proved(program, not_profiling, "-applies('art6-2')", tmp_path)
    profiling = derogation + ["fact(the_ai_system_performs_profiling_of_natural)."]
    assert proved(program, profiling, "applies('art6-2')", tmp_path)
    assert proved(program, profiling, "-applies('art6-3')", tmp_path)


# Regressions found in review.


def small(*statements: dict) -> dict:
    return {
        "profile_version": "0.1",
        "primary_source": {"same_as": SOURCE},
        "roles": [{"key": "c", "label": "controller"}],
        "statements": list(statements),
    }


def over(target: str, kind: str = "override") -> dict:
    return {"type": kind, "target": target, "inferred": True}


@needs_solver
def test_inputs_that_differ_only_in_a_number_stay_apart(tmp_path):
    doc = small(
        norm("small", "obligation", **{"if": atom("the debt is less than £1,000")}),
        norm("large", "obligation", **{"if": atom("the debt is less than £10,000")}),
    )
    program = convert(doc, "scasp").text
    facts = ["fact(the_debt_is_less_than10000)."]
    assert proved(program, facts, "applies(large)", tmp_path)
    assert not proved(program, facts, "applies(small)", tmp_path)


def test_references_to_different_statements_are_different_inputs():
    doc = small(
        norm("t1", "obligation"),
        norm("t2", "obligation"),
        norm("u1", "obligation", **{"if": atom("the provision applies", "holds", target="t1")}),
        norm("u2", "obligation", **{"if": atom("the provision applies", "holds", target="t2")}),
    )
    text = convert(doc, "scasp").text
    assert "refers_to(the_provision_applies, 't1')." in text
    assert "refers_to(the_provision_applies_v2, 't2')." in text
    assert "met(u2) :- reference(the_provision_applies_v2)." in text


@needs_solver
def test_a_cure_that_also_overrides_the_duty_it_repairs_is_a_conflict(tmp_path):
    duty = norm("duty", "obligation", **{"if": atom("the goods are sold")})
    cure = norm("cure", "obligation", relations=[over("duty", "reparation"), over("duty")])
    program = convert(small(duty, cure), "scasp").text
    assert "conflict(duty, cure) :- applies(duty), applies(cure)." in program
    sold = ["fact(the_goods_are_sold)."]
    assert proved(program, sold, "applies(duty)", tmp_path)
    assert not proved(program, sold, "applies(cure)", tmp_path)
    breached = sold + ["-performed(duty)."]
    assert proved(program, breached, "conflict(duty, cure)", tmp_path)


@needs_solver
def test_a_reading_that_overrides_its_own_statement_is_a_conflict(tmp_path):
    r1 = norm("p.r1", "permission", **{"if": atom("y")}, relations=[over("p")])
    r2 = norm("p.r2", "permission", **{"if": atom("y")})
    alternatives = [
        {"primary": True, "answer": "a", "statement": r1},
        {"primary": False, "answer": "b", "statement": r2},
    ]
    doc = small({"key": "p", "question": "q?", "alternatives": alternatives, "source": link("P.")})
    assert [i for i in validate(doc) if i.level == "error"] == []
    program = convert(doc, "scasp").text
    assert "conflict(p, 'p.r1') :- applies(p), applies('p.r1')." in program
    facts = [PRIMARY, "fact(y)."]
    assert proved(program, facts, "applies(p)", tmp_path)
    assert proved(program, facts, "conflict(p, 'p.r1')", tmp_path)


@needs_solver
def test_text_that_pred_cannot_print_is_spelt_out(tmp_path):
    """`~` crashes the human output; `@(X)` and `{{X}}` are placeholders."""
    odd = "Art ~ 5 ~n @(X) {{Y}} 100% \\ 'q'"
    conditions = {
        "op": "or",
        "formulas": [{"op": "and", "formulas": [atom("aa"), atom("bb")]}, atom(odd)],
    }
    statement = norm("s", "obligation", **{"if": conditions}, source=link(odd, odd))
    statement["action"] = {"text": odd}
    statement["requirements"] = {"op": "and", "formulas": [atom("cc"), atom(odd)]}
    doc = small(statement)
    doc["roles"][0]["label"] = odd
    statement["bearer"] = "c"
    program = convert(doc, "scasp").text
    assert "#pred cond(s, N) :: 'part @(N) of the conditions of s (Art (tilde) 5" in program
    (tmp_path / "program.pl").write_text(program, "utf-8")
    (tmp_path / "query.pl").write_text(
        "#include('program.pl').\nchoose(abduction).\nfact(aa).\nfact(bb).\n?- breached(s).\n"
    )
    out = subprocess.run(
        [SOLVER, "-s1", "--human", "--tree", "query.pl"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert out.returncode == 0 and "ERROR" not in out.stderr, out.stderr
    assert "part 1 of the conditions of s (Art (tilde) 5" in out.stdout


@needs_solver
@pytest.mark.parametrize(
    ("exception", "own", "other"),
    [
        ("told true", False, True),
        ("told false", True, False),
        ("not told", False, False),
    ],
)
def test_an_exception_counts_only_once_it_is_judged(art34, tmp_path, exception, own, other):
    """GDPR 34(1) and 34(3): the duty applies only when each point of 34(3) is told
    false, is false when one is told true, and is unproved when none is told."""
    facts = {
        "told true": [SUBSEQUENT],
        "told false": NO_EXCEPTION,
        "not told": [],
    }[exception]
    facts = [PRIMARY, HIGH_RISK, *facts]
    assert proved(art34, facts, "applies('art34-1')", tmp_path) is own
    assert proved(art34, facts, "-applies('art34-1')", tmp_path) is other


@needs_solver
def test_abduction_shows_the_duty_depends_on_judging_the_exception_false(art34, tmp_path):
    facts = [PRIMARY, HIGH_RISK, "choose(abduction)."]
    result = solve(art34, facts, "applies('art34-1')", tmp_path)
    answers = models(result)
    assert answers
    for model in answers:
        assert "assume_false(judgement(the_controller_has_taken_subsequent_measures))" in model
        assert "assume_false(judgement(communicating_to_each_data_subject_would_involve))" in model


# Readings, findings and assumptions (output version 7, DECISIONS D24).


def _readings() -> dict:
    r1 = norm("p.r1", None, **{"if": atom("x")}, closed=True)
    r2 = norm("p.r2", None, **{"if": atom("y")}, closed=True)
    r3 = norm("p.r3", None, **{"if": atom("z")}, closed=True)
    alternatives = [
        {"primary": True, "answer": "a", "statement": r1},
        {"primary": False, "answer": "b", "statement": r2},
        {"primary": False, "answer": "c", "statement": r3},
    ]
    return small({"key": "p", "question": "q?", "alternatives": alternatives, "source": link("P.")})


@needs_solver
@pytest.mark.parametrize(
    ("choices", "told"),
    [
        ([], "neither"),
        (["choose(primary_readings)."], "true"),
        (["choose(reading(p, 'p.r2'))."], "false"),
        (["choose(primary_readings).", "choose(reading(p, 'p.r3'))."], "neither"),
        (["choose(reading(p, 'p.r1'))."], "true"),
    ],
)
def test_a_reading_is_used_only_when_chosen(choices, told, tmp_path):
    """x is found true and y false; z is unknown. No reading is used by default."""
    program = convert(_readings(), "scasp").text
    facts = [*choices, "finding(fact(x)).", "finding(-fact(y))."]
    got = (
        proved(program, facts, "applies(p)", tmp_path),
        proved(program, facts, "-applies(p)", tmp_path),
    )
    assert got == {"true": (True, False), "false": (False, True), "neither": (False, False)}[told]


@needs_solver
@pytest.mark.parametrize(
    "choices",
    [
        ["choose(reading(p, 'p.r2')).", "choose(reading(p, 'p.r3'))."],
        ["choose(reading(p, 'p.r1')).", "choose(reading(p, 'p.r2'))."],
    ],
)
def test_two_readings_of_one_statement_are_a_constraint_violation(choices, tmp_path):
    program = convert(_readings(), "scasp").text
    assert ":- reading(p, 'p.r2'), reading(p, 'p.r3')." in program
    facts = [*choices, "finding(fact(x)).", "finding(fact(y)).", "finding(fact(z))."]
    for query in ("applies(p)", "applies('p.r2')", "finding(fact(x))"):
        assert not proved(program, facts, query, tmp_path)


def _one_judgement() -> dict:
    when = {"op": "and", "formulas": [atom("x"), atom("it is fair", "judgement")]}
    return small(norm("s", None, **{"if": when}, closed=True))


@needs_solver
def test_conflicting_findings_are_reported_not_a_lost_program(tmp_path):
    program = convert(_one_judgement(), "scasp").text
    conflict = ["finding(fact(x)).", "finding(-fact(x)).", "finding(judgement(it_is_fair))."]
    assert not proved(program, conflict, "applies(s)", tmp_path)
    assert not proved(program, conflict, "-applies(s)", tmp_path)
    result = solve(program, conflict, "conflicting_input(I)", tmp_path)
    assert [term(a["bindings"]["I"]["value"]) for a in result["answers"]] == ["fact(x)"]
    # Missing evidence fails the same query, but reports no conflict.
    missing = ["finding(judgement(it_is_fair))."]
    assert not proved(program, missing, "applies(s)", tmp_path)
    assert not proved(program, missing, "conflicting_input(I)", tmp_path)
    # The findings still decide what they decide alone.
    assert proved(program, conflict, "judgement(it_is_fair)", tmp_path)


@needs_solver
def test_an_assumed_judgement_is_marked_hypothetical(tmp_path):
    program = convert(_one_judgement(), "scasp").text
    facts = ["choose(abduction).", "finding(fact(x))."]
    answers = models(solve(program, facts, "applies(s)", tmp_path))
    assert answers
    for model in answers:
        assert "hypothetical" in model
        assert "assume_true(judgement(it_is_fair))" in model
        assert not any(item.startswith("assume_") and "fact(x)" in item for item in model)
    assert not proved(program, facts, "applies(s), findings_only", tmp_path)
    assert not proved(program, facts, "findings_only, applies(s)", tmp_path)
    found = [*facts, "finding(judgement(it_is_fair))."]
    for model in models(solve(program, found, "applies(s), findings_only", tmp_path)):
        assert "hypothetical" not in model
        assert not any(item.startswith("assume_") for item in model)


@needs_solver
def test_a_found_input_is_never_assumed_as_well(tmp_path):
    program = convert(_one_judgement(), "scasp").text
    facts = ["choose(abduction).", "finding(fact(x)).", "finding(judgement(it_is_fair))."]
    for model in models(solve(program, facts, "applies(s)", tmp_path)):
        assert "hypothetical" not in model


@needs_solver
def test_the_justification_says_what_was_assumed_and_what_was_found(tmp_path):
    program = convert(_one_judgement(), "scasp").text
    (tmp_path / "program.pl").write_text(program, "utf-8")
    query = "#include('program.pl').\nchoose(abduction).\nfinding(fact(x)).\n?- applies(s).\n"
    (tmp_path / "query.pl").write_text(query, "utf-8")
    out = subprocess.run(
        [SOLVER, "-s1", "--human", "--tree", "query.pl"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert out.returncode == 0 and "ERROR" not in out.stderr, out.stderr
    assert "is assumed (not found) to hold" in out.stdout
    assert "this answer is hypothetical" in out.stdout
    assert "a person has found, and supplied" in out.stdout
