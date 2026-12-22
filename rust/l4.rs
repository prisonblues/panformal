//! L4 1.6 writer, output version 8. Names are allocated in document order.
use super::{Written, model::*};
use serde_json::{Value as V, json};
use std::{
    collections::{HashMap, HashSet},
    fmt::Write,
};

type Lines = Vec<String>;

pub(super) fn clean(s: &str) -> String {
    s.split(|c: char| c.is_control() || c.is_whitespace())
        .filter(|w| !w.is_empty())
        .collect::<Vec<_>>()
        .join(" ")
}
fn ident(s: &str) -> String {
    let name = clean(s).replace('`', "'");
    if name.is_empty() {
        "`unnamed`".into()
    } else {
        format!("`{name}`")
    }
}
fn comment(s: &str) -> Lines {
    wrapped(s, "")
}
fn wrapped(s: &str, indent: &str) -> Lines {
    let mut lines = vec![];
    let mut line = format!("{indent}--");
    let mut len = line.len();
    for word in clean(s).split_whitespace() {
        let n = word.chars().count();
        if len > indent.len() + 2 && len + 1 + n > 88 {
            lines.push(line);
            line = format!("{indent}--");
            len = line.len();
        }
        line.push(' ');
        line.push_str(word);
        len += 1 + n;
    }
    lines.push(line);
    lines
}

/// The events a period runs from the latest or earliest of, for a comment.
pub fn beginnings(v: &V) -> String {
    let events: Vec<_> = items(&v["events"])
        .iter()
        .map(|e| format!("“{}”", clean(text(e))))
        .collect();
    format!("the {} of {}", text(&v["op"]), events.join(", "))
}

fn model_comment(v: &V) -> String {
    // Python's ensure_ascii=True, with a space after each separator.
    let mut out = String::from("-- panformal-model: ");
    let mut quoted = false;
    let mut escape = false;
    for c in v.to_string().chars() {
        if escape {
            out.push(c);
            escape = false;
            continue;
        }
        match c {
            '\\' => {
                escape = true;
                out.push(c);
            }
            '"' => {
                quoted = !quoted;
                out.push(c);
            }
            ',' | ':' if !quoted => {
                out.push(c);
                out.push(' ');
            }
            '\u{7f}'.. => {
                for unit in c.encode_utf16(&mut [0; 2]) {
                    write!(out, "\\u{unit:04x}").unwrap();
                }
            }
            _ => out.push(c),
        }
    }
    out
}
fn block(head: &str, lines: Lines, indent: &str) -> Lines {
    let pad = " ".repeat(head.len());
    lines
        .into_iter()
        .enumerate()
        .map(|(i, s)| format!("{indent}{}{s}", if i == 0 { head } else { &pad }))
        .collect()
}
fn modal(b: &V) -> &'static str {
    match text(&b["modality"]) {
        "obligation" => "MUST",
        "prohibition" => "SHANT",
        "permission" | "right" => "MAY",
        _ => "",
    }
}
fn deadline(b: &V) -> Option<&V> {
    if modal(b).is_empty() {
        return None;
    }
    items(&b["times"]).iter().find(|t| {
        t["kind"] == "deadline"
            && !t["duration"].is_null()
            && matches!(text(&t["comparator"]), "" | "<" | "<=")
    })
}
fn number(n: &V) -> String {
    if let Some(f) = n.as_f64().filter(|f| f.fract() == 0.) {
        format!("{f:.0}")
    } else {
        n.to_string()
    }
}
pub(super) fn amount(d: &V) -> String {
    let n = &d["numeric_duration"];
    let unit = text(&d["unit_type"]).replace('_', " ");
    format!(
        "{} {unit}{}",
        number(n),
        if n.as_f64() == Some(1.) { "" } else { "s" }
    )
}

