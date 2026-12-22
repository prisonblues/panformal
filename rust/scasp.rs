//! s(CASP) 2.0.2 writer. Output version 7.
use super::{Written, model::*};
use indexmap::IndexMap;
use regex::Regex;
use serde_json::{Value as V, json};
use std::{
    collections::{HashMap, HashSet, VecDeque},
    fmt::Write,
    sync::LazyLock,
};
use unicode_normalization::UnicodeNormalization;

type Lines = Vec<String>;
fn mangled(s: &str) -> bool {
    static RE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^[cdn]?_|_[+-]?\d[^_]*$").unwrap());
    RE.is_match(s)
}
fn atom(s: &str) -> String {
    let mut out = String::from("'");
    for c in s.chars() {
        if matches!(c, '\'' | '\\') {
            out.push('\\');
            out.push(c);
        } else if super::invisible(c) {
            write!(out, "\\x{:X}\\", c as u32).unwrap();
        } else {
            out.push(c);
        }
    }
    out.push('\'');
    out
}
fn quoted(s: &str) -> String {
    if mangled(s) {
        format!("padded({})", atom(&format!(" {s} ")))
    } else {
        atom(s)
    }
}
fn spell(s: &str) -> String {
    static AT: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"@\(([A-Z_])").unwrap());
    static BRACE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"\{\{(\s*[A-Z_])").unwrap());
    let s = s.replace('~', "(tilde)");
    let s = AT.replace_all(&s, "@ ($1");
    let s = BRACE.replace_all(&s, "{ {$1");
    if mangled(&s) {
        format!(" {s} ")
    } else {
        s.into_owned()
    }
}
fn pred(head: &str, words: &str) -> String {
    format!("#pred {head} :: {}.", atom(&spell(words)))
}
fn comment(s: &str) -> String {
    format!(
        "% {}",
        s.replace(
            |c: char| c.is_control() || matches!(c, '\u{2028}' | '\u{2029}'),
            " "
        )
    )
    .trim_end()
    .into()
}
fn slug(s: &str) -> String {
    let ascii = s
        .nfkd()
        .filter(|c| c.is_ascii())
        .collect::<String>()
        .to_ascii_lowercase();
    let mut name = String::new();
    for word in ascii
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|s| !s.is_empty())
    {
        if !name.is_empty() {
            if name.len() + 1 + word.len() > 48 {
                break;
            }
            name.push('_');
        }
        name.push_str(&word[..word.len().min(48)]);
    }
    while let Some(i) = name.rfind('_') {
        if !name.as_bytes()[i + 1].is_ascii_digit() {
            break;
        }
        name.remove(i);
    }
    if name.is_empty() {
        return "condition".into();
    }
    if !name.as_bytes()[0].is_ascii_lowercase()
        || matches!(name.as_bytes(), [b'c' | b'd' | b'n' | b'o', b'_', ..])
    {
        name.insert(0, 'c');
    }
    name
}
fn clause(h: &str, parts: &[String]) -> String {
    if parts.is_empty() {
        format!("{h}.")
    } else {
        format!("{h} :- {}.", parts.join(", "))
    }
}
fn kind(s: &V) -> &str {
    s["modality"].as_str().unwrap_or("constitutive")
}
fn ids(s: &V) -> impl Iterator<Item = &str> {
    items(&s["alternatives"])
        .iter()
        .map(|a| key(&a["statement"]))
}
fn label(s: &V) -> String {
    let id = key(s);
    match text(&s["source"]["ref_id"]) {
        "" => id.into(),
        r => format!("{id} ({r})"),
    }
}
fn input_kind(v: &V) -> &str {
    match text(&v["kind"]) {
        "holds" => "reference",
        k => k,
    }
}
type Input<'a> = (&'a str, &'a str, &'a str);
fn input(v: &V) -> Input<'_> {
    (input_kind(v), text(&v["rel"]), text(&v["target"]))
}

