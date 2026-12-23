use super::{Written, model::*};
use serde_json::Value as V;
use std::{
    collections::{HashMap, HashSet},
    fmt::Write,
    sync::LazyLock,
};

static RESERVED: LazyLock<HashSet<&str>> =
    LazyLock::new(|| include_str!("lean-keywords.txt").lines().collect());

fn quote(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for c in s.chars() {
        match c {
            '"' | '\\' => {
                out.push('\\');
                out.push(c);
            }
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            _ if c as u32 <= 0xffff && super::invisible(c) => {
                write!(out, "\\u{:04x}", c as u32).unwrap()
            }
            _ => out.push(c),
        }
    }
    out.push('"');
    out
}

fn opt(v: &V) -> String {
    v.as_str()
        .map_or_else(|| "none".into(), |s| format!("some {}", quote(s)))
}
fn comment(s: &str) -> String {
    s.replace("/-", "/ -").replace("-/", "- /")
}
fn namespace(id: &str) -> String {
    let path = id
        .split_once("://")
        .and_then(|(scheme, rest)| {
            if !scheme.starts_with(|c: char| c.is_ascii_alphabetic())
                || !scheme
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b"+.-".contains(&b))
            {
                return None;
            }
            rest.split_once('/')
                .map(|(_, path)| path.trim_start_matches('/'))
        })
        .filter(|p| !p.is_empty())
        .unwrap_or(id);
    let mut n = path
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|s| !s.is_empty())
        .collect::<Vec<_>>()
        .join("_");
    if n.is_empty() {
        n = "Source".into();
    }
    if n.as_bytes()[0].is_ascii_digit() {
        n.insert_str(0, "Doc_");
    }
    n[..1].make_ascii_uppercase();
    if RESERVED.contains(n.as_str()) {
        n.push('_');
    }
    format!("Panformal.Reading.{n}")
}

struct Writer<'a> {
    source: &'a str,
    names: HashMap<(&'static str, &'a str), String>,
}