#[derive(Default)]
struct Names(HashSet<String>);
impl Names {
    fn claim(&mut self, s: &str) -> String {
        let base = ident(s);
        let mut name = base.clone();
        let mut n = 1;
        while matches!(name.as_str(), "`TRUE`" | "`FALSE`") || !self.0.insert(name.clone()) {
            n += 1;
            name = format!("{} ({n})`", &base[..base.len() - 1]);
        }
        name
    }
}
struct Input {
    name: String,
    kind: String,
    target: String,
    quotes: Lines,
}
#[derive(Default)]
struct Symbols {
    names: Names,
    inputs: Vec<Input>,
    by_atom: HashMap<(String, String, String), usize>,
    actions: Lines,
    by_action: HashMap<String, usize>,
}

#[derive(Default)]
struct Rule<'a> {
    name: String,
    applies: String,
    scope: String,
    overridden_by: Vec<&'a str>,
    conflicts: Vec<&'a str>,
    repairs: Vec<&'a str>,
    overrides: bool,
}
struct Context<'a> {
    doc: &'a V,
    rules: HashMap<&'a str, Rule<'a>>,
    outer: HashMap<&'a str, &'a str>,
    unwritten: HashMap<&'a str, &'a str>,
    parties: HashMap<&'a str, String>,
    placeholder: String,
}

fn primary(s: &V) -> &V {
    items(&s["alternatives"])
        .iter()
        .find(|a| a["primary"] == true)
        .map_or(s, |a| &a["statement"])
}

