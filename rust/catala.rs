//! Catala 1.3.2 writer, output version 5.
use super::{
    Written,
    l4::{amount, beginnings, clean},
    model::*,
};
use indexmap::IndexMap;
use serde_json::{Value as V, json};
use std::{
    collections::{HashMap, HashSet},
    fmt::Write,
};
use unicode_normalization::UnicodeNormalization;
type Lines = Vec<String>;
const FENCE: &str = "```";
const START: &str = "```catala";
const ONE_OF: &str = "\
## Exclusive disjunction: Yes if one answer is Yes and the rest are No,
## No if at least two are Yes or all are No, else Unknown.
declaration one_of content Answer
  depends on answers content list of Answer
  equals
    if (number of (list of a among answers such that a = Yes)) >= 2 then No
    else if answers contains Unknown then Unknown
    else if (number of (list of a among answers such that a = Yes)) = 1 then Yes
    else No";

fn formula_has_xor(v: &V) -> bool {
    if v.is_null() {
        return false;
    }
    if v["op"] == "xor" {
        return true;
    }
    items(&v["formulas"]).iter().any(formula_has_xor)
}
fn stmt_has_xor(s: &V) -> bool {
    if let Some(alts) = s["alternatives"].as_array() {
        return alts.iter().any(|a| stmt_has_xor(&a["statement"]));
    }
    ["scope", "if", "requirements"]
        .iter()
        .any(|f| formula_has_xor(&s[f]))
}
fn doc_has_xor(doc: &V) -> bool {
    items(&doc["statements"]).iter().any(stmt_has_xor)
}

fn literal(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '\\' | '"' => {
                out.push('\\');
                out.push(c);
            }
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            _ if super::invisible(c) => {
                for unit in c.encode_utf16(&mut [0; 2]) {
                    write!(out, "\\u{unit:04x}").unwrap();
                }
            }
            _ => out.push(c),
        }
    }
    out.push('"');
    out
}
fn identifier(s: &str, camel: bool) -> String {
    let flat = s
        .nfkd()
        .filter(char::is_ascii)
        .collect::<String>()
        .to_ascii_lowercase();
    let mut out = String::new();
    for w in flat
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|w| !w.is_empty())
    {
        if camel {
            out.push(w.as_bytes()[0].to_ascii_uppercase() as char);
            out.push_str(&w[1..]);
        } else {
            if !out.is_empty() {
                if out.len() + 1 + w.len() > 40 {
                    break;
                }
                out.push('_');
            }
            out.push_str(w);
        }
    }
    if out.is_empty() {
        return if camel {
            "Unnamed".into()
        } else {
            "unnamed".into()
        };
    }
    if out.as_bytes()[0].is_ascii_digit() {
        out.insert_str(0, if camel { "P" } else { "v_" });
    }
    out
}
#[derive(Default)]
struct Names(HashSet<String>);
impl Names {
    fn new(reserved: &str) -> Self {
        Self(reserved.split_whitespace().map(String::from).collect())
    }
    fn claim(&mut self, s: String) -> String {
        let mut n = 1;
        let mut name = s.clone();
        while !self.0.insert(name.clone()) {
            n += 1;
            name = format!("{s}_{n}");
        }
        name
    }
}
fn wrap(s: &str, width: usize) -> Lines {
    let mut out = vec![];
    let mut line = String::new();
    let mut len = 0;
    for word in s.split_whitespace() {
        let n = word.chars().count();
        if len > 0 && len + n + 1 > width {
            out.push(std::mem::take(&mut line));
            len = 0;
        }
        if len > 0 {
            line.push(' ');
            len += 1;
        }
        line.push_str(word);
        len += n;
    }
    out.push(line);
    out
}
fn note(out: &mut Lines, pad: &str, s: &str) {
    for line in wrap(&clean(s), 86 - pad.len()) {
        out.push(format!("{pad}# {line}").trim_end().into());
    }
}
fn location(l: &V, source: &str) -> String {
    let id = text(&l["ref_id"]);
    let system = text(&l["system_source"]);
    if id.is_empty() {
        system.into()
    } else if system == source {
        id.into()
    } else {
        format!("{id} of {system}")
    }
}
fn citation(l: &V, source: &str) -> String {
    let mut v = location(l, source);
    if let Some(q) = l["quote"].as_str() {
        write!(v, ": {}", literal(q)).unwrap();
    }
    v
}
fn duration(d: &V) -> Result<String, String> {
    let unit = text(&d["unit_type"]);
    if !matches!(unit, "day" | "week" | "month" | "year") {
        return Err(format!("Catala has no {}s", unit.replace('_', " ")));
    }
    let n = d["numeric_duration"].as_f64().unwrap();
    if n.fract() != 0. {
        return Err("it is not a whole number".into());
    }
    let days = if unit == "week" { 7 } else { 1 };
    let n = d["numeric_duration"]
        .as_u64()
        .unwrap_or(n as u64)
        .saturating_mul(days);
    if n >= 1 << 62 {
        return Err("it is too large for a Catala duration".into());
    }
    Ok(format!("{n} {}", if days == 7 { "day" } else { unit }))
}
fn guard(s: &V) -> V {
    let mut parts: Vec<_> = s.get("requirements").cloned().into_iter().collect();
    for t in items(&s["times"]) {
        if t["kind"] == "standard" {
            parts.push(json!({"op":"atom","kind":"judgement","rel":format!("{} is done {}",key(s),text(&t["paraphrase"])),"source":t["source"]}));
        }
    }
    if parts.len() < 2 {
        parts.pop().unwrap_or_default()
    } else {
        json!({"op":"and","formulas":parts})
    }
}