#[derive(Default)]
struct Context<'a> {
    src: &'a str,
    taken: HashSet<String>,
    party: HashMap<&'a str, String>,
    words: HashMap<&'a str, &'a str>,
    terms: HashMap<&'a str, String>,
    names: HashMap<&'a str, String>,
    body: IndexMap<&'a str, &'a V>,
    parent: HashMap<&'a str, &'a str>,
    inputs: IndexMap<Input<'a>, (String, &'a V)>,
    overrides: HashMap<&'a str, Vec<&'a str>>,
    conflicts: HashSet<(&'a str, &'a str)>,
    excepting: HashSet<&'a str>,
}
impl<'a> Context<'a> {
    fn claim(&mut self, s: &str, is_input: bool) -> String {
        let base = if is_input {
            slug(s)
        } else {
            s.replace('_', "-")
        };
        let sep = if is_input { "_v" } else { "-" };
        let mut name = base.clone();
        let mut i = 1;
        while !self.taken.insert(name.clone()) {
            i += 1;
            name = format!("{base}{sep}{i}");
        }
        if name.as_bytes()[0].is_ascii_lowercase()
            && name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
        {
            name
        } else {
            atom(&name)
        }
    }
    fn inputs(&mut self, v: &'a V) {
        if v["op"] == "atom" && !self.inputs.contains_key(&input(v)) {
            let name = self.claim(text(&v["rel"]), true);
            self.inputs.insert(input(v), (name, v));
        }
        for child in items(&v["formulas"]) {
            self.inputs(child);
        }
    }
    fn claim_statement(&mut self, s: &'a V) {
        let id = key(s);
        let a = self.claim(id, false);
        self.names.insert(id, a);
        self.body.insert(id, s);
        for alt in items(&s["alternatives"]) {
            self.parent.insert(key(&alt["statement"]), id);
            self.claim_statement(&alt["statement"]);
        }
        for k in ["scope", "if", "requirements"] {
            self.inputs(&s[k]);
        }
    }
    fn new(doc: &'a V) -> Self {
        let mut ctx = Self {
            src: text(&doc["primary_source"]["same_as"]),
            ..Default::default()
        };
        ctx.taken.insert("unstated".into());
        ctx.party.insert("", "unstated".into());
        ctx.words.insert("", "no stated party");
        for r in items(&doc["roles"]) {
            let a = ctx.claim(key(r), false);
            ctx.party.insert(key(r), a);
            ctx.words.insert(key(r), text(&r["label"]));
        }
        for t in items(&doc["terms"]) {
            let a = ctx.claim(key(t), false);
            ctx.terms.insert(key(t), a);
        }
        for s in items(&doc["statements"]) {
            ctx.claim_statement(s);
        }
        let mut edges: HashMap<&str, Vec<&str>> = HashMap::new();
        let mut made = vec![];
        for (&id, &s) in &ctx.body {
            edges.entry(id).or_default().extend(ids(s));
            for r in items(&s["relations"]) {
                let t = text(&r["target"]);
                if !ctx.body.contains_key(t) {
                    continue;
                }
                if r["type"] == "override" {
                    made.push((id, t));
                    for b in std::iter::once(t).chain(ids(ctx.body[t])) {
                        edges.entry(b).or_default().push(id);
                    }
                } else if ctx.breachable(t) {
                    edges.entry(id).or_default().push(t);
                }
            }
        }
        let groups = super::graph::components(ctx.body.keys().copied(), &edges);
        for (id, t) in made {
            if std::iter::once(t)
                .chain(ids(ctx.body[t]))
                .any(|b| groups[b] == groups[id])
            {
                ctx.conflicts.insert((id, t));
            } else {
                ctx.overrides.entry(t).or_default().push(id);
                ctx.excepting.insert(id);
                ctx.excepting.extend(ids(ctx.body[id]));
            }
        }
        ctx
    }
    fn breachable(&self, id: &str) -> bool {
        self.body.get(id).is_some_and(|s| {
            matches!(kind(s), "obligation" | "prohibition" | "right")
                || ids(s).any(|a| self.breachable(a))
        })
    }
    fn blocked(&self, id: &str) -> bool {
        self.overrides.contains_key(id)
            || self
                .parent
                .get(id)
                .is_some_and(|p| self.overrides.contains_key(p))
    }
    fn source(&self, l: &V, lines: &mut Lines) {
        if l.is_null() {
            return;
        }
        let src = text(&l["system_source"]);
        let mut head = text(&l["ref_id"]).to_string();
        if src != self.src {
            if !head.is_empty() {
                head.push_str(", ");
            }
            head.push_str(src);
        }
        if let Some(q) = l["quote"].as_str() {
            if !head.is_empty() {
                head.push_str(": ");
            }
            write!(head, "\"{q}\"").unwrap();
            if let Some(prefix) = l["prefix"].as_str() {
                write!(head, " (after \"{prefix}\")").unwrap();
            }
        }
        lines.push(comment(if head.is_empty() { src } else { &head }));
    }
    fn header(&self, s: &V, role: &str) -> Lines {
        let k = if s["alternatives"].is_null() {
            kind(s)
        } else {
            "ambiguous"
        };
        let mut out = vec![comment(&format!("{}: {k}{role}", key(s)))];
        self.source(&s["source"], &mut out);
        if let Some(j) = s["jurisdiction"].as_str() {
            out.push(comment(&format!("Jurisdiction: {j}")));
        }
        out
    }
    fn trigger(&self, s: &V) -> (V, Lines) {
        let mut notes = vec![];
        let mut breaches = vec![];
        for r in items(&s["relations"]) {
            if r["type"] != "reparation" {
                continue;
            }
            let t = text(&r["target"]);
            if self.breachable(t) {
                let h = format!("breached({})", self.names[t]);
                breaches.push(json!({"op":"literal","true":h,"false":format!("-{h}")}));
            } else {
                let why = if self.body.contains_key(t) {
                    "not a duty or right"
                } else {
                    "outside this document"
                };
                notes.push(comment(&format!(
                    "Repairs {t}, which is {why}: no breach to apply on."
                )));
            }
        }
        let own = &s["if"];
        let breach = if breaches.len() > 1 {
            json!({"op":"or","formulas":breaches})
        } else {
            breaches.pop().unwrap_or(V::Null)
        };
        let root = if own.is_null() {
            breach
        } else if breach.is_null() {
            own.clone()
        } else {
            json!({"op":"and","formulas":[own,breach]})
        };
        (root, notes)
    }
    fn exceptions(&self, id: &str, out: &mut Lines) {
        if let Some(over) = self.overrides.get(id) {
            let a = &self.names[id];
            let mut parts = vec![];
            for o in over {
                let e = format!("exception({})", self.names[o]);
                out.push(format!("ab({a}) :- {e}."));
                parts.push(format!("-{e}"));
            }
            out.push(clause(&format!("-ab({a})"), &parts));
        }
    }
    fn data(&self, s: &V, a: &str, out: &mut Lines) {
        out.push(format!("statement({a}, {}).", kind(s)));
        if let Some(t) = s["description"].as_str() {
            out.push(format!("description({a}, {}).", quoted(t)));
        }
        if s["modality"].is_null()
            && let Some(t) = s["bearer"].as_str()
        {
            out.push(format!("bearer({a}, {}).", self.party[t]));
        }
        if let Some(t) = s["paraphrase"].as_str() {
            out.push(format!("as_drafted({a}, {}).", quoted(t)));
        }
        if let Some(kind) = s["presumption"]["kind"].as_str() {
            self.source(&s["presumption"]["source"], out);
            out.push(format!("presumption({a}, {kind})."));
        }
        if let Some(t) = s["presumption"]["burden"].as_str() {
            out.push(format!("burden({a}, {}).", self.party[t]));
        }
        if let Some(t) = s["auxiliary_party"].as_str() {
            out.push(format!("owed_to({a}, {}).", self.party[t]));
        }
        for k in ["action", "object"] {
            if let Some(t) = s[k]["text"].as_str() {
                self.source(&s[k]["source"], out);
                out.push(format!("{k}({a}, {}).", quoted(t)));
            }
        }
        for (j, t) in items(&s["times"]).iter().enumerate() {
            self.source(&t["source"], out);
            let i = j + 1;
            out.push(format!(
                "time({a}, {i}, {}, {}).",
                text(&t["kind"]),
                quoted(text(&t["paraphrase"]))
            ));
            let d = &t["duration"];
            let c = t["comparator"].as_str().map(quoted);
            if !d.is_null() {
                out.push(format!(
                    "time_bound({a}, {i}, {}, {}, {}).",
                    d["numeric_duration"],
                    text(&d["unit_type"]),
                    c.as_deref().unwrap_or("none")
                ));
            } else if let Some(c) = c {
                out.push(format!("time_comparator({a}, {i}, {c})."));
            }
            for (field, k) in [
                ("runs_from", "has_beginning"),
                ("convention", "conforms_to"),
                ("qualifier", "qualifier"),
                ("beginning", "beginnings"),
                ("date", "date"),
                ("bound_reason", "comment"),
            ] {
                for (n, event) in items(&t[k]["events"]).iter().enumerate() {
                    out.push(format!(
                        "time_beginning({a}, {i}, {}, {}, {}).",
                        text(&t[k]["op"]),
                        n + 1,
                        quoted(text(event))
                    ));
                }
                if let Some(value) = t[k].as_str() {
                    let term = if k == "date" {
                        format!(
                            "date({})",
                            value
                                .split('-')
                                .map(|s| s.parse::<u32>().unwrap().to_string())
                                .collect::<Vec<_>>()
                                .join(", ")
                        )
                    } else {
                        quoted(value)
                    };
                    out.push(format!("time_{field}({a}, {i}, {term})."));
                }
            }
        }
    }
    fn relations(&self, s: &V, out: &mut Lines) {
        let id = key(s);
        let a = &self.names[id];
        for r in items(&s["relations"]) {
            let t = text(&r["target"]);
            let k = text(&r["type"]);
            self.source(&r["source"], out);
            out.push(format!(
                "relation({a}, {k}, {}, {}).",
                quoted(t),
                if r["inferred"] == true {
                    "inferred"
                } else {
                    "text"
                }
            ));
            if k == "override" {
                if !self.body.contains_key(t) {
                    out.push(comment(&format!(
                        "{t} is outside this document: no exception is made."
                    )));
                } else if self.conflicts.contains(&(id, t)) {
                    let b = &self.names[t];
                    out.push(comment(
                        "The overrides form a cycle: a conflict, left unresolved.",
                    ));
                    out.push(format!("conflict({b}, {a}) :- applies({b}), applies({a})."));
                } else {
                    out.push(comment(&format!("An exception to {t}: see exception/1.")));
                }
            }
        }
    }
    fn single(&self, s: &V, role: &str) -> Lines {
        let id = key(s);
        let a = &self.names[id];
        let k = kind(s);
        let label = label(s);
        let mut lines = self.header(s, role);
        self.data(s, a, &mut lines);
        let who = self.words[text(&s["bearer"])];
        let mut content = text(&s["action"]["text"]).to_string();
        if let Some(obj) = s["object"]["text"].as_str() {
            write!(content, ": {obj}").unwrap();
        }
        if k == "constitutive" {
            lines.push(pred(
                &format!("applies({a})"),
                &format!("{label} holds: {content}"),
            ));
        } else {
            let (verb, modal) = match k {
                "obligation" => ("must", "is obliged to"),
                "prohibition" => ("must_not", "is forbidden to"),
                "permission" => ("may", "is permitted to"),
                _ => ("entitled", "is entitled to"),
            };
            let head = format!("{verb}({}, {a})", self.party[text(&s["bearer"])]);
            let mut words = format!("{who} {modal} {content}");
            if let Some(owed) = s["auxiliary_party"].as_str() {
                write!(words, " (owed to {})", self.words[owed]).unwrap();
            }
            lines.push(pred(&format!("applies({a})"), &format!("{label} applies")));
            lines.push(pred(&head, &words));
            lines.push(format!("{head} :- applies({a})."));
        }
        let (trigger, notes) = self.trigger(s);
        let exc = self.excepting.contains(id);
        let closed = s["closed"] == true;
        let mut tree = Tree {
            a,
            inputs: &self.inputs,
            numbers: HashMap::new(),
            counts: HashMap::new(),
            queue: VecDeque::new(),
            done: HashSet::new(),
        };
        let mut guard = vec![];
        if let Some(p) = self.parent.get(id) {
            guard.push(format!("reading({}, {a})", self.names[p]));
        }
        let mut conditions = vec![];
        for (name, node, both) in [
            ("in_scope", &s["scope"], exc),
            ("met", &trigger, closed || exc),
        ] {
            if node.is_null() {
                continue;
            }
            let h = format!("{name}({a})");
            tree.want(h.clone(), node, true, "cond");
            if both {
                tree.want(h.clone(), node, false, "cond");
            }
            conditions.push(h);
        }
        let required = !s["requirements"].is_null();
        if required {
            for sign in [true, false] {
                tree.want(
                    format!("requirements_met({a})"),
                    &s["requirements"],
                    sign,
                    "req",
                );
            }
        }
        let blockers: Lines = std::iter::once(id)
            .chain(self.parent.get(id).copied())
            .filter(|b| self.overrides.contains_key(b))
            .map(|b| format!("ab({})", self.names[b]))
            .collect();
        let mut body = guard.clone();
        body.extend(conditions.clone());
        if required && k == "constitutive" {
            body.push(format!("requirements_met({a})"));
        }
        body.extend(blockers.iter().map(|x| format!("-{x}")));
        let mut rules = vec![clause(&format!("applies({a})"), &body)];
        let guarded = |h: String, v: String| {
            let mut parts = guard.clone();
            parts.push(v);
            clause(&h, &parts)
        };
        for b in &blockers {
            rules.push(guarded(format!("-applies({a})"), b.clone()));
        }
        if closed && !trigger.is_null() {
            let mut scope = guard.clone();
            if !s["scope"].is_null() {
                scope.push(format!("in_scope({a})"));
            }
            scope.push(format!("-met({a})"));
            rules.push(clause(&format!("-applies({a})"), &scope));
            if k == "constitutive" && required {
                scope.pop();
                scope.push(format!("-requirements_met({a})"));
                rules.push(clause(&format!("-applies({a})"), &scope));
            }
        }
        self.exceptions(id, &mut rules);
        if exc {
            let mut parts = guard.clone();
            parts.extend(conditions.clone());
            parts.extend(blockers.iter().map(|x| format!("-{x}")));
            rules.push(clause(&format!("exception({a})"), &parts));
            for c in conditions {
                rules.push(guarded(format!("-exception({a})"), format!("-{c}")));
            }
            for b in &blockers {
                rules.push(guarded(format!("-exception({a})"), b.clone()));
            }
            if let Some(p) = self.parent.get(id) {
                for sibling in ids(self.body[p]).filter(|&k| k != id) {
                    rules.push(format!(
                        "-exception({a}) :- reading({}, {}).",
                        self.names[p], self.names[sibling]
                    ));
                }
            }
        }
        let clauses = tree.compile();
        let heads: HashSet<_> = clauses
            .iter()
            .map(|s| s.trim_start_matches('-').split('(').next().unwrap())
            .collect();
        let spelt = spell(&label);
        for (name, words) in [
            ("in_scope", format!("the scope of {label} holds")),
            ("met", format!("the conditions of {label} are met")),
            (
                "cond",
                format!("part @(N) of the conditions of {spelt} is met"),
            ),
            ("requirements_met", format!("what {label} requires is met")),
            ("req", format!("part @(N) of what {spelt} requires is met")),
        ] {
            if !heads.contains(name) {
                continue;
            }
            if matches!(name, "cond" | "req") {
                lines.push(format!("#pred {name}({a}, N) :: {}.", atom(&words)));
            } else {
                lines.push(pred(&format!("{name}({a})"), &words));
            }
        }
        if self.overrides.contains_key(id) {
            lines.push(pred(
                &format!("ab({a})"),
                &format!("an exception to {label} applies"),
            ));
        }
        if exc {
            lines.push(pred(
                &format!("exception({a})"),
                &format!("the exception in {label} applies"),
            ));
        }
        if self.breachable(id) {
            lines.push(pred(
                &format!("breached({a})"),
                &format!("{label} is breached"),
            ));
            let words = if k == "right" {
                format!("the right in {label} has been honoured")
            } else {
                format!("{who} has done this, as and when {label} says: {content}")
            };
            lines.push(pred(&format!("performed({a})"), &words));
            let mut done = format!("performed({a})");
            let mut undone = format!("-{done}");
            if k == "prohibition" {
                std::mem::swap(&mut done, &mut undone);
            }
            rules.push(format!("breached({a}) :- applies({a}), {undone}."));
            if k != "prohibition" && required {
                rules.push(format!(
                    "breached({a}) :- applies({a}), -requirements_met({a})."
                ));
                rules.push(format!("-breached({a}) :- {done}, requirements_met({a})."));
            } else {
                rules.push(format!("-breached({a}) :- {done}."));
            }
            if closed || self.blocked(id) {
                rules.push(format!("-breached({a}) :- -applies({a})."));
            }
        }
        lines.extend(notes);
        lines.extend(rules);
        lines.extend(clauses);
        self.relations(s, &mut lines);
        lines
    }