impl<'a> Context<'a> {
    fn new(doc: &'a V, names: &mut Names) -> Self {
        let mut ctx = Self {
            doc,
            rules: HashMap::new(),
            outer: HashMap::new(),
            unwritten: HashMap::new(),
            parties: HashMap::new(),
            placeholder: String::new(),
        };
        let statements = items(&doc["statements"]);
        let mut bodies = HashMap::new();
        for s in statements {
            let id = key(s);
            let b = primary(s);
            bodies.insert(id, b);
            ctx.rules.insert(
                id,
                Rule {
                    name: names.claim(id),
                    applies: names.claim(&format!("{id} applies")),
                    scope: if b["scope"].is_null() {
                        String::new()
                    } else {
                        names.claim(&format!("{id} in scope"))
                    },
                    ..Default::default()
                },
            );
            ctx.outer.insert(id, id);
            for a in items(&s["alternatives"]) {
                let map = if a["primary"] == true {
                    &mut ctx.outer
                } else {
                    &mut ctx.unwritten
                };
                map.insert(key(&a["statement"]), id);
            }
        }
        let mut edges: HashMap<&str, Vec<&str>> = HashMap::new();
        for s in statements {
            let id = key(s);
            for rel in items(&bodies[id]["relations"]) {
                let Some(&target) = ctx.outer.get(text(&rel["target"])) else {
                    continue;
                };
                if rel["type"] == "override" {
                    edges.entry(id).or_default().push(target);
                } else if matches!(modal(bodies[target]), "MUST" | "SHANT")
                    && !modal(bodies[id]).is_empty()
                {
                    ctx.rules.get_mut(target).unwrap().repairs.push(id);
                }
            }
        }
        let groups = super::graph::components(statements.iter().map(key), &edges);
        for s in statements {
            let id = key(s);
            if let Some(targets) = edges.get(id) {
                ctx.rules.get_mut(id).unwrap().overrides = true;
                for &target in targets {
                    let r = ctx.rules.get_mut(target).unwrap();
                    if id != target && groups[id] == groups[target] {
                        r.conflicts.push(id);
                    } else {
                        r.overridden_by.push(id);
                    }
                }
            }
        }
        names.claim("kind of");
        names.claim("the party");
        for role in items(&doc["roles"]) {
            ctx.parties
                .insert(key(role), names.claim(text(&role["label"])));
        }
        if bodies
            .values()
            .any(|b| !modal(b).is_empty() && b["bearer"].is_null())
        {
            ctx.placeholder = names.claim("no stated bearer");
        }
        ctx
    }
    fn location(&self, l: &V) -> String {
        let source = text(&l["system_source"]);
        let id = text(&l["ref_id"]);
        if id.is_empty() {
            return source.into();
        }
        if source == self.doc["primary_source"]["same_as"] {
            id.into()
        } else {
            format!("{id} of {source}")
        }
    }
    fn note(&self, l: &V) -> String {
        let mut s = self.location(l);
        if let Some(q) = l["quote"].as_str() {
            write!(s, ": “{q}”").unwrap();
        }
        s
    }
    fn relation(&self, id: &str, rel: &V) -> String {
        let target = text(&rel["target"]);
        let basis = if rel["inferred"] == true {
            "inferred by the reading"
        } else {
            "stated in the text"
        };
        let over = rel["type"] == "override";
        let kind = if over { "Overrides" } else { "Reparation for" };
        let mut name = target;
        let how = if let Some(outer) = self.unwritten.get(target) {
            format!(
                "it names a reading of {} that is not carried, so only this comment carries it",
                self.rules[outer].name
            )
        } else if let Some(outer) = self.outer.get(target) {
            let r = &self.rules[outer];
            name = &r.name;
            if over {
                if r.conflicts.contains(&id) {
                    format!(
                        "the overrides form a cycle, so it is a conflict: when both apply, {name} refuses an answer (Belnap both) instead of being overridden"
                    )
                } else {
                    format!(
                        "{} is false whenever {} is true",
                        r.applies, self.rules[id].applies
                    )
                }
            } else if r.repairs.contains(&id) {
                format!("it is the LEST of {name}")
            } else if modal(primary(
                items(&self.doc["statements"])
                    .iter()
                    .find(|s| key(s) == id)
                    .unwrap(),
            ))
            .is_empty()
            {
                format!(
                    "a LEST names a regulative rule and {} is not one, so none carries it",
                    self.rules[id].name
                )
            } else {
                format!("{name} is not an obligation or prohibition, so no LEST carries it")
            }
        } else {
            "it is outside this document, so only this comment carries it".into()
        };
        let mut s = format!("{kind} {name} ({basis}): {how}.");
        if !rel["source"].is_null() {
            write!(s, " From {}", self.note(&rel["source"])).unwrap();
        }
        s
    }
    fn timing(&self, t: &V, b: &V) -> String {
        let kind = text(&t["kind"]);
        let mut parts = vec![format!(
            "Timing ({kind}): “{}”",
            clean(text(&t["paraphrase"]))
        )];
        let d = &t["duration"];
        if d.is_null() {
            parts.push(format!(
                "no bound: {}",
                clean(text(&t["comment"])).trim_end_matches('.')
            ));
        } else if let Some(c) = t["comparator"].as_str() {
            parts.push(format!("bound {c} {}", amount(d)));
        } else {
            parts.push(amount(d));
        }
        for (k, label) in [
            ("has_beginning", "runs from"),
            ("beginnings", "that is"),
            ("conforms_to", "counted under"),
            ("qualifier", "qualified by"),
            ("date", "date"),
        ] {
            if k == "beginnings" && !t[k].is_null() {
                parts.push(format!("{label} {}", beginnings(&t[k])));
            } else if let Some(v) = t[k].as_str() {
                parts.push(if k == "qualifier" {
                    format!("{label} “{v}”")
                } else {
                    format!("{label} {v}")
                });
            }
        }
        if !t["source"].is_null() {
            parts.push(format!("from {}", self.note(&t["source"])));
        }
        parts.push(if deadline(b).is_some_and(|x| std::ptr::eq(x, t)) {
            format!("carried as WITHIN {}", number(&d["numeric_duration"]))
        } else if kind == "standard" && !modal(b).is_empty() {
            "carried as a judgement input in PROVIDED".into()
        } else {
            "carried in this comment only".into()
        });
        parts.join("; ") + "."
    }
    fn about(&self, s: &V, b: &V) -> Lines {
        let mut lines = comment(&self.note(&s["source"]));
        let mut add = |s: &str| lines.extend(comment(s));
        let kind = b["modality"].as_str().unwrap_or("constitutive");
        if let Some(p) = b["paraphrase"].as_str() {
            add(&format!("Kind: {kind}, as drafted “{p}”."));
        }
        let presumption = &b["presumption"];
        if !presumption.is_null() {
            let mut words = presumption_words(presumption).to_owned();
            if let Some(id) = presumption["burden"].as_str() {
                words += &format!(" {} must prove it.", self.parties[id]);
            }
            if !presumption["source"].is_null() {
                words += &format!(" From {}", self.note(&presumption["source"]));
            }
            add(&words);
        }
        if kind == "right" {
            add("A right: L4 has no rights, so it is written as a permission (MAY).");
        }
        if b["bearer"].is_null() && !modal(b).is_empty() {
            add(&format!(
                "The text names no bearer; {} stands in for one.",
                self.placeholder
            ));
        } else if !b["bearer"].is_null() && modal(b).is_empty() {
            add(&format!("Bearer: {}.", self.parties[text(&b["bearer"])]));
        }
        if let Some(id) = b["auxiliary_party"].as_str() {
            add(&format!(
                "Owed to {}. L4 rules have no counterparty.",
                self.parties[id]
            ));
        }
        if let Some(object) = b["object"]["text"].as_str() {
            add(&format!("Object: “{}”.", clean(object)));
        }
        for (field, label) in [("object", "Object"), ("action", "Action")] {
            if !b[field]["source"].is_null() {
                add(&format!("{label} from {}", self.note(&b[field]["source"])));
            }
        }
        if !s["alternatives"].is_null() {
            add("The text is ambiguous. Only the primary reading is written here.");
            for (i, a) in items(&s["alternatives"]).iter().enumerate() {
                let status = if a["primary"] == true {
                    "written"
                } else {
                    "not carried"
                };
                add(&format!(
                    "Reading r{} ({status}): {} {}",
                    i + 1,
                    text(&s["question"]),
                    text(&a["answer"])
                ));
            }
        }
        for t in items(&b["times"]) {
            add(&self.timing(t, b));
        }
        for rel in items(&b["relations"]) {
            add(&self.relation(key(s), rel));
        }
        if let Some(j) = s["jurisdiction"].as_str() {
            add(&format!("Jurisdiction: {j}."));
        }
        lines
    }