impl<'a> Writer<'a> {
    fn new(doc: &'a V) -> Self {
        let mut w = Self {
            source: text(&doc["primary_source"]["same_as"]),
            names: HashMap::new(),
        };
        let mut taken = HashSet::new();
        let mut assign = |space, id: &'a str| {
            let mut base = id.replace(['-', '.'], "_");
            if RESERVED.contains(base.as_str()) {
                base.push('_');
            }
            let mut name = base.clone();
            let mut i = 1;
            while !taken.insert(name.clone()) {
                i += 1;
                name = format!("{base}_{i}");
            }
            w.names.insert((space, id), name);
        };
        for space in ["roles", "terms", "statements"] {
            for value in items(&doc[space]) {
                assign(space, key(value));
                for alt in items(&value["alternatives"]) {
                    assign(space, key(&alt["statement"]));
                }
            }
        }
        w
    }

    fn name<'b>(&'b self, space: &'b str, id: &'b str) -> &'b str {
        &self.names[&(space, id)]
    }

    fn has_link_fields(&self, v: &V) -> bool {
        text(&v["system_source"]) != self.source
            || !v["ref_id"].is_null()
            || !v["quote"].is_null()
            || !v["prefix"].is_null()
    }

    fn source_link(&self, v: &V) -> String {
        let mut fields = vec![];
        let system = text(&v["system_source"]);
        if system != self.source {
            fields.push(format!("source := some {}", quote(system)));
        }
        if let Some(r) = v["ref_id"].as_str() {
            fields.push(format!("ref := some {}", quote(r)));
        }
        if let Some(q) = v["quote"].as_str() {
            fields.push(format!("quote := some {}", quote(q)));
        }
        if let Some(p) = v["prefix"].as_str() {
            fields.push(format!("quotePrefix := some {}", quote(p)));
        }
        if fields.is_empty() {
            "{}".into()
        } else {
            format!("{{ {} }}", fields.join(", "))
        }
    }

    fn condition(&self, v: &V, pad: &str, out: &mut String) {
        let op = text(&v["op"]);
        if op == "atom" {
            let kind = text(&v["kind"]);
            let name = if kind == "holds" { "reference" } else { kind };
            let mut code = format!(".{name} {}", quote(text(&v["rel"])));
            if kind == "holds" {
                write!(code, " {}", quote(text(&v["target"]))).unwrap();
            }
            if !v["source"].is_null() {
                write!(
                    out,
                    "{pad}.sourced {}\n{pad}  ({code})",
                    self.source_link(&v["source"])
                )
                .unwrap();
            } else {
                write!(out, "{pad}{code}").unwrap();
            }
            return;
        }
        if op == "neg" {
            write!(out, "{pad}.not (").unwrap();
        } else {
            write!(out, "{pad}.{op} [").unwrap();
        }
        let inner = format!("{pad}  ");
        for (i, child) in items(&v["formulas"]).iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push('\n');
            self.condition(child, &inner, out);
        }
        out.push(if op == "neg" { ')' } else { ']' });
    }

    fn list(
        &self,
        out: &mut String,
        label: &str,
        values: &V,
        render: impl Fn(usize, &V) -> Vec<String>,
    ) {
        write!(out, "\n  {label} := [").unwrap();
        for (i, v) in items(values).iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push('\n');
            write!(out, "    {{ {} }}", render(i + 1, v).join(",\n      ")).unwrap();
        }
        out.push(']');
    }

    fn single(&self, s: &V) -> String {
        let mut out = format!(
            "def {} : Statement where\n  id := {}",
            self.name("statements", key(s)),
            quote(key(s)),
        );
        if let Some(desc) = s["description"].as_str() {
            write!(out, "\n  description := some {}", quote(desc)).unwrap();
        }
        write!(
            out,
            "\n  kind := .{}\n  asDrafted := {}",
            s["modality"].as_str().unwrap_or("constitutive"),
            opt(&s["paraphrase"])
        )
        .unwrap();
        if let Some(kind) = s["presumption"]["kind"].as_str() {
            write!(out, "\n  presumption := some {{ kind := .{kind}").unwrap();
            if let Some(p) = s["presumption"]["burden"].as_str() {
                write!(out, ", burden := some {}", self.name("roles", p)).unwrap();
            }
            let source = &s["presumption"]["source"];
            if !source.is_null() {
                write!(out, ", source := some {}", self.source_link(source)).unwrap();
            }
            out.push_str(" }");
        }
        for (field, label) in [("bearer", "bearer"), ("auxiliary_party", "counterparty")] {
            let val = s[field].as_str().map_or_else(
                || "none".into(),
                |p| format!("some {}", self.name("roles", p)),
            );
            write!(out, "\n  {label} := {val}").unwrap();
        }
        for (field, source_field) in [("action", "actionSource"), ("object", "objectSource")] {
            let value = &s[field]["text"];
            let expr = if field == "action" {
                quote(text(value))
            } else {
                opt(value)
            };
            write!(out, "\n  {field} := {expr}").unwrap();
            if !s[field]["source"].is_null() {
                write!(
                    out,
                    "\n  {source_field} := some {}",
                    self.source_link(&s[field]["source"])
                )
                .unwrap();
            }
        }
        for (field, label) in [
            ("scope", "scope"),
            ("if", "conditions"),
            ("requirements", "requirements"),
        ] {
            if field == "scope" && s[field].is_null() {
                continue;
            }
            write!(out, "\n  {label} := ").unwrap();
            if s[field].is_null() {
                out.push_str("none");
            } else {
                out.push_str("some (\n");
                self.condition(&s[field], "    ", &mut out);
                out.push(')');
            }
            if field == "if" {
                write!(out, "\n  conditionsClosed := {}", s["closed"] == true).unwrap();
            }
        }
        self.list(&mut out, "timing", &s["times"], |_, v| {
            let mut fields = time_fields(v);
            if !v["source"].is_null() {
                fields.push(format!("source := some {}", self.source_link(&v["source"])));
            }
            fields
        });
        self.list(&mut out, "relations", &s["relations"], |_, v| {
            let mut fields = vec![
                format!(
                    "type := .{}",
                    if v["type"] == "override" {
                        "overrides"
                    } else {
                        "reparation"
                    }
                ),
                format!("target := {}", quote(text(&v["target"]))),
                format!(
                    "basis := .{}",
                    if v["inferred"] == true {
                        "inferred"
                    } else {
                        "text"
                    }
                ),
            ];
            if !v["source"].is_null() {
                fields.push(format!("source := some {}", self.source_link(&v["source"])));
            }
            fields
        });
        if self.has_link_fields(&s["source"]) {
            write!(out, "\n  source := some {}", self.source_link(&s["source"])).unwrap();
        }
        if let Some(j) = s["jurisdiction"].as_str() {
            write!(out, "\n  jurisdiction := some {}", quote(j)).unwrap();
        }
        out
    }

    fn statement(&self, s: &V) -> String {
        if s["alternatives"].is_null() {
            return self.single(s);
        }
        let mut parts = Vec::new();
        for alt in items(&s["alternatives"]) {
            parts.push(self.single(&alt["statement"]));
        }
        let mut out = format!(
            "def {} : Ambiguous where\n  id := {}",
            self.name("statements", key(s)),
            quote(key(s))
        );
        self.list(&mut out, "readings", &s["alternatives"], |i, a| {
            vec![
                format!("id := \"r{i}\""),
                format!("primary := {}", a["primary"]),
                format!("question := {}", quote(text(&s["question"]))),
                format!("answer := {}", quote(text(&a["answer"]))),
                format!(
                    "statement := {}",
                    self.name("statements", key(&a["statement"]))
                ),
            ]
        });
        if self.has_link_fields(&s["source"]) {
            write!(out, "\n  source := some {}", self.source_link(&s["source"])).unwrap();
        }
        if let Some(j) = s["jurisdiction"].as_str() {
            write!(out, "\n  jurisdiction := some {}", quote(j)).unwrap();
        }
        parts.push(out);
        parts.join("\n\n")
    }
}