    fn ambiguous(&self, s: &V) -> Lines {
        let id = key(s);
        let p = &self.names[id];
        let label = label(s);
        let alts = items(&s["alternatives"]);
        let names: Vec<_> = ids(s).map(|r| &self.names[r]).collect();
        let mut lines = self.header(s, ", with alternative readings");
        lines.push(comment(&format!(
            "Choose a reading with the fact choose(reading({p}, R))."
        )));
        for r in &names {
            lines.push(format!("reading({p}, {r}) :- choose(reading({p}, {r}))."));
        }
        let primary = names[alts.iter().position(|v| v["primary"] == true).unwrap()];
        lines.push(format!(
            "reading({p}, {primary}) :- choose(primary_readings), not reading_chosen({p})."
        ));
        for r in &names {
            if *r != primary {
                lines.push(format!("reading_chosen({p}) :- choose(reading({p}, {r}))."));
            }
        }
        for (i, r) in names.iter().enumerate() {
            for other in &names[i + 1..] {
                lines.push(format!(":- reading({p}, {r}), reading({p}, {other})."));
            }
        }
        let q = text(&s["question"]);
        for (i, (r, alt)) in names.iter().zip(alts).enumerate() {
            let role = if alt["primary"] == true {
                "primary"
            } else {
                "alternative"
            };
            let answer = text(&alt["answer"]);
            let rid = format!("r{}", i + 1);
            lines.push(format!(
                "reading_of({p}, {r}, {role}, '{rid}', {}, {}).",
                quoted(q),
                quoted(answer)
            ));
            lines.push(pred(
                &format!("reading({p}, {r})"),
                &format!("the reading {rid} of {label} is used. {q} {answer}"),
            ));
        }
        lines.push(pred(&format!("applies({p})"), &format!("{label} applies")));
        if self.overrides.contains_key(id) {
            lines.push(pred(
                &format!("ab({p})"),
                &format!("an exception to {label} applies, whichever reading is used"),
            ));
        }
        if self.excepting.contains(id) {
            lines.push(pred(
                &format!("exception({p})"),
                &format!("the exception in {label} applies"),
            ));
        }
        self.exceptions(id, &mut lines);
        if self.excepting.contains(id) {
            let mut neg = vec![];
            for r in &names {
                lines.push(format!("exception({p}) :- exception({r})."));
                neg.push(format!("-exception({r})"));
            }
            lines.push(clause(&format!("-exception({p})"), &neg));
        }
        for (r, k) in names.iter().zip(ids(s)) {
            lines.push(format!("applies({p}) :- applies({r})."));
            if self.body[k]["closed"] == true || self.blocked(k) {
                lines.push(format!("-applies({p}) :- -applies({r})."));
            }
            if self.breachable(k) {
                lines.push(format!("breached({p}) :- breached({r})."));
                lines.push(format!("-breached({p}) :- -breached({r})."));
            }
        }
        self.relations(s, &mut lines);
        for alt in alts {
            lines.push(String::new());
            lines.extend(self.single(
                &alt["statement"],
                if alt["primary"] == true {
                    " (the primary reading)"
                } else {
                    " (an alternative reading)"
                },
            ));
        }
        lines
    }
}