    fn inline(&self, node: &V, sym: &mut Symbols) -> String {
        let children = items(&node["formulas"]);
        match text(&node["op"]) {
            "name" => text(&node["name"]).into(),
            "atom" => {
                let kind = text(&node["kind"]);
                let target = text(&node["target"]);
                let rel = clean(text(&node["rel"]));
                let index = sym
                    .by_atom
                    .entry((kind.into(), rel.clone(), target.into()))
                    .or_insert_with(|| {
                        sym.inputs.push(Input {
                            name: sym.names.claim(&rel),
                            kind: kind.into(),
                            target: target.into(),
                            quotes: vec![],
                        });
                        sym.inputs.len() - 1
                    });
                let input = &mut sym.inputs[*index];
                if !node["source"].is_null() {
                    let note = self.note(&node["source"]);
                    if !input.quotes.contains(&note) {
                        input.quotes.push(note);
                    }
                }
                input.name.clone()
            }
            "neg" => format!("(NOT {})", self.inline(&children[0], sym)),
            "xor" => {
                let rendered: Vec<String> = children.iter().map(|x| self.inline(x, sym)).collect();
                if rendered.len() == 1 {
                    return rendered.into_iter().next().unwrap();
                }
                let mut parts = vec![format!("({})", rendered.join(" OR "))];
                for i in 0..rendered.len() {
                    for j in (i + 1)..rendered.len() {
                        parts.push(format!("(NOT ({} AND {}))", rendered[i], rendered[j]));
                    }
                }
                format!("({})", parts.join(" AND "))
            }
            _ if children.len() == 1 => self.inline(&children[0], sym),
            op => {
                let sep = if op == "and" { " AND " } else { " OR " };
                format!(
                    "({})",
                    children
                        .iter()
                        .map(|x| self.inline(x, sym))
                        .collect::<Vec<_>>()
                        .join(sep)
                )
            }
        }
    }

