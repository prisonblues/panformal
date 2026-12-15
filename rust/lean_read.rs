//! Independent reader for the exact generated Lean 4 data grammar (v3).
//! Consume the complete file, including declaration order, named references and
//! provenance comments. Anything outside this subset needs the general reader.
use regex::Regex;
use serde_json::{Value as V, json};
use std::{
    collections::{HashMap, HashSet},
    sync::LazyLock,
};

static IRI: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^[A-Za-z][A-Za-z0-9+.-]*:\S+$").unwrap());
static READING: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^Reading r[0-9]+ of \S+, (the primary|an alternative) reading\.$").unwrap()
});

#[derive(Default)]
struct Reader<'a> {
    rest: &'a str,
    source: String,
    names: HashSet<&'a str>,
    parties: HashMap<&'a str, V>,
    terms: HashMap<&'a str, V>,
    singles: HashMap<&'a str, V>,
    groups: HashMap<&'a str, V>,
}

fn put(v: &mut V, k: &str, x: V) {
    if !x.is_null() {
        v[k] = x;
    }
}

impl<'a> Reader<'a> {
    fn eat(&mut self, t: &str) -> Option<()> {
        self.rest = self.rest.strip_prefix(t)?;
        Some(())
    }
    fn until(&mut self, end: &str) -> Option<&'a str> {
        let (s, rest) = self.rest.split_once(end)?;
        self.rest = rest;
        Some(s)
    }
    fn ident(&mut self) -> Option<&'a str> {
        let n = self
            .rest
            .bytes()
            .take_while(|c| c.is_ascii_alphanumeric() || *c == b'_')
            .count();
        let (id, rest) = self.rest.split_at(n);
        if id.is_empty() || id.as_bytes()[0].is_ascii_digit() {
            return None;
        }
        self.rest = rest;
        Some(id)
    }
    fn dotted_ident(&mut self) -> Option<&'a str> {
        let start = self.rest;
        self.ident()?;
        while self.eat(".").is_some() {
            self.ident()?;
        }
        Some(&start[..start.len() - self.rest.len()])
    }
    fn string(&mut self) -> Option<V> {
        self.eat("\"")?;
        let mut out = String::new();
        loop {
            let idx = self.rest.find(['"', '\\', '\r', '\n'])?;
            out.push_str(&self.rest[..idx]);
            self.rest = &self.rest[idx..];
            if self.eat("\"").is_some() {
                return Some(V::String(out));
            }
            self.eat("\\")?;
            let ch = self.rest.chars().next()?;
            self.rest = &self.rest[ch.len_utf8()..];
            out.push(match ch {
                '\\' | '"' => ch,
                'n' => '\n',
                'r' => '\r',
                't' => '\t',
                'u' => {
                    let digits = self.rest.get(..4)?;
                    if !digits.bytes().all(|c| c.is_ascii_hexdigit()) {
                        return None;
                    }
                    self.rest = &self.rest[4..];
                    char::from_u32(u32::from_str_radix(digits, 16).ok()?)?
                }
                _ => return None,
            });
        }
    }
    fn boolean(&mut self) -> Option<bool> {
        match self.ident()? {
            "true" => Some(true),
            "false" => Some(false),
            _ => None,
        }
    }
    fn optional(&mut self, read: fn(&mut Self) -> Option<V>) -> Option<V> {
        if self.eat("none").is_some() {
            return Some(V::Null);
        }
        self.eat("some ")?;
        read(self)
    }
    fn party(&mut self) -> Option<V> {
        let id = self.ident()?;
        Some(self.parties.get(id)?["key"].clone())
    }
    fn comment(&mut self, open: &str) -> Option<&'a str> {
        self.eat(open)?;
        let body = self.until("-/")?;
        if body.contains("/-") {
            return None;
        }
        Some(body.trim())
    }
    fn link(&self, s: &str) -> Option<V> {
        let (head, quote) = if let Some(content) = s.strip_suffix('"') {
            if let Some(q) = content.strip_prefix('"') {
                ("", Some(q))
            } else if let Some((head, q)) = content.split_once(": \"") {
                (head, Some(q))
            } else {
                (s, None)
            }
        } else {
            (s, None)
        };
        let (id, last) = head.rsplit_once(", ").unwrap_or(("", head));
        let (iri, id) = if IRI.is_match(last) {
            (last, id)
        } else {
            (self.source.as_str(), head)
        };
        let mut v = json!({"system_source":iri});
        if !id.is_empty() {
            v["ref_id"] = id.into();
        }
        if let Some(q) = quote {
            if q.is_empty() {
                return None;
            }
            v["quote"] = q.into();
        }
        Some(v)
    }
    fn note(&mut self, pad: &str) -> Option<V> {
        if !self.rest.starts_with("/- ") {
            return Some(V::Null);
        }
        let body = self.comment("/- ")?;
        self.eat("\n")?;
        self.eat(pad)?;
        self.link(body)
    }
    fn annotations(&self, v: &mut V, body: &str, kind: &str) -> Option<()> {
        let mut paragraphs = body.split("\n\n").map(str::trim).filter(|s| !s.is_empty());
        while let Some(p) = paragraphs.next() {
            let (field, link) = if matches!(kind, "Party" | "Term") {
                if let Some(s) = p.strip_prefix("Defined in ") {
                    (
                        if kind == "Term" {
                            "is_defined_by"
                        } else {
                            "source"
                        },
                        s.trim(),
                    )
                } else if kind == "Term" {
                    ("source", p.strip_prefix("Used in ")?.trim())
                } else {
                    return None;
                }
            } else if let Some(d) = p.strip_prefix("Description: ") {
                if kind != "Statement" {
                    return None;
                }
                v["description"] = std::iter::once(d)
                    .chain(paragraphs)
                    .collect::<Vec<_>>()
                    .join("\n\n")
                    .into();
                break;
            } else if let Some(j) = p.strip_prefix("Jurisdiction: ") {
                v["jurisdiction"] = j.into();
                continue;
            } else if READING.is_match(p) {
                continue;
            } else {
                ("source", p)
            };
            if !v[field].is_null() {
                return None;
            }
            v[field] = self.link(link)?;
        }
        if matches!(kind, "Statement" | "Ambiguous") && v["source"].is_null() {
            v["source"] = json!({"system_source":self.source});
        }
        Some(())
    }
    fn formula(&mut self, pad: &str) -> Option<V> {
        if pad.len() > 128 {
            return None;
        }
        self.eat("\n")?;
        self.eat(pad)?;
        let note = self.note(pad)?;
        self.eat(".")?;
        let op = self.ident()?;
        self.eat(" ")?;
        match op {
            "fact" | "judgement" | "reference" => {
                let mut atom = json!({"op":"atom","kind":op,"rel":self.string()?});
                if op == "reference" {
                    self.eat(" ")?;
                    atom["kind"] = "holds".into();
                    atom["target"] = self.string()?;
                }
                put(&mut atom, "source", note);
                Some(atom)
            }
            "not" | "and" | "or" if note.is_null() => {
                let neg = op == "not";
                self.eat(if neg { "(" } else { "[" })?;
                let inner = format!("{pad}  ");
                let mut children = vec![self.formula(&inner)?];
                while !neg && self.eat(",").is_some() {
                    children.push(self.formula(&inner)?);
                }
                self.eat(if neg { ")" } else { "]" })?;
                Some(json!({"op":if neg{"neg"}else{op},"formulas":children}))
            }
            _ => None,
        }
    }
    fn condition(&mut self) -> Option<V> {
        self.eat("(")?;
        let value = self.formula("    ")?;
        self.eat(")")?;
        Some(value)
    }
    fn list(&mut self, item: fn(&mut Self) -> Option<V>) -> Option<Vec<V>> {
        self.eat("[")?;
        let mut out = Vec::new();
        if self.eat("]").is_some() {
            return Some(out);
        }
        loop {
            self.eat("\n    ")?;
            let note = self.note("    ")?;
            self.eat("{ ")?;
            let mut v = item(self)?;
            if v["inferred"] == false && note["quote"].is_null() {
                return None;
            }
            if !note.is_null() && !v["statement"].is_null() {
                return None;
            }
            put(&mut v, "source", note);
            out.push(v);
            self.eat(" }")?;
            if self.eat("]").is_some() {
                return Some(out);
            }
            self.eat(",")?;
        }
    }
    fn natural(&mut self) -> Option<u64> {
        self.digits()?.parse().ok()
    }
    fn digits(&mut self) -> Option<&'a str> {
        let n = self.rest.bytes().take_while(u8::is_ascii_digit).count();
        let (s, rest) = self.rest.split_at(n);
        if n == 0 || (n > 1 && s.starts_with('0')) {
            return None;
        }
        self.rest = rest;
        Some(s)
    }
    fn bound(&mut self) -> Option<V> {
        self.eat("{ value := ")?;
        let number = if self.eat("⟨").is_some() {
            let digits = self.digits()?;
            self.eat(", ")?;
            let places = self.natural()?;
            self.eat("⟩")?;
            V::from(format!("{digits}e-{places}").parse::<f64>().ok()?)
        } else {
            V::from(self.natural()?)
        };
        self.eat(", unit := .")?;
        let unit = match self.ident()? {
            "workingDay" => "working_day",
            s @ ("hour" | "day" | "week" | "month" | "year") => s,
            _ => return None,
        };
        self.eat(" }")?;
        Some(json!({"numeric_duration":number,"unit_type":unit}))
    }
    fn time(&mut self) -> Option<V> {
        self.eat("kind := .")?;
        let kind = match self.ident()? {
            "fromDate" => "from_date",
            s @ ("deadline" | "period" | "standard" | "recurring" | "until") => s,
            _ => return None,
        };
        self.eat(",\n      text := ")?;
        let mut t = json!({"kind":kind,"paraphrase":self.string()?,"duration":null});
        while self.eat(",\n      ").is_some() {
            let field = self.ident()?;
            self.eat(" := some ")?;
            let (k, v) = match field {
                "bound" => ("duration", self.bound()?),
                "boundReason" => ("comment", self.string()?),
                "runsFrom" => ("has_beginning", self.string()?),
                "qualifier" => ("qualifier", self.string()?),
                "comparator" => {
                    self.eat(".")?;
                    (
                        "comparator",
                        match self.ident()? {
                            "le" => "<=",
                            "lt" => "<",
                            "ge" => ">=",
                            "gt" => ">",
                            _ => return None,
                        }
                        .into(),
                    )
                }
                "convention" => {
                    self.eat(".")?;
                    (
                        "conforms_to",
                        match self.ident()? {
                            "eu1182_71" => "eu-1182-71",
                            "ukInterpretationAct1978" => "uk-interpretation-act-1978",
                            _ => return None,
                        }
                        .into(),
                    )
                }
                "date" => {
                    self.eat("⟨")?;
                    let y = self.natural()?;
                    self.eat(", ")?;
                    let m = self.natural()?;
                    self.eat(", ")?;
                    let d = self.natural()?;
                    self.eat("⟩")?;
                    ("date", format!("{y:04}-{m:02}-{d:02}").into())
                }
                _ => return None,
            };
            if !t[k].is_null() {
                return None;
            }
            t[k] = v;
        }
        (t["duration"].is_null() != t["comment"].is_null()).then_some(t)
    }
    fn relation(&mut self) -> Option<V> {
        self.eat("type := .")?;
        let kind = match self.ident()? {
            "overrides" => "override",
            "reparation" => "reparation",
            _ => return None,
        };
        self.eat(",\n      target := ")?;
        let target = self.string()?;
        self.eat(",\n      basis := .")?;
        let inferred = match self.ident()? {
            "inferred" => true,
            "text" => false,
            _ => return None,
        };
        Some(json!({"type":kind,"target":target,"inferred":inferred}))
    }
    fn statement(&mut self) -> Option<V> {
        self.eat(" where\n  id := ")?;
        let id = self.string()?;
        self.eat("\n  kind := .")?;
        let kind = match self.ident()? {
            "constitutive" => V::Null,
            s @ ("permission" | "right" | "obligation" | "prohibition") => s.into(),
            _ => return None,
        };
        let mut s = json!({"key":id,"modality":kind});
        self.eat("\n  asDrafted := ")?;
        put(&mut s, "paraphrase", self.optional(Self::string)?);
        self.eat("\n  bearer := ")?;
        s["bearer"] = self.optional(Self::party)?;
        self.eat("\n  counterparty := ")?;
        put(&mut s, "auxiliary_party", self.optional(Self::party)?);
        for field in ["action", "object"] {
            self.eat("\n  ")?;
            let note = self.note("  ")?;
            self.eat(field)?;
            self.eat(" := ")?;
            let text = if field == "action" {
                self.string()?
            } else {
                self.optional(Self::string)?
            };
            if !text.is_null() {
                s[field] = json!({"text":text});
                put(&mut s[field], "source", note);
            } else if !note.is_null() {
                return None;
            }
        }
        if self.eat("\n  scope := ").is_some() {
            put(&mut s, "scope", self.optional(Self::condition)?);
        }
        self.eat("\n  conditions := ")?;
        put(&mut s, "if", self.optional(Self::condition)?);
        self.eat("\n  conditionsClosed := ")?;
        if self.boolean()? {
            s["closed"] = true.into();
        }
        self.eat("\n  requirements := ")?;
        put(&mut s, "requirements", self.optional(Self::condition)?);
        for (name, field, item) in [
            ("timing", "times", Self::time as fn(&mut Self) -> Option<V>),
            ("relations", "relations", Self::relation),
        ] {
            self.eat("\n  ")?;
            self.eat(name)?;
            self.eat(" := ")?;
            let list = self.list(item)?;
            if !list.is_empty() {
                s[field] = V::Array(list);
            }
        }
        Some(s)
    }
    fn reading(&mut self) -> Option<V> {
        self.eat("id := ")?;
        let id = self.string()?;
        self.eat(",\n      primary := ")?;
        let primary = self.boolean()?;
        self.eat(",\n      question := ")?;
        let question = self.string()?;
        self.eat(",\n      answer := ")?;
        let answer = self.string()?;
        self.eat(",\n      statement := ")?;
        let name = self.ident()?;
        let statement = self.singles.remove(name)?;
        Some(
            json!({"id":id,"primary":primary,"question":question,"answer":answer,"statement":statement}),
        )
    }
    fn ambiguous(&mut self) -> Option<V> {
        self.eat(" where\n  id := ")?;
        let id = self.string()?;
        self.eat("\n  readings := ")?;
        let mut alts = self.list(Self::reading)?;
        let question = alts.first()?["question"].clone();
        for (i, a) in alts.iter_mut().enumerate() {
            let fields = a.as_object_mut()?;
            if fields.remove("id")? != format!("r{}", i + 1)
                || fields.remove("question")? != question
            {
                return None;
            }
        }
        Some(json!({"key":id,"question":question,"alternatives":alts}))
    }
    fn definition(&mut self) -> Option<()> {
        let body = if self.rest.starts_with("/-- ") {
            let body = self.comment("/-- ")?;
            self.eat("\n")?;
            body
        } else {
            ""
        };
        self.eat("def ")?;
        let name = self.ident()?;
        if matches!(name, "none" | "some" | "true" | "false" | "_") || !self.names.insert(name) {
            return None;
        }
        self.eat(" : ")?;
        let kind = self.ident()?;
        let mut value = match kind {
            "Statement" => self.statement()?,
            "Ambiguous" => self.ambiguous()?,
            "Party" => {
                self.eat(" := .mk ")?;
                let id = self.string()?;
                self.eat(" ")?;
                let label = self.string()?;
                let mut role = json!({"key":id,"label":label});
                if self.eat(" (some ").is_some() {
                    role["sub_class_of"] = self.party()?;
                    self.eat(")")?;
                } else {
                    self.eat(" none")?;
                }
                role
            }
            "Term" => {
                self.eat(" where\n  id := ")?;
                let id = self.string()?;
                self.eat("\n  term := ")?;
                json!({"key":id,"label":self.string()?})
            }
            _ => return None,
        };
        self.annotations(&mut value, body, kind)?;
        let table = match kind {
            "Statement" => &mut self.singles,
            "Ambiguous" => &mut self.groups,
            "Party" => &mut self.parties,
            _ => &mut self.terms,
        };
        table.insert(name, value);
        self.eat("\n\n")
    }
    fn members(&mut self, field: &str) -> Option<Vec<V>> {
        let mut out = vec![];
        if self.eat("]").is_some() {
            return Some(out);
        }
        loop {
            let table = match field {
                "roles" => &mut self.parties,
                "terms" => &mut self.terms,
                _ if self.eat(".single ").is_some() => &mut self.singles,
                _ => {
                    self.eat(".ambiguous ")?;
                    &mut self.groups
                }
            };
            let n = self.rest.find([',', ']'])?;
            let (name, rest) = self.rest.split_at(n);
            out.push(table.remove(name)?);
            self.rest = rest;
            if self.eat("]").is_some() {
                return Some(out);
            }
            self.eat(", ")?;
        }
    }
    fn document(mut self) -> Option<V> {
        self.eat("import Panformal.Kernel\n\n")?;
        let header = self.comment("/-!\n# ")?;
        self.eat("\n\nopen Panformal\n\nnamespace ")?;
        let namespace = self.dotted_ident()?;
        if !header.starts_with(&format!(
            "{namespace}\n\nGenerated by panformal's Lean 4 writer (output version 4)."
        )) {
            return None;
        }
        self.eat("\n\ndef source : Source where\n  id := ")?;
        self.source = self.string()?.as_str()?.to_owned();
        if !self.source.contains(':') {
            return None;
        }
        let mut source = json!({"same_as":self.source});
        for (name, field) in [
            ("title", "title"),
            ("version", "version_date"),
            ("language", "language"),
        ] {
            self.eat("\n  ")?;
            self.eat(name)?;
            self.eat(" := ")?;
            put(&mut source, field, self.optional(Self::string)?);
        }
        self.eat("\n\n")?;
        self.names.extend(["document", "source"]);
        while !self.rest.starts_with("def document : ") {
            self.definition()?;
        }
        self.eat("def document : Document where\n  source := source")?;
        let mut doc = json!({"profile_version":"0.1","primary_source":source});
        for (label, field) in [
            ("parties", "roles"),
            ("terms", "terms"),
            ("norms", "statements"),
        ] {
            self.eat("\n  ")?;
            self.eat(label)?;
            self.eat(" := [")?;
            let members = self.members(field)?;
            if !members.is_empty() || field == "statements" {
                doc[field] = V::Array(members);
            }
        }
        self.eat("\n\nend ")?;
        self.eat(namespace)?;
        self.eat("\n")?;
        (self.rest.is_empty()
            && self.singles.is_empty()
            && self.groups.is_empty()
            && self.parties.is_empty()
            && self.terms.is_empty())
        .then_some(doc)
    }
}

pub(crate) fn read(text: &str) -> Option<V> {
    Reader {
        rest: text,
        ..Default::default()
    }
    .document()
}