// Each compound expression has one auxiliary predicate. Emit requested positive
// and negative clauses breadth first, retaining one-member junction markers.
type Request<'a> = (String, &'a V, bool, &'static str);
struct Tree<'a> {
    a: &'a str,
    inputs: &'a IndexMap<Input<'a>, (String, &'a V)>,
    numbers: HashMap<*const V, String>,
    counts: HashMap<&'static str, usize>,
    queue: VecDeque<Request<'a>>,
    done: HashSet<(String, bool)>,
}
impl<'a> Tree<'a> {
    fn want(&mut self, h: String, node: &'a V, positive: bool, aux: &'static str) {
        if self.done.insert((h.clone(), positive)) {
            self.queue.push_back((h, node, positive, aux));
        }
    }
    fn literal(&mut self, v: &'a V, pos: bool, aux: &'static str) -> String {
        let sign = if pos { "" } else { "-" };
        match text(&v["op"]) {
            "atom" => return format!("{sign}{}({})", input_kind(v), self.inputs[&input(v)].0),
            "literal" => return text(&v[if pos { "true" } else { "false" }]).into(),
            "neg" if v["formulas"][0]["op"] != "neg" => {
                return self.literal(&v["formulas"][0], !pos, aux);
            }
            _ => (),
        }
        let (node, positive) = if v["op"] == "neg" {
            (&v["formulas"][0], !pos)
        } else {
            (v, pos)
        };
        let h = self
            .numbers
            .entry(node as *const V)
            .or_insert_with(|| {
                let n = self.counts.entry(aux).or_default();
                *n += 1;
                format!("{aux}({}, {n})", self.a)
            })
            .clone();
        self.want(h.clone(), node, positive, aux);
        if positive { h } else { format!("-{h}") }
    }
    fn compile(&mut self) -> Lines {
        let mut marked = HashSet::new();
        let mut lines = vec![];
        while let Some((head, v, pos, aux)) = self.queue.pop_front() {
            let signed = if pos {
                head.clone()
            } else {
                format!("-{head}")
            };
            let op = text(&v["op"]);
            if matches!(op, "and" | "or" | "xor") {
                let children = items(&v["formulas"]);
                if children.len() == 1 && marked.insert(head.clone()) {
                    lines.push(format!("one_member({head}, {op})."));
                }
                if op == "xor" {
                    if pos {
                        for i in 0..children.len() {
                            let parts: Lines = children
                                .iter()
                                .enumerate()
                                .map(|(j, c)| self.literal(c, j == i, aux))
                                .collect();
                            lines.push(clause(&signed, &parts));
                        }
                    } else {
                        let all_false: Lines = children
                            .iter()
                            .map(|c| self.literal(c, false, aux))
                            .collect();
                        lines.push(clause(&signed, &all_false));
                        for i in 0..children.len() {
                            for j in (i + 1)..children.len() {
                                let pair = vec![
                                    self.literal(&children[i], true, aux),
                                    self.literal(&children[j], true, aux),
                                ];
                                lines.push(clause(&signed, &pair));
                            }
                        }
                    }
                } else {
                    let parts: Lines = children.iter().map(|c| self.literal(c, pos, aux)).collect();
                    if (op == "and") == pos {
                        lines.push(clause(&signed, &parts));
                    } else {
                        for part in parts {
                            lines.push(clause(&signed, &[part]));
                        }
                    }
                }
            } else {
                lines.push(clause(&signed, &[self.literal(v, pos, aux)]));
            }
        }
        lines
    }
}