    fn expr(&self, node: &V, sym: &mut Symbols) -> Lines {
        let children = items(&node["formulas"]);
        if matches!(text(&node["op"]), "and" | "or") {
            if children.len() == 1 {
                return self.expr(&children[0], sym);
            }
            let has = |op: &str| {
                children
                    .iter()
                    .any(|x| x["op"] == op && items(&x["formulas"]).len() > 1)
            };
            if !has("and") || !has("or") {
                let word = if node["op"] == "and" { "AND " } else { "OR  " };
                return children
                    .iter()
                    .enumerate()
                    .map(|(i, x)| {
                        format!(
                            "{}{}",
                            if i == 0 { "    " } else { word },
                            self.inline(x, sym)
                        )
                    })
                    .collect();
            }
        }
        vec![self.inline(node, sym)]
    }
    fn any(&self, ids: &[&str]) -> V {
        json!({"op":"or","formulas":ids.iter().map(|id|named(&self.rules[id].applies)).collect::<Vec<_>>()})
    }
    fn deontic(&self, id: &str, b: &V, sym: &mut Symbols) -> Lines {
        let bearer = b["bearer"]
            .as_str()
            .map_or(&self.placeholder, |k| &self.parties[k]);
        let mut action = clean(text(&b["action"]["text"]));
        if let Some(o) = b["object"]["text"].as_str() {
            write!(action, ": {}", clean(o)).unwrap();
        }
        let index = sym.by_action.entry(action.clone()).or_insert_with(|| {
            sym.actions.push(sym.names.claim(&action));
            sym.actions.len() - 1
        });
        let mut lines = vec![
            format!("PARTY {bearer}"),
            format!("{} {}", modal(b), sym.actions[*index]),
        ];
        let mut parts: Vec<V> = b.get("requirements").cloned().into_iter().collect();
        for t in items(&b["times"]) {
            if t["kind"] == "standard" {
                parts.push(json!({"op":"atom","kind":"judgement","rel":format!("{id} is done {}",text(&t["paraphrase"])),"source":t["source"]}));
            }
        }
        if !parts.is_empty() {
            lines.extend(block("PROVIDED ", self.expr(&and(parts), sym), ""));
        }
        if let Some(t) = deadline(b) {
            let d = &t["duration"];
            lines.push(format!(
                "WITHIN {}  -- {}",
                number(&d["numeric_duration"]),
                amount(d)
            ));
        }
        let repairs = &self.rules[id].repairs;
        if !repairs.is_empty() {
            lines.push(format!(
                "LEST {}",
                repairs
                    .iter()
                    .map(|id| self.rules[id].name.as_str())
                    .collect::<Vec<_>>()
                    .join(" RAND ")
            ));
        }
        lines
    }
    fn statement(&self, s: &V, sym: &mut Symbols) -> String {
        let id = key(s);
        let b = primary(s);
        let r = &self.rules[id];
        let mut lines = vec![format!("§ {}", ident(id)), String::new(), model_comment(s)];
        lines.extend(self.about(s, b));
        let scoped = !r.scope.is_empty();
        let open = !b["if"].is_null() && b["closed"] != true;
        let regulative = !modal(b).is_empty();
        let needs = !b["if"].is_null()
            || scoped
            || r.overrides
            || !r.overridden_by.is_empty()
            || !r.conflicts.is_empty()
            || (!regulative && !b["requirements"].is_null());
        if scoped {
            lines.extend([
                String::new(),
                "GIVETH A BOOLEAN".into(),
                format!("DECIDE {} IF", r.scope),
            ]);
            lines.extend(block("", self.expr(&b["scope"], sym), "    "));
        }
        if needs {
            lines.extend([
                String::new(),
                "GIVETH A BOOLEAN".into(),
                format!("DECIDE {} IF", r.applies),
            ]);
            let mut parts = vec![];
            if !r.overridden_by.is_empty() {
                parts.push(json!({"op":"neg","formulas":[self.any(&r.overridden_by)]}));
            }
            if scoped {
                parts.push(named(&r.scope));
            }
            if b["if"]["op"] == "and" {
                parts.extend_from_slice(items(&b["if"]["formulas"]));
            } else if !b["if"].is_null() {
                parts.push(b["if"].clone());
            }
            lines.extend(block("", self.expr(&and(parts), sym), "    "));
        }
        lines.extend([
            String::new(),
            format!("@ref {}", clean(&self.location(&b["source"]))),
        ]);
        for line in text(&b["description"]).split(['\n', '\r', '\u{85}', '\u{2028}', '\u{2029}']) {
            let desc = clean(line);
            if !desc.is_empty() {
                lines.push(format!("@desc {desc}"));
            }
        }
        let no = if regulative { "FULFILLED" } else { "FALSE" };
        let mut tests = vec![];
        if !r.overridden_by.is_empty() && (open || scoped) {
            tests.push((
                self.inline(&self.any(&r.overridden_by), sym),
                vec![no.into()],
            ));
        }
        if !r.conflicts.is_empty() {
            let test = format!(
                "{} AND {}",
                r.applies,
                self.inline(&self.any(&r.conflicts), sym)
            );
            tests.push((
                test,
                vec![format!(
                    "REFUSE \"conflict: {id} and a rule that overrides it in a cycle both apply\""
                )],
            ));
        }
        if scoped {
            tests.push((
                format!("NOT {}", r.scope),
                vec![format!(
                    "REFUSE \"{id}: outside its scope it says nothing\""
                )],
            ));
        }
        if regulative {
            lines.extend([
                "GIVETH A DEONTIC Party Action".into(),
                format!("{} MEANS", r.name),
            ]);
            let rule = self.deontic(id, b, sym);
            if needs {
                tests.push((r.applies.clone(), rule));
            } else {
                lines.extend(block("", rule, "    "));
            }
        } else {
            let nlg = clean(text(&b["action"]["text"]))
                .replace('\\', "\\\\")
                .replace('%', "\\%")
                .replace(']', "\\]");
            lines.extend(["GIVETH A BOOLEAN".into(), format!("@nlg {nlg}")]);
            let mut parts: Vec<V> = b.get("requirements").cloned().into_iter().collect();
            if !tests.is_empty() || open || scoped {
                lines.push(format!("DECIDE {} IS", r.name));
                tests.push((r.applies.clone(), self.expr(&and(parts), sym)));
            } else {
                if needs {
                    parts.insert(0, named(&r.applies));
                }
                lines.push(format!("DECIDE {} IF", r.name));
                lines.extend(block("", self.expr(&and(parts), sym), "    "));
            }
        }
        if !tests.is_empty() {
            let mut pad = "    ".to_string();
            for (i, (test, then)) in tests.into_iter().enumerate() {
                if i == 0 {
                    lines.push(format!("{pad}IF {test}"));
                } else {
                    lines.push(format!("{pad}ELSE IF {test}"));
                    pad.push_str("     ");
                }
                lines.extend(block("THEN ", then, &pad));
            }
            let otherwise = if open {
                format!(
                    "REFUSE \"{id}: its conditions are an open list, so when they fail it says nothing\""
                )
            } else {
                no.into()
            };
            lines.push(format!("{pad}ELSE {otherwise}"));
        }
        lines.join("\n") + "\n"
    }