fn decimal(v: &V) -> String {
    let number = v.to_string();
    let (mantissa, power) = number
        .split_once('e')
        .map_or((number.as_str(), 0), |(m, e)| {
            (m, e.parse::<i32>().unwrap())
        });
    let places = mantissa.split_once('.').map_or(0, |(_, d)| d.len() as i32) - power;
    let digits = mantissa.replace('.', "");
    let digits = digits.trim_start_matches('0');
    if places <= 0 {
        format!("{digits}{}", "0".repeat((-places) as usize))
    } else {
        format!("⟨{digits}, {places}⟩")
    }
}

fn time_fields(t: &V) -> Vec<String> {
    let kind = match text(&t["kind"]) {
        "from_date" => "fromDate",
        s => s,
    };
    let mut fields = vec![
        format!("kind := .{kind}"),
        format!("text := {}", quote(text(&t["paraphrase"]))),
    ];
    let d = &t["duration"];
    if !d.is_null() {
        let unit = match text(&d["unit_type"]) {
            "working_day" => "workingDay",
            s => s,
        };
        fields.push(format!(
            "bound := some {{ value := {}, unit := .{unit} }}",
            decimal(&d["numeric_duration"])
        ));
    }
    for (k, label) in [
        ("comment", "boundReason"),
        ("comparator", "comparator"),
        ("has_beginning", "runsFrom"),
        ("qualifier", "qualifier"),
        ("beginnings", "beginnings"),
        ("conforms_to", "convention"),
        ("date", "date"),
    ] {
        if k == "beginnings" && !t[k].is_null() {
            let events: Vec<_> = items(&t[k]["events"])
                .iter()
                .map(|e| quote(text(e)))
                .collect();
            fields.push(format!(
                "beginnings := some {{ pick := .{}, events := [{}] }}",
                text(&t[k]["op"]),
                events.join(", ")
            ));
        }
        let Some(s) = t[k].as_str() else { continue };
        let value = match k {
            "comparator" => match s {
                "<=" => ".le",
                "<" => ".lt",
                ">=" => ".ge",
                _ => ".gt",
            }
            .into(),
            "conforms_to" => {
                if s == "eu-1182-71" {
                    ".eu1182_71".into()
                } else {
                    ".ukInterpretationAct1978".into()
                }
            }
            "date" => format!(
                "⟨{}⟩",
                s.split('-')
                    .map(|x| x.parse::<u32>().unwrap().to_string())
                    .collect::<Vec<_>>()
                    .join(", ")
            ),
            _ => quote(s),
        };
        fields.push(format!("{label} := some {value}"));
    }
    fields
}