type Input = (String, String, String);
fn input(v: &V) -> Input {
    (
        text(&v["kind"]).into(),
        text(&v["rel"]).into(),
        text(&v["target"]).into(),
    )
}
type Inputs = IndexMap<Input, (String, Lines)>;
fn register(inputs: &mut Inputs, names: &mut Names, node: &V, source: &str) {
    if node["op"] == "atom" {
        let (_, quotes) = inputs
            .entry(input(node))
            .or_insert_with(|| (names.claim(identifier(text(&node["rel"]), false)), vec![]));
        if !node["source"].is_null() {
            let q = citation(&node["source"], source);
            if !quotes.contains(&q) {
                quotes.push(q);
            }
        }
    }
    for c in items(&node["formulas"]) {
        register(inputs, names, c, source);
    }
}
fn render(v: &V, inputs: &Inputs, pad: &str, flat: bool) -> String {
    if v["op"] == "atom" {
        return format!("{pad}{}", inputs[&input(v)].0);
    }
    let op = text(&v["op"]);
    let func = match op {
        "and" => "all_of",
        "or" => "any_of",
        "xor" => "one_of",
        _ => "negation",
    };
    let children = items(&v["formulas"]);
    let operand = |child: &V, indent: &str, inline: bool| {
        let expr = render(child, inputs, indent, inline);
        if child["op"] == "atom" {
            expr
        } else {
            format!("{indent}({})", expr.trim_start())
        }
    };
    let args = children
        .iter()
        .map(|c| operand(c, "", true))
        .collect::<Vec<_>>()
        .join("; ");
    let line = if op == "neg" {
        format!("{pad}negation of {args}")
    } else {
        format!("{pad}{func} of [{args}]")
    };
    if flat || line.len() <= 88 {
        return line;
    }
    let inner = format!("{pad}  ");
    if op == "neg" {
        return format!(
            "{pad}negation of (\n{}\n{pad})",
            render(&children[0], inputs, &inner, false)
        );
    }
    let args = children
        .iter()
        .map(|c| operand(c, &inner, false))
        .collect::<Vec<_>>()
        .join(";\n");
    format!("{pad}{func} of [\n{args}\n{pad}]")
}
fn equals(name: &str, value: &str) -> String {
    let head = format!("  definition {name} equals");
    if value.contains('\n') {
        format!("{head}\n{value}")
    } else if head.len() + value.trim_start().len() < 88 {
        format!("{head} {}", value.trim_start())
    } else {
        format!("{head}\n    {}", value.trim_start())
    }
}
fn definition(out: &mut Lines, head: &str, condition: &str, value: &str) {
    if condition.is_empty() {
        out.push(format!("  {head} equals {value}"));
        return;
    }
    out.push(format!("  {head}"));
    let test = format!("under condition {condition}").replace(" = ", "\0=\0");
    for (i, line) in wrap(&test, 84).into_iter().enumerate() {
        out.push(format!(
            "{}{}",
            if i == 0 { "    " } else { "      " },
            line.replace('\0', " ")
        ));
    }
    out.push(format!("    consequence equals {value}"));
}
struct Output {
    name: String,
    ty: &'static str,
    value: String,
}
struct Var<'a> {
    name: String,
    s: &'a V,
    primary: Option<&'a str>,
    enacted: bool,
    scope: String,
    cond: String,
    req: String,
    applies: String,
    unopposed: String,
    outputs: Vec<Vec<Output>>,
    guard: V,
}
impl<'a> Var<'a> {
    fn new(s: &'a V, names: &mut Names, enacted: bool) -> Self {
        let primary = items(&s["alternatives"])
            .iter()
            .find(|a| a["primary"] == true)
            .map(|a| key(&a["statement"]));
        Self {
            name: names.claim(identifier(key(s), false)),
            s,
            primary,
            enacted,
            scope: String::new(),
            cond: String::new(),
            req: String::new(),
            applies: String::new(),
            unopposed: String::new(),
            outputs: vec![vec![]],
            guard: guard(s),
        }
    }
    fn parts(
        &mut self,
        names: &mut Names,
        inputs: &mut Inputs,
        party: &HashMap<&str, String>,
        src: &str,
    ) {
        let name = &self.name;
        for (v, suffix, field) in [
            (&self.s["scope"], "scope", &mut self.scope),
            (&self.s["if"], "conditions", &mut self.cond),
        ] {
            if !v.is_null() {
                *field = names.claim(format!("{name}_{suffix}"));
                register(inputs, names, v, src);
            }
        }
        for (k, suffix) in [("bearer", "bearer"), ("auxiliary_party", "counterparty")] {
            if let Some(pid) = self.s[k].as_str() {
                self.outputs[0].push(Output {
                    name: names.claim(format!("{name}_{suffix}")),
                    ty: "Party",
                    value: party[pid].clone(),
                });
            }
        }
        if !self.guard.is_null() {
            self.req = names.claim(format!("{name}_requirements"));
            register(inputs, names, &self.guard, src);
        }
        for t in items(&self.s["times"]) {
            let mut vars = vec![];
            let k = text(&t["kind"]);
            if !t["duration"].is_null()
                && let Ok(value) = duration(&t["duration"])
            {
                vars.push(Output {
                    name: names.claim(format!("{name}_{k}")),
                    ty: "duration",
                    value,
                });
            }
            if let Some(d) = t["date"].as_str() {
                let role = match k {
                    "from_date" => "from".into(),
                    "until" => "until".into(),
                    "deadline" => "due".into(),
                    _ => format!("{k}_date"),
                };
                vars.push(Output {
                    name: names.claim(format!("{name}_{role}")),
                    ty: "date",
                    value: format!("|{d}|"),
                });
            }
            self.outputs.push(vars);
        }
    }
}
struct Context<'a> {
    vars: IndexMap<&'a str, Var<'a>>,
    src: &'a str,
    party: HashMap<&'a str, String>,
    labels: HashMap<&'a str, String>,
    inputs: Inputs,
    over: IndexMap<&'a str, Vec<&'a str>>,
    loops: HashSet<(&'a str, &'a str)>,
    outer: HashMap<&'a str, &'a str>,
}
const RESERVED: &str = include_str!("catala-keywords.txt");
impl<'a> Context<'a> {
    fn new(doc: &'a V) -> Self {
        let mut names = Names::new(RESERVED);
        let mut vars = IndexMap::new();
        let mut outer = HashMap::new();
        for s in items(&doc["statements"]) {
            let v = Var::new(s, &mut names, true);
            if let Some(p) = v.primary {
                outer.insert(p, key(s));
            }
            vars.insert(key(s), v);
            for alt in items(&s["alternatives"]) {
                let b = &alt["statement"];
                vars.insert(key(b), Var::new(b, &mut names, alt["primary"] == true));
            }
        }
        let mut constructors = Names::new("Answer Party Reading Yes No Unknown Present Absent");
        let mut party = HashMap::new();
        let mut labels = HashMap::new();
        for r in items(&doc["roles"]) {
            let label = text(&r["label"]);
            party.insert(key(r), constructors.claim(identifier(label, true)));
            labels.insert(key(r), clean(label));
        }
        let mut inputs = IndexMap::new();
        let src = text(&doc["primary_source"]["same_as"]);
        let mut over: IndexMap<&str, Vec<&str>> = IndexMap::new();
        let mut edges: HashMap<&str, Vec<&str>> = HashMap::new();
        let known: HashSet<_> = vars.keys().copied().collect();
        for (&id, v) in vars.iter_mut() {
            if let Some(p) = v.primary {
                edges.entry(id).or_default().push(p);
                continue;
            }
            v.parts(&mut names, &mut inputs, &party, src);
            if !v.enacted {
                continue;
            }
            for r in items(&v.s["relations"]) {
                let t = text(&r["target"]);
                if r["type"] == "override" && known.contains(t) {
                    let o = outer.get(id).copied().unwrap_or(id);
                    over.entry(t).or_default().push(o);
                    edges.entry(t).or_default().push(o);
                }
            }
        }
        let groups = super::graph::components(vars.keys().copied(), &edges);
        let mut loops = HashSet::new();
        for (&t, ids) in &over {
            for &id in ids {
                for k in [Some(id), vars[id].primary].into_iter().flatten() {
                    let v = &mut vars[k];
                    if v.applies.is_empty() {
                        v.applies = names.claim(format!("{}_applies", v.name));
                    }
                }
                if groups[id] == groups[t] {
                    loops.insert((id, t));
                    let v = &mut vars[id];
                    if v.unopposed.is_empty() {
                        v.unopposed = names.claim(format!("{}_unopposed", v.name));
                    }
                }
            }
        }
        Self {
            vars,
            src,
            party,
            labels,
            inputs,
            over,
            loops,
            outer,
        }
    }
    fn reference(&self, id: &str) -> String {
        self.vars
            .get(id)
            .map_or_else(|| id.into(), |v| format!("`{}`", v.name))
    }
    fn timing(&self, out: &mut Lines, v: &Var, j: usize, t: &V) {
        let k = text(&t["kind"]);
        let mut notes = vec![format!("Timing ({k}): “{}”", clean(text(&t["paraphrase"])))];
        let d = &t["duration"];
        if d.is_null() {
            notes.push(format!(
                "no bound: {}",
                clean(text(&t["comment"])).trim_end_matches('.')
            ));
        } else if let Some(c) = t["comparator"].as_str() {
            notes.push(format!("bound {c} {}", amount(d)));
        } else {
            notes.push(amount(d));
        }
        for (key, label) in [
            ("has_beginning", "runs from"),
            ("beginnings", "that is"),
            ("conforms_to", "counted under"),
            ("qualifier", "qualified by"),
            ("date", "date"),
        ] {
            if key == "beginnings" && !t[key].is_null() {
                notes.push(format!("{label} {}", beginnings(&t[key])));
            } else if let Some(w) = t[key].as_str() {
                notes.push(if matches!(key, "has_beginning" | "qualifier") {
                    format!("{label} “{}”", clean(w))
                } else {
                    format!("{label} {w}")
                });
            }
        }
        if !d.is_null()
            && let Err(why) = duration(d)
        {
            notes.push(format!("not a duration output, as {why}"));
        }
        let mut carried: Lines = v.outputs[j + 1]
            .iter()
            .map(|o| format!("`{}`", o.name))
            .collect();
        if k == "standard" && !v.req.is_empty() {
            carried.push(format!("a judgement input in `{}`", v.req));
        }
        notes.push(if carried.is_empty() {
            "carried in this comment only".into()
        } else {
            format!("carried as {}", carried.join(" and "))
        });
        note(out, "", &(notes.join("; ") + "."));
        if !t["source"].is_null() {
            out.push(format!(
                "# Timing from {}",
                citation(&t["source"], self.src)
            ));
        }
    }
    fn about(&self, out: &mut Lines, v: &Var) {
        let s = v.s;
        let id = key(s);
        let party = |p: &str| format!("the {} ({})", self.labels[p], self.party[p]);
        if let Some(p) = v.primary {
            note(
                out,
                "",
                &format!(
                    "The text is ambiguous. Each reading is written below, and `{}` takes the answer of the primary reading, `{}`.",
                    v.name, self.vars[p].name
                ),
            );
        } else {
            let k = text(&s["modality"]);
            let (kind, verb) = match k {
                "obligation" => ("Obligation", "must"),
                "prohibition" => ("Prohibition", "must not"),
                "permission" => ("Permission", "may"),
                "right" => ("Right", "may"),
                _ => ("Constitutive rule", ""),
            };
            let action = clean(text(&s["action"]["text"]));
            let who = s["bearer"].as_str().map(party);
            let desc = if k.is_empty() {
                format!(
                    "{kind}: {action}.{}",
                    who.map_or(String::new(), |w| format!(" Bearer: {w}."))
                )
            } else if let Some(who) = who {
                format!("{kind}: {who} {verb} {action}.")
            } else {
                format!("{kind}, with no stated bearer: {verb} {action}.")
            };
            note(
                out,
                "",
                &format!("{desc} `{}` says whether it holds.", v.name),
            );
            if k == "right" {
                note(
                    out,
                    "",
                    "Catala has no rights: this is the answer to whether the right holds.",
                );
            }
            if let Some(p) = s["paraphrase"].as_str() {
                note(out, "", &format!("As drafted: “{}”.", clean(p)));
            }
            let presumption = &s["presumption"];
            if !presumption.is_null() {
                let mut words = presumption_words(presumption).to_owned();
                if let Some(p) = presumption["burden"].as_str() {
                    words += &format!(" It is for {} to prove it.", party(p));
                }
                note(out, "", &words);
                if !presumption["source"].is_null() {
                    out.push(format!(
                        "# Presumption from {}",
                        citation(&presumption["source"], self.src)
                    ));
                }
            }
            if let Some(p) = s["auxiliary_party"].as_str() {
                note(out, "", &format!("Owed to {}.", party(p)));
            }
            if let Some(p) = s["object"]["text"].as_str() {
                note(out, "", &format!("Object: “{}”.", clean(p)));
            }
            for (field, label) in [("action", "Action"), ("object", "Object")] {
                if !s[field]["source"].is_null() {
                    out.push(format!(
                        "# {label} from {}",
                        citation(&s[field]["source"], self.src)
                    ));
                }
            }
            if !v.scope.is_empty() {
                note(
                    out,
                    "",
                    "Outside its scope it is Unknown, whatever its conditions say.",
                );
            }
            if !v.cond.is_empty() {
                note(
                    out,
                    "",
                    if s["closed"] == true {
                        "Its conditions are closed (necessary as well as sufficient): when they fail it does not hold."
                    } else {
                        "Its conditions are an open list: when they fail it is Unknown, not No."
                    },
                );
            }
            for (j, t) in items(&s["times"]).iter().enumerate() {
                self.timing(out, v, j, t);
            }
            for r in items(&s["relations"]) {
                let t = text(&r["target"]);
                let name = self.reference(t);
                let basis = if r["inferred"] == true {
                    "inferred by the reading"
                } else {
                    "stated in the text"
                };
                let rel = if r["type"] == "override" {
                    "Overrides"
                } else {
                    "Reparation for"
                };
                let how = if !self.vars.contains_key(t) {
                    "it is outside this document, so only this comment carries it".into()
                } else if r["type"] == "reparation" {
                    "Catala has no breach of a duty to hang it on, so only this comment carries it"
                        .into()
                } else if !v.enacted {
                    "it belongs to a reading that is not the primary one, so only this comment carries it".into()
                } else if self
                    .loops
                    .contains(&(self.outer.get(id).copied().unwrap_or(id), t))
                {
                    format!(
                        "the overrides form a cycle. In the section of {name}, an exception gives No when this statement applies and nothing in the cycle that could override it applies; when something could, a definition of equal priority says No, and Catala stops with a conflict error (Belnap both)"
                    )
                } else {
                    format!("an exception to {name}, written in its section")
                };
                note(out, "", &format!("{rel} {name} ({basis}): {how}."));
                if !r["source"].is_null() {
                    out.push(format!(
                        "# Relation from {}",
                        citation(&r["source"], self.src)
                    ));
                }
            }
        }
        if let Some(j) = s["jurisdiction"].as_str() {
            note(out, "", &format!("Jurisdiction: {j}."));
        }
    }
    fn definitions(&self, out: &mut Lines, v: &Var, labels: &mut Names) {
        let name = &v.name;
        let id = key(v.s);
        let closed = v.s["closed"] == true;
        let open = !v.scope.is_empty() || (!v.cond.is_empty() && !closed);
        let holds = labels.claim(format!("{name}_holds"));
        let mut head = format!("label {holds}");
        let own = if let Some(p) = v.primary {
            format!("{} = Yes", self.vars[p].name)
        } else {
            [&v.scope, &v.cond]
                .iter()
                .filter(|x| !x.is_empty())
                .map(|x| format!("{x} = Yes"))
                .collect::<Lines>()
                .join(" and ")
        };
        if open {
            let base = labels.claim(format!("{name}_open"));
            write!(head, " exception {base}").unwrap();
            definition(
                out,
                &format!("label {base} definition {name}"),
                "",
                "Unknown",
            );
            out.push(String::new());
        }
        write!(head, " definition {name}").unwrap();
        if let Some(p) = v.primary {
            definition(out, &head, "", &self.vars[p].name);
        } else if open && closed {
            definition(out, &head, &format!("{} = Yes", v.scope), &v.cond);
        } else if open {
            definition(out, &head, &own, "Yes");
        } else {
            definition(
                out,
                &head,
                "",
                if v.cond.is_empty() { "Yes" } else { &v.cond },
            );
        }
        let mut plain = vec![];
        let mut looped = vec![];
        if let Some(over) = self.over.get(id) {
            let mut names = vec![];
            for &o in over {
                let other = &self.vars[o];
                let refname = self.reference(o);
                if !names.contains(&refname) {
                    names.push(refname);
                }
                if self.loops.contains(&(o, id)) {
                    looped.push(other);
                    let test = format!("{} = Yes", other.applies);
                    out.push(String::new());
                    note(
                        out,
                        "  ",
                        &format!(
                            "Overridden by `{}` in a cycle: a conflict when it applies but something in the cycle could override it in turn.",
                            other.name
                        ),
                    );
                    definition(
                        out,
                        &head,
                        &if own.is_empty() {
                            test
                        } else {
                            format!("{own} and {test}")
                        },
                        "No",
                    );
                } else {
                    plain.push(other.applies.clone());
                }
            }
            let mut sure = plain.clone();
            sure.extend(looped.iter().map(|o| o.unopposed.clone()));
            let label = labels.claim(format!("{name}_overridden"));
            let head = format!("label {label} exception {holds} definition {name}");
            let suffix = if looped.is_empty() {
                ""
            } else {
                " (one in a cycle with it must be unopposed)"
            };
            out.push(String::new());
            note(
                out,
                "  ",
                &format!(
                    "Overridden by {}: No when an overrider surely applies{suffix}.",
                    names.join(", ")
                ),
            );
            definition(out, &head, &format!("{} = Yes", any(&sure)), "No");
            let mut unknown = format!("{} = Unknown", any(&sure));
            if !looped.is_empty() {
                let mut maybe = plain.clone();
                maybe.extend(looped.iter().map(|o| o.applies.clone()));
                unknown = format!("({unknown} or {} = Unknown)", any(&maybe));
            }
            if !own.is_empty() {
                write!(unknown, " and {own}").unwrap();
            }
            out.push(String::new());
            note(
                out,
                "  ",
                "An override that is still Unknown turns a Yes into Unknown.",
            );
            definition(out, &head, &unknown, "Unknown");
        }
        if !v.applies.is_empty() {
            let mut parts = if let Some(p) = v.primary {
                vec![self.vars[p].applies.clone()]
            } else {
                vec![v.scope.clone(), v.cond.clone()]
            };
            parts.retain(|s| !s.is_empty());
            if !plain.is_empty() {
                parts.push(format!("negation of {}", operand(&plain)));
            }
            let value = match parts.len() {
                0 => "Yes".into(),
                1 => parts.remove(0),
                _ => format!("all_of of [{}]", parts.join("; ")),
            };
            out.push(String::new());
            out.push(equals(&v.applies, &value));
            if !v.unopposed.is_empty() {
                let mut rivals = vec![];
                for t in std::iter::once(id).chain(v.primary) {
                    for &o in self.over.get(t).into_iter().flatten() {
                        let a = &self.vars[o].applies;
                        if self.loops.contains(&(o, t)) && !rivals.contains(a) {
                            rivals.push(a.clone());
                        }
                    }
                }
                out.push(equals(
                    &v.unopposed,
                    &format!(
                        "all_of of [{}; negation of {}]",
                        v.applies,
                        operand(&rivals)
                    ),
                ));
            }
        }
    }
    fn section(&self, out: &mut Lines, v: &Var, labels: &mut Names) {
        let s = v.s;
        let link = &s["source"];
        let mut exact = None;
        let law = if let Some(q) = link["quote"].as_str() {
            let start = q.trim_start();
            if !q
                .chars()
                .any(|c| c.is_control() || matches!(c, '\u{2028}' | '\u{2029}'))
                && !start.is_empty()
                && !start.starts_with(['#', '>', '`'])
                && !q.contains(FENCE)
            {
                q.into()
            } else {
                exact = Some(format!("# The law text exactly: {}", literal(q)));
                format!("“{}”", clean(q))
            }
        } else {
            format!(
                "(No quote: the reading cites {}.)",
                clean(&location(link, self.src))
            )
        };
        out.extend([law, String::new(), START.into()]);
        out.extend(exact);
        self.about(out, v);
        out.push("scope Reading:".into());
        for (node, field) in [(&s["scope"], &v.scope), (&s["if"], &v.cond)] {
            if !field.is_empty() {
                out.push(equals(field, &render(node, &self.inputs, "    ", false)));
                out.push(String::new());
            }
        }
        self.definitions(out, v, labels);
        if !v.req.is_empty() {
            out.push(String::new());
            out.push(equals(
                &v.req,
                &render(&v.guard, &self.inputs, "    ", false),
            ));
        }
        for group in &v.outputs {
            if !group.is_empty() {
                out.push(String::new());
            }
            for o in group {
                out.push(format!("  definition {} equals {}", o.name, o.value));
            }
        }
        out.push(FENCE.into());
    }
    fn statement(&self, s: &V, labels: &mut Names) -> String {
        let mut lines = vec![
            format!(
                "## {} ({})",
                clean(&location(&s["source"], self.src)),
                key(s)
            ),
            String::new(),
        ];
        self.section(&mut lines, &self.vars[key(s)], labels);
        for (i, alt) in items(&s["alternatives"]).iter().enumerate() {
            let inner = &alt["statement"];
            let role = if alt["primary"] == true {
                "primary"
            } else {
                "an alternative"
            };
            lines.extend([
                String::new(),
                format!(
                    "### {} ({})",
                    clean(&location(&inner["source"], self.src)),
                    key(inner)
                ),
                String::new(),
                format!(
                    "Reading r{} ({role}). Question: {} Answer: {}",
                    i + 1,
                    clean(text(&s["question"])),
                    clean(text(&alt["answer"]))
                ),
                String::new(),
            ]);
            self.section(&mut lines, &self.vars[key(inner)], labels);
        }
        lines.join("\n") + "\n"
    }
    fn declarations(&self, doc: &V) -> String {
        let mut prelude = include_str!("catala-prelude.txt")
            .trim_end_matches('\n')
            .to_string();
        if doc_has_xor(doc) {
            prelude = format!(
                "{}\n\n{}\n```",
                prelude.strip_suffix("\n```").unwrap_or(&prelude),
                ONE_OF
            );
        }
        let mut lines = vec!["## Declarations".into(), String::new(), prelude];
        let roles = items(&doc["roles"]);
        if !roles.is_empty() {
            lines.extend([
                String::new(),
                START.into(),
                "## The parties the rules name.".into(),
                "declaration enumeration Party:".into(),
            ]);
            for r in roles {
                lines.push(format!(
                    "  -- {}  # id: {}",
                    self.party[key(r)],
                    literal(key(r))
                ));
                if !r["source"].is_null() {
                    lines.push(format!(
                        "  # Defined in {}",
                        citation(&r["source"], self.src)
                    ));
                }
            }
            lines.push("\n## The party a party is a kind of, if any.\ndeclaration kind_of content optional of Party\n  depends on party content Party\n  equals\n    match party with pattern".into());
            for r in roles {
                let p = r["sub_class_of"].as_str().map_or("Absent".into(), |id| {
                    format!("Present content {}", self.party[id])
                });
                lines.push(format!("    -- {}: {p}", self.party[key(r)]));
            }
            lines.push(FENCE.into());
        }
        let terms = items(&doc["terms"]);
        if !terms.is_empty() || !self.vars.is_empty() {
            lines.extend([String::new(), START.into()]);
            if !terms.is_empty() {
                note(
                    &mut lines,
                    "",
                    "Catala has no defined terms, so they are listed here.",
                );
                for t in terms {
                    note(
                        &mut lines,
                        "",
                        &format!("Term “{}” (id {}).", clean(text(&t["label"])), key(t)),
                    );
                    for (k, label) in [("is_defined_by", "Defined in"), ("source", "Used in")] {
                        if !t[k].is_null() {
                            lines.push(format!("# {label} {}", citation(&t[k], self.src)));
                        }
                    }
                }
                if !self.vars.is_empty() {
                    lines.push(String::new());
                }
            }
            if !self.vars.is_empty() {
                lines.push("declaration scope Reading:".into());
            }
            for ((kind, rel, target), (name, quotes)) in &self.inputs {
                let desc = match kind.as_str() {
                    "fact" => "A fact: a supplied fact decides it.".into(),
                    "judgement" => {
                        "A judgement: an open-textured standard a person decides.".into()
                    }
                    _ => format!(
                        "A reference: decided by {}, supplied here.",
                        self.reference(target)
                    ),
                };
                lines.push(format!("  ## {desc}\n  ## {}", literal(rel)));
                for quote in quotes {
                    lines.push(format!("  ## From {quote}"));
                }
                lines.push(format!("  input {name} content Answer"));
            }
            for (id, v) in &self.vars {
                lines.push(format!("  ## Whether {} holds.", literal(id)));
                if let Some(d) = v.s["description"].as_str() {
                    lines.push(format!("  ## {}", literal(d)));
                }
                lines.push(format!("  output {} content Answer", v.name));
                for field in [&v.scope, &v.cond, &v.applies, &v.unopposed] {
                    if !field.is_empty() {
                        lines.push(format!("  internal {field} content Answer"));
                    }
                }
                if !v.req.is_empty() {
                    lines.push(format!(
                        "  ## Whether what was done meets what {} requires.",
                        literal(id)
                    ));
                    lines.push(format!("  output {} content Answer", v.req));
                }
                for o in v.outputs.iter().flatten() {
                    lines.push(format!("  output {} content {}", o.name, o.ty));
                }
            }
            lines.push(FENCE.into());
        }
        lines.join("\n") + "\n"
    }
}
fn any(parts: &[String]) -> String {
    if parts.len() == 1 {
        parts[0].clone()
    } else {
        format!("any_of of [{}]", parts.join("; "))
    }
}
fn operand(parts: &[String]) -> String {
    if parts.len() == 1 {
        parts[0].clone()
    } else {
        format!("({})", any(parts))
    }
}
pub fn write(doc: &V) -> Written {
    let c = Context::new(doc);
    let s = &doc["primary_source"];
    let mut title = clean(text(&s["title"]));
    if title.is_empty() {
        title = clean(c.src);
    }
    let about = clean(
        &["same_as", "version_date", "language"]
            .iter()
            .filter_map(|k| s[*k].as_str().filter(|v| !v.is_empty()))
            .collect::<Vec<_>>()
            .join(", "),
    );
    let header = format!(
        "# {title}\n\nSource: {about}.\n\nWritten by panformal's Catala writer (output version 5) for Catala 1.3.2. It is a model of one reading of the text, and proves nothing about the law. Each condition is an input that a person or a fact supplies as Yes, No or Unknown; nothing is assumed. Each statement is an output that says whether it holds.\n"
    );
    let mut labels = Names::new(RESERVED);
    let mut fragments = vec![];
    let mut sections = vec![header, c.declarations(doc)];
    for s in items(&doc["statements"]) {
        let part = c.statement(s, &mut labels);
        fragments.push((key(s).into(), part.clone()));
        sections.push(part);
    }
    Written {
        text: sections.join("\n"),
        fragments,
    }
}