    fn sections(&self, sym: &Symbols) -> Lines {
        let source = &self.doc["primary_source"];
        let about = ["title", "same_as", "version_date", "language"]
            .iter()
            .filter_map(|k| source[*k].as_str().filter(|v| !v.is_empty()))
            .collect::<Vec<_>>()
            .join(", ");
        let mut header = comment("Written by panformal's L4 writer (output version 8) for L4 1.6.");
        header.extend(comment(&format!("Source: {about}.")));
        header.extend(comment("Each condition is an ASSUME input that a person or a fact supplies. Nothing is assumed true or false: a rule that needs an input nobody gave stops instead of guessing. WITHIN is a bare number on one timeline; the comment beside it names the unit."));
        let mut metadata = self.doc.clone();
        metadata.as_object_mut().unwrap().shift_remove("statements");
        header.push(model_comment(&metadata));
        let mut sections = vec![header.join("\n")];
        let roles = items(&self.doc["roles"]);
        if !roles.is_empty() || !self.placeholder.is_empty() {
            let mut lines = vec!["§ `Parties`\n".into()];
            for r in roles {
                if !r["source"].is_null() {
                    lines.extend(comment(&format!(
                        "{} is defined in {}",
                        text(&r["label"]),
                        self.note(&r["source"])
                    )));
                }
            }
            lines.push("DECLARE Party IS ONE OF".into());
            for r in roles {
                lines.push(format!("    {}  -- id: {}", self.parties[key(r)], key(r)));
            }
            if !self.placeholder.is_empty() {
                lines.push(format!(
                    "    {}  -- for a rule whose text names no bearer",
                    self.placeholder
                ));
            }
            if roles.iter().any(|r| !r["sub_class_of"].is_null()) {
                lines.push("\nGIVEN `the party` IS A Party\nGIVETH A MAYBE Party\n`kind of` `the party` MEANS\n    CONSIDER `the party`".into());
                for r in roles {
                    if let Some(p) = r["sub_class_of"].as_str() {
                        lines.push(format!(
                            "    WHEN {} THEN JUST {}",
                            self.parties[key(r)],
                            self.parties[p]
                        ));
                    }
                }
                lines.push("    OTHERWISE NOTHING".into());
            }
            sections.push(lines.join("\n"));
        }
        if !self.doc["terms"].is_null() {
            let mut lines =
                vec!["§ `Terms`\n\n-- L4 has no defined terms, so they are listed here.".into()];
            for t in items(&self.doc["terms"]) {
                lines.extend(comment(&format!("“{}” (id {})", text(&t["label"]), key(t))));
                for (k, label) in [("is_defined_by", "defined in"), ("source", "used in")] {
                    if !t[k].is_null() {
                        lines.extend(wrapped(&format!("{label} {}", self.note(&t[k])), "  "));
                    }
                }
            }
            sections.push(lines.join("\n"));
        }
        if !sym.actions.is_empty() {
            sections.push(format!(
                "§ `Actions`\n\nDECLARE Action IS ONE OF\n    {}",
                sym.actions.join("\n    ")
            ));
        }
        if !sym.inputs.is_empty() {
            let mut lines = vec!["§ `Inputs`".into()];
            for input in &sym.inputs {
                lines.push(String::new());
                for q in &input.quotes {
                    lines.extend(comment(q));
                }
                let desc = match input.kind.as_str() {
                    "fact" => "fact: a supplied fact decides it".to_string(),
                    "judgement" => "judgement: an open-textured standard a person decides".into(),
                    _ => {
                        let id = input.target.as_str();
                        let name = if let Some(outer) = self.unwritten.get(id) {
                            format!(
                                "{id}, a reading of {} that is not carried",
                                self.rules[outer].name
                            )
                        } else if let Some(outer) = self.outer.get(id) {
                            self.rules[outer].name.clone()
                        } else {
                            id.into()
                        };
                        format!("reference: decided by {name}")
                    }
                };
                lines.push(format!(
                    "@desc {}\nASSUME {} IS A BOOLEAN",
                    clean(&desc),
                    input.name
                ));
            }
            sections.push(lines.join("\n"));
        }
        sections
    }
}

fn named(name: &str) -> V {
    json!({"op":"name","name":name})
}
fn and(parts: Vec<V>) -> V {
    if parts.is_empty() {
        named("TRUE")
    } else {
        json!({"op":"and","formulas":parts})
    }
}

pub fn write(doc: &V) -> Written {
    let mut symbols = Symbols::default();
    let ctx = Context::new(doc, &mut symbols.names);
    let fragments: Vec<(String, String)> = items(&doc["statements"])
        .iter()
        .map(|s| (key(s).into(), ctx.statement(s, &mut symbols)))
        .collect();
    let mut sections = ctx.sections(&symbols);
    sections.extend(
        fragments
            .iter()
            .map(|(_, s)| s.trim_end_matches('\n').to_string()),
    );
    Written {
        text: sections.join("\n\n") + "\n",
        fragments,
    }
}