pub fn write(doc: &V) -> Written {
    let w = Writer::new(doc);
    let source = &doc["primary_source"];
    let ns = namespace(w.source);
    let mut about = Vec::new();
    for (k, prefix) in [
        ("title", ""),
        ("same_as", ""),
        ("version_date", "version "),
        ("language", "language "),
    ] {
        if let Some(s) = source[k].as_str().filter(|s| !s.is_empty()) {
            about.push(format!("{prefix}{s}"));
        }
    }
    let mut sections = vec![
        include_str!("lean-header.txt")
            .trim_end()
            .replace("{namespace}", &ns)
            .replace("{about}", &comment(&about.join("\n"))),
        format!(
            "def source : Source where\n  id := {}\n  title := {}\n  version := {}\n  language := {}",
            quote(w.source),
            opt(&source["title"]),
            opt(&source["version_date"]),
            opt(&source["language"])
        ),
    ];
    let roles = items(&doc["roles"]);
    let by_id: HashMap<_, _> = roles.iter().map(|r| (key(r), r)).collect();
    let mut done = HashSet::new();
    for role in roles {
        let mut chain = vec![];
        let mut current = Some(role);
        while let Some(r) = current.filter(|r| done.insert(key(r))) {
            chain.push(r);
            current = by_id.get(text(&r["sub_class_of"])).copied();
        }
        for r in chain.into_iter().rev() {
            let parent = r["sub_class_of"].as_str().map_or_else(
                || "none".into(),
                |id| format!("(some {})", w.name("roles", id)),
            );
            let mut party = format!(
                ".mk {} {} {parent}",
                quote(key(r)),
                quote(text(&r["label"]))
            );
            if !r["source"].is_null() {
                party = format!(".sourced ({party}) {}", w.source_link(&r["source"]));
            }
            sections.push(format!(
                "def {} : Party := {party}",
                w.name("roles", key(r))
            ));
        }
    }
    for t in items(&doc["terms"]) {
        let mut term = format!(
            "def {} : Term where\n  id := {}\n  term := {}",
            w.name("terms", key(t)),
            quote(key(t)),
            quote(text(&t["label"]))
        );
        if !t["is_defined_by"].is_null() {
            write!(
                term,
                "\n  definedBy := some {}",
                w.source_link(&t["is_defined_by"])
            )
            .unwrap();
        }
        if !t["source"].is_null() {
            write!(term, "\n  source := some {}", w.source_link(&t["source"])).unwrap();
        }
        sections.push(term);
    }
    let mut fragments = vec![];
    let mut norms = vec![];
    for s in items(&doc["statements"]) {
        let part = w.statement(s);
        fragments.push((key(s).into(), format!("{part}\n")));
        sections.push(part);
        let kind = if s["alternatives"].is_null() {
            "single"
        } else {
            "ambiguous"
        };
        norms.push(format!(".{kind} {}", w.name("statements", key(s))));
    }
    let names = |space: &str| {
        items(&doc[space])
            .iter()
            .map(|r| w.name(space, key(r)))
            .collect::<Vec<_>>()
            .join(", ")
    };
    let base = doc["base"]
        .as_str()
        .map_or(String::new(), |b| format!("\n  base := some {}", quote(b)));
    sections.push(format!(
        "def document : Document where{base}\n  source := source\n  parties := [{}]\n  terms := [{}]\n  norms := [{}]",
        names("roles"),
        names("terms"),
        norms.join(", ")
    ));
    sections.push(format!("end {ns}"));
    Written {
        text: sections.join("\n\n") + "\n",
        fragments,
    }
}
