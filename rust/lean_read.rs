//! Independent reader for the exact generated Lean 4 data grammar (v5).
//! Consume the complete file, including declaration order, named references and
//! structured provenance. Anything outside this subset needs the general reader.
use serde_json::{Value as V, json};
use std::collections::{HashMap, HashSet};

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
    fn source_link(&mut self) -> Option<V> {
        if self.eat("{}").is_some() {
            return Some(json!({"system_source": self.source}));
        }
        self.eat("{ ")?;
        let mut src: Option<String> = None;
        let mut ref_id: Option<String> = None;
        let mut quote: Option<String> = None;
        let mut prefix: Option<String> = None;
        loop {
            let field = self.ident()?;
            self.eat(" := some ")?;
            let val = self.string()?.as_str()?.to_owned();
            match field {
                "source" if src.is_none() && !val.is_empty() => src = Some(val),
                "ref" if ref_id.is_none() => ref_id = Some(val),
                "quote" if quote.is_none() && !val.is_empty() => quote = Some(val),
                "quotePrefix" if prefix.is_none() && !val.is_empty() => prefix = Some(val),
                _ => return None,
            }
            if self.eat(" }").is_some() {
                break;
            }
            self.eat(", ")?;
        }
        if prefix.is_some() && quote.is_none() {
            return None;
        }
        let mut out = json!({"system_source": src.unwrap_or_else(|| self.source.clone())});
        if let Some(r) = ref_id {
            out["ref_id"] = r.into();
        }
        if let Some(q) = quote {
            out["quote"] = q.into();
        }
        if let Some(p) = prefix {
            out["prefix"] = p.into();
        }
        Some(out)
    }
    fn atom(&mut self) -> Option<V> {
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
                Some(atom)
            }
            _ => None,
        }
    }
    fn formula(&mut self, pad: &str) -> Option<V> {
        if pad.len() > 128 {
            return None;
        }
        self.eat("\n")?;
        self.eat(pad)?;
        if self.eat(".sourced ").is_some() {
            let link = self.source_link()?;
            self.eat("\n")?;
            self.eat(pad)?;
            self.eat("  (")?;
            let mut atom = self.atom()?;
            self.eat(")")?;
            atom["source"] = link;
            return Some(atom);
        }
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
                Some(atom)
            }
            "not" | "and" | "or" | "xor" => {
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
            self.eat("\n    { ")?;
            let v = item(self)?;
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
    fn beginnings(&mut self) -> Option<V> {
        self.eat("{ pick := .")?;
        let op = match self.ident()? {
            s @ ("latest" | "earliest") => s,
            _ => return None,
        };
        self.eat(", events := [")?;
        let mut events = vec![self.string()?];
        while self.eat(", ").is_some() {
            events.push(self.string()?);
        }
        self.eat("] }")?;
        Some(json!({"op":op,"events":events}))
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
                "beginnings" => ("beginnings", self.beginnings()?),
                "qualifier" => ("qualifier", self.string()?),
                "source" => ("source", self.source_link()?),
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
        let mut r = json!({"type":kind,"target":target,"inferred":inferred});
        if self.eat(",\n      source := some ").is_some() {
            r["source"] = self.source_link()?;
        }
        if !inferred && r["source"]["quote"].is_null() {
            return None;
        }
        Some(r)
    }
    fn statement(&mut self) -> Option<V> {
        self.eat(" where\n  id := ")?;
        let id = self.string()?;
        let desc = if self.eat("\n  description := some ").is_some() {
            let s = self.string()?;
            if s.as_str()?.is_empty() {
                return None;
            }
            s
        } else {
            V::Null
        };
        self.eat("\n  kind := .")?;
        let kind = match self.ident()? {
            "constitutive" => V::Null,
            s @ ("permission" | "right" | "obligation" | "prohibition") => s.into(),
            _ => return None,
        };
        let mut s = json!({"key":id,"modality":kind});
        put(&mut s, "description", desc);
        self.eat("\n  asDrafted := ")?;
        put(&mut s, "paraphrase", self.optional(Self::string)?);
        if self.eat("\n  presumption := some { kind := .").is_some() {
            let kind = match self.ident()? {
                s @ ("rebuttable" | "conclusive" | "unstated") => s,
                _ => return None,
            };
            s["presumption"] = json!({"kind":kind});
            if self.eat(", burden := some ").is_some() {
                s["presumption"]["burden"] = self.party()?;
            }
            if self.eat(", source := some ").is_some() {
                s["presumption"]["source"] = self.source_link()?;
            }
            self.eat(" }")?;
        }
        self.eat("\n  bearer := ")?;
        s["bearer"] = self.optional(Self::party)?;
        self.eat("\n  counterparty := ")?;
        put(&mut s, "auxiliary_party", self.optional(Self::party)?);
        for (field, source_field) in [("action", "actionSource"), ("object", "objectSource")] {
            self.eat("\n  ")?;
            self.eat(field)?;
            self.eat(" := ")?;
            let text = if field == "action" {
                self.string()?
            } else {
                self.optional(Self::string)?
            };
            let link = if self.eat(&format!("\n  {source_field} := some ")).is_some() {
                self.source_link()?
            } else {
                V::Null
            };
            if !text.is_null() {
                s[field] = json!({"text":text});
                put(&mut s[field], "source", link);
            } else if !link.is_null() {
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
        if self.eat("\n  source := some ").is_some() {
            s["source"] = self.source_link()?;
        } else {
            s["source"] = json!({"system_source": self.source});
        }
        if self.eat("\n  jurisdiction := some ").is_some() {
            let j = self.string()?;
            if j.as_str()?.is_empty() {
                return None;
            }
            s["jurisdiction"] = j;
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
        let mut out = json!({"key":id,"question":question,"alternatives":alts});
        if self.eat("\n  source := some ").is_some() {
            out["source"] = self.source_link()?;
        } else {
            out["source"] = json!({"system_source": self.source});
        }
        if self.eat("\n  jurisdiction := some ").is_some() {
            let j = self.string()?;
            if j.as_str()?.is_empty() {
                return None;
            }
            out["jurisdiction"] = j;
        }
        Some(out)
    }
    fn party_mk(&mut self) -> Option<V> {
        self.eat(".mk ")?;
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
        Some(role)
    }
    fn definition(&mut self) -> Option<()> {
        self.eat("def ")?;
        let name = self.ident()?;
        if matches!(name, "none" | "some" | "true" | "false" | "_") || !self.names.insert(name) {
            return None;
        }
        self.eat(" : ")?;
        let kind = self.ident()?;
        let value = match kind {
            "Statement" => self.statement()?,
            "Ambiguous" => self.ambiguous()?,
            "Party" => {
                self.eat(" := ")?;
                if self.eat(".sourced (").is_some() {
                    let mut role = self.party_mk()?;
                    self.eat(") ")?;
                    role["source"] = self.source_link()?;
                    role
                } else {
                    self.party_mk()?
                }
            }
            "Term" => {
                self.eat(" where\n  id := ")?;
                let id = self.string()?;
                self.eat("\n  term := ")?;
                let mut term = json!({"key":id,"label":self.string()?});
                if self.eat("\n  definedBy := some ").is_some() {
                    term["is_defined_by"] = self.source_link()?;
                }
                if self.eat("\n  source := some ").is_some() {
                    term["source"] = self.source_link()?;
                }
                term
            }
            _ => return None,
        };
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
            "{namespace}\n\nGenerated by panformal's Lean 4 writer (output version 5)."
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
        self.eat("def document : Document where")?;
        let base = if self.eat("\n  base := some ").is_some() {
            let b = self.string()?;
            if b.as_str()?.is_empty() {
                return None;
            }
            b
        } else {
            V::Null
        };
        self.eat("\n  source := source")?;
        let mut doc = json!({"profile_version":"0.1","primary_source":source});
        put(&mut doc, "base", base);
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