pub fn write(doc: &V) -> Written {
    let ctx = Context::new(doc);
    let source = &doc["primary_source"];
    let mut header=vec![
    "% s(CASP) program generated by panformal's s(CASP) writer (output version 7). Do not edit.".into(),
    comment(&format!("Source: {}",source["title"].as_str().unwrap_or(ctx.src))),
    "%".into(),"% A model of one reading of the source text, not the law itself. Quotes and".into(),
    "% provenance are in comments; the words of each rule are in its #pred text.".into(),"%".into(),include_str!("scasp-usage.txt").into()
 ];
    for (k, v) in source.as_object().unwrap() {
        header.push(format!("source({k}, {}).", quoted(text(v))));
    }
    let mut roles = vec![];
    for r in items(&doc["roles"]) {
        let a = &ctx.party[key(r)];
        ctx.source(&r["source"], &mut roles);
        roles.push(format!(
            "party({a}, {}, {}).",
            quoted(key(r)),
            quoted(text(&r["label"]))
        ));
        if let Some(p) = r["sub_class_of"].as_str() {
            roles.push(format!("kind_of({a}, {}).", ctx.party[p]));
        }
    }
    let mut terms = vec![];
    for t in items(&doc["terms"]) {
        for (field, label) in [("is_defined_by", "Defined in"), ("source", "Used in")] {
            let mut notes = vec![];
            ctx.source(&t[field], &mut notes);
            if let Some(s) = notes.first() {
                terms.push(comment(&format!(
                    "{label} {}",
                    s.strip_prefix("% ").unwrap_or("")
                )));
            }
        }
        terms.push(format!(
            "term({}, {}, {}).",
            ctx.terms[key(t)],
            quoted(key(t)),
            quoted(text(&t["label"]))
        ));
    }
    let mut inputs = vec![];
    for ((k, rel, target), (name, v)) in &ctx.inputs {
        ctx.source(&v["source"], &mut inputs);
        inputs.push(format!("input({k}, {name}, {}).", quoted(rel)));
        let note = match *k {
            "judgement" => " (a judgement a person makes)".into(),
            "reference" => {
                inputs.push(format!("refers_to({name}, {}).", quoted(target)));
                format!(" (as {target} decides)")
            }
            _ => String::new(),
        };
        inputs.push(pred(&format!("{k}({name})"), &format!("{rel}{note}")));
    }
    let mut sections = vec![
        header.join("\n"),
        roles.join("\n"),
        terms.join("\n"),
        include_str!("scasp-prelude.txt").into(),
        inputs.join("\n"),
    ];
    let mut fragments = vec![];
    for s in items(&doc["statements"]) {
        let lines = if s["alternatives"].is_null() {
            ctx.single(s, "")
        } else {
            ctx.ambiguous(s)
        };
        let part = lines.join("\n");
        fragments.push((key(s).to_owned(), format!("{part}\n")));
        sections.push(part);
    }
    sections.retain(|s| !s.is_empty());
    Written {
        text: sections.join("\n\n") + "\n",
        fragments,
    }
}
