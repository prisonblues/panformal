//! Normalized and compact LegalRuleML share the same ordered tree.
mod profile;
#[allow(dead_code)]
mod vocab;
mod xml;
use super::{Written, model::*};
use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use indexmap::IndexMap;
use serde_json::Value as V;
use sha2::{Digest, Sha256};
use std::collections::{HashMap, HashSet};
use vocab::*;
use xml::*;

#[derive(Default)]
struct Parts {
    sid: String,
    register: bool,
    tiers: [Vec<Node>; 3],
    quotes: HashMap<String, String>,
    collections: HashMap<&'static str, usize>,
}
impl Parts {
    fn new(id: &str) -> Self {
        Self {
            sid: id.into(),
            ..Default::default()
        }
    }
    fn collection(&mut self, tag: &'static str, edge: &'static str, prefix: &str, child: Node) {
        let i = self.collections.entry(tag).or_insert_with(|| {
            let key = if self.register {
                "register-quotes".into()
            } else {
                format!("{prefix}-{}", self.sid)
            };
            self.tiers[0].push(wrap(edge, keyed(tag, key)));
            self.tiers[0].len() - 1
        });
        self.tiers[0][*i].children[0].push(child);
    }
    fn quote(&mut self, iri: String) -> String {
        if let Some(k) = self.quotes.get(&iri) {
            return k.clone();
        }
        let n = self.quotes.len() + 1;
        let k = if self.register {
            format!("rq-{n}")
        } else {
            format!("lq-{n}-{}", self.sid)
        };
        self.collection(
            "lrml:LegalSources",
            "lrml:hasLegalSources",
            "lq",
            wrap(
                "lrml:hasLegalSource",
                keyed("lrml:LegalSource", &k).attr("sameAs", &iri),
            ),
        );
        self.quotes.insert(iri, k.clone());
        k
    }
    fn associate(&mut self, applied: Vec<Node>, target: &str) {
        if self.tiers[1].is_empty() {
            let id = if self.register {
                "register-associations".into()
            } else {
                format!("as-{}", self.sid)
            };
            self.tiers[1].push(wrap("lrml:hasAssociations", keyed("lrml:Associations", id)));
        }
        let mut a = el("lrml:Association");
        a.children = applied;
        a.push(reference("lrml:toTarget", target));
        self.tiers[1][0].children[0].push(wrap("lrml:hasAssociation", a));
    }
    fn context(&mut self, tag: &'static str, target: &str) {
        self.tiers[2].push(wrap(
            "lrml:hasContext",
            keyed("lrml:Context", format!("cx-{}", self.sid))
                .with(reference(
                    "lrml:appliesAssociations",
                    &format!("as-{}", self.sid),
                ))
                .with(reference(tag, target)),
        ));
    }
}

struct Writer<'a> {
    doc: &'a V,
    base: String,
    primary: &'a str,
    references: IndexMap<(String, String), String>,
    acts: IndexMap<String, String>,
    jurisdictions: IndexMap<String, String>,
    labels: HashMap<&'a str, &'a str>,
    members: HashMap<&'a str, Vec<&'a str>>,
    modality: HashMap<&'a str, &'a str>,
    overridden: HashSet<&'a str>,
    judged: Vec<Node>,
}

fn fact(pred: &str, subject: &str, obj: Option<Node>) -> Node {
    let mut n = el("ruleml:Atom").with(op(pred)).with(arg(1, ind(subject)));
    if let Some(obj) = obj {
        n.push(arg(2, obj));
    }
    n
}
fn statement(tag: &'static str, id: &str, node: Node) -> Node {
    wrap(
        "lrml:hasStatement",
        keyed(tag, id).with(wrap("lrml:hasTemplate", node)),
    )
}
fn facts(id: &str, mut nodes: Vec<Node>) -> Node {
    let n = if nodes.len() == 1 {
        nodes.pop().unwrap()
    } else {
        junction("ruleml:And", "", nodes)
    };
    statement("lrml:FactualStatement", id, n)
}
fn deontic(s: &V) -> &'static str {
    match text(&s["modality"]) {
        "obligation" => "lrml:Obligation",
        "prohibition" => "lrml:Prohibition",
        "permission" => "lrml:Permission",
        "right" => "lrml:Right",
        _ => unreachable!(),
    }
}
fn occurrence() -> Node {
    el("ruleml:Var").words(OCCURRENCE)
}
fn temporal(t: &V) -> bool {
    matches!(text(&t["kind"]), "from_date" | "until")
        && !t["date"].is_null()
        && t.as_object().unwrap().iter().all(|(k, v)| {
            v.is_null()
                || matches!(
                    k.as_str(),
                    "kind" | "paraphrase" | "comment" | "date" | "source"
                )
        })
}
fn inferred(n: Node, r: &V) -> Node {
    if r["inferred"] == true {
        n.attr("type", INFERRED)
    } else {
        n
    }
}

impl<'a> Writer<'a> {
    fn new(doc: &'a V) -> Self {
        let base = doc["base"].as_str().map_or_else(
            || {
                let mut raw = serde_json::to_vec_pretty(doc).unwrap();
                raw.push(b'\n');
                format!(
                    "ni:///sha-256;{}",
                    URL_SAFE_NO_PAD.encode(Sha256::digest(raw))
                )
            },
            str::to_string,
        );
        let primary = text(&doc["primary_source"]["same_as"]);
        let labels = items(&doc["roles"])
            .iter()
            .map(|r| (key(r), text(&r["label"])))
            .collect();
        let mut members = HashMap::new();
        let mut singles = vec![];
        for s in items(&doc["statements"]) {
            if s["alternatives"].is_null() {
                singles.push(s);
            } else {
                let mut ids = vec![];
                for a in items(&s["alternatives"]) {
                    singles.push(&a["statement"]);
                    ids.push(key(&a["statement"]));
                }
                members.insert(key(s), ids);
            }
        }
        let mut modality = HashMap::new();
        let mut overridden = HashSet::new();
        for s in singles {
            modality.insert(key(s), text(&s["modality"]));
            for r in items(&s["relations"]) {
                if r["type"] == "override" {
                    let t = text(&r["target"]);
                    if let Some(ids) = members.get(t) {
                        overridden.extend(ids.iter().copied());
                    } else {
                        overridden.insert(t);
                    }
                }
            }
        }
        Self {
            doc,
            base,
            primary,
            labels,
            members,
            modality,
            overridden,
            judged: vec![],
            references: IndexMap::new(),
            acts: IndexMap::from([(primary.into(), "ls-1".into())]),
            jurisdictions: IndexMap::new(),
        }
    }

    fn header(&self) -> Vec<Node> {
        let mut out = vec![];
        if !self.references.is_empty() {
            let mut n = keyed("lrml:LegalReferences", "legal-references");
            for ((source, id), k) in &self.references {
                n.push(wrap(
                    "lrml:hasLegalReference",
                    el("lrml:LegalReference")
                        .attr("refersTo", k)
                        .attr("refID", id)
                        .attr("refIDSystemSource", source),
                ));
            }
            out.push(wrap("lrml:hasLegalReferences", n));
        }
        let mut acts = keyed("lrml:LegalSources", "legal-sources");
        for (iri, k) in &self.acts {
            let mut act = keyed("lrml:LegalSource", k).attr("sameAs", iri);
            if iri == self.primary {
                act = act.attr("type", PRIMARY_SOURCE);
            }
            acts.push(wrap("lrml:hasLegalSource", act));
        }
        out.push(wrap("lrml:hasLegalSources", acts));
        if !self.labels.is_empty() {
            let mut n = keyed("lrml:Roles", "roles");
            for r in items(&self.doc["roles"]) {
                n.push(wrap(
                    "lrml:hasRole",
                    keyed("lrml:Role", format!("pa-{}", key(r))),
                ));
            }
            out.push(wrap("lrml:hasRoles", n));
        }
        if !self.jurisdictions.is_empty() {
            let mut n = keyed("lrml:Jurisdictions", "jurisdictions");
            for (iri, k) in &self.jurisdictions {
                n.push(wrap(
                    "lrml:hasJurisdiction",
                    keyed("lrml:Jurisdiction", k).attr("sameAs", iri),
                ));
            }
            out.push(wrap("lrml:hasJurisdictions", n));
        }
        out
    }

    fn link(&mut self, p: &mut Parts, l: &V, target: &str) {
        if l.is_null() {
            return;
        }
        let mut applied = vec![];
        let source = text(&l["system_source"]);
        let id = text(&l["ref_id"]);
        if !id.is_empty() {
            let n = self.references.len() + 1;
            let k = self
                .references
                .entry((source.into(), id.into()))
                .or_insert_with(|| format!("lr-{n}"));
            applied.push(reference("lrml:appliesSource", k));
        }
        if let Some(q) = l["quote"].as_str() {
            let k = p.quote(profile::selector(source, id, q, text(&l["prefix"])));
            applied.push(reference("lrml:appliesSource", &k));
        }
        if applied.is_empty() {
            let n = self.acts.len() + 1;
            let k = self
                .acts
                .entry(source.into())
                .or_insert_with(|| format!("ls-{n}"));
            applied.push(reference("lrml:appliesSource", k));
        }
        p.associate(applied, target);
    }
    fn cite(&mut self, p: &mut Parts, s: &V, target: &str) {
        self.link(p, &s["source"], target);
        if let Some(iri) = s["jurisdiction"].as_str() {
            let n = self.jurisdictions.len() + 1;
            let k = self
                .jurisdictions
                .entry(iri.into())
                .or_insert_with(|| format!("ju-{n}"));
            p.associate(vec![reference("lrml:appliesJurisdiction", k)], target);
        }
    }
    fn register(&mut self) -> Parts {
        let mut p = Parts {
            register: true,
            ..Parts::new("register")
        };
        let mut root = keyed("lrml:Statements", "register");
        let mut about = vec![fact(
            CONFORMS_TO,
            &self.base,
            Some(ind(PROFILE_VERSION_IRI)),
        )];
        if self.doc["base"].is_null() {
            about.push(fact(DERIVED_BASE, &self.base, None));
        }
        root.push(facts("fs-document", about));
        let mut src = vec![];
        for (field, pred, kind) in [
            ("title", TITLE, "xs:string"),
            ("version_date", VERSION_DATE, "xs:date"),
            ("language", LANGUAGE, "xs:language"),
        ] {
            let value = text(&self.doc["primary_source"][field]);
            if !value.is_empty() {
                src.push(fact(pred, self.primary, Some(data(kind, value))));
            }
        }
        if !src.is_empty() {
            root.push(facts("fs-source", src));
        }
        for r in items(&self.doc["roles"]) {
            let id = format!("pa-{}", key(r));
            let iri = format!("{}#{id}", self.base);
            let mut nodes = vec![fact(
                LABEL,
                &iri,
                Some(data("xs:string", text(&r["label"]))),
            )];
            if let Some(parent) = r["sub_class_of"].as_str() {
                nodes.push(fact(
                    SUB_CLASS_OF,
                    &iri,
                    Some(ind(&format!("{}#pa-{parent}", self.base))),
                ));
            }
            root.push(facts(&format!("fs-{id}"), nodes));
            self.link(&mut p, &r["source"], &id);
        }
        for t in items(&self.doc["terms"]) {
            let id = key(t);
            let iri = format!("{}#te-{id}", self.base);
            let mut nodes = vec![
                fact(LABEL, &iri, Some(data("xs:string", text(&t["label"]))))
                    .attr("key", format!(":tl-{id}")),
            ];
            if let Some(src) = t["is_defined_by"]["system_source"].as_str() {
                nodes.push(
                    fact(IS_DEFINED_BY, &iri, Some(ind(src))).attr("key", format!(":td-{id}")),
                );
            }
            root.push(facts(&format!("te-{id}"), nodes));
            self.link(&mut p, &t["source"], &format!("tl-{id}"));
            self.link(&mut p, &t["is_defined_by"], &format!("td-{id}"));
        }
        p.tiers[2].push(wrap("lrml:hasStatements", root));
        p
    }
    fn formula(&mut self, p: &mut Parts, v: &V, path: &str, conclusion: bool) -> Node {
        self.formula_with_link(p, v, path, conclusion, true)
    }
    fn formula_with_link(
        &mut self,
        p: &mut Parts,
        v: &V,
        path: &str,
        conclusion: bool,
        link: bool,
    ) -> Node {
        let id = format!("{path}-{}", p.sid);
        if v["op"] != "atom" {
            let formulas = items(&v["formulas"]);
            let k = format!(":cn-{id}");
            if text(&v["op"]) == "xor" {
                let primary: Vec<Node> = formulas
                    .iter()
                    .enumerate()
                    .map(|(i, c)| {
                        self.formula_with_link(p, c, &format!("{path}.{i}"), conclusion, link)
                    })
                    .collect();
                let mut parts = vec![junction(
                    "ruleml:Or",
                    &format!(":cn-{path}.atleast-{}", p.sid),
                    primary,
                )];
                for i in 0..formulas.len() {
                    for j in (i + 1)..formulas.len() {
                        let a = self.formula_with_link(
                            p,
                            &formulas[i],
                            &format!("{path}.pair-{i}-{j}.0"),
                            conclusion,
                            false,
                        );
                        let b = self.formula_with_link(
                            p,
                            &formulas[j],
                            &format!("{path}.pair-{i}-{j}.1"),
                            conclusion,
                            false,
                        );
                        let pair = junction(
                            "ruleml:And",
                            &format!(":cn-{path}.pair-{i}-{j}-{}", p.sid),
                            vec![a, b],
                        );
                        let neg = keyed("ruleml:Neg", format!(":cn-{path}.ex-{i}-{j}-{}", p.sid))
                            .with(wrap("ruleml:strong", pair));
                        parts.push(neg);
                    }
                }
                return junction("ruleml:And", &k, parts).attr("style", EXCLUSIVE_OR);
            }
            let children = formulas.iter().enumerate().map(|(i, c)| {
                self.formula_with_link(p, c, &format!("{path}.{i}"), conclusion, link)
            });
            return match text(&v["op"]) {
                "neg" => keyed("ruleml:Neg", k)
                    .with(wrap("ruleml:strong", children.into_iter().next().unwrap())),
                "and" => junction("ruleml:And", &k, children.collect()),
                _ => junction("ruleml:Or", &k, children.collect()),
            };
        }
        let k = format!("at-{id}");
        let mut atom = keyed("ruleml:Atom", format!(":{k}"));
        if link {
            self.link(p, &v["source"], &k);
        }
        let rel = text(&v["rel"]);
        if v["kind"] == "holds" {
            atom.paraphrase(rel);
            let t = text(&v["target"]);
            let prefix = if self.members.contains_key(t) {
                "al"
            } else {
                "st"
            };
            let iri = if t.contains(':') {
                t.into()
            } else {
                format!("{}#{prefix}-{t}", self.base)
            };
            return atom.with(op(HOLDS)).with(arg(1, ind(&iri)));
        }
        atom.push(wrap("ruleml:op", el("ruleml:Rel").words(rel)));
        if v["kind"] == "judgement" {
            if !conclusion {
                return judgement(atom);
            }
            self.judged.push(fact(
                RDF_TYPE,
                &format!("{}#{k}", self.base),
                Some(ind(JUDGEMENT)),
            ));
        }
        atom
    }
    fn time(&mut self, p: &mut Parts, t: &V, i: usize, conclusion: bool) -> Option<Node> {
        let sid = p.sid.clone();
        let kind = text(&t["kind"]);
        let phrase = text(&t["paraphrase"]);
        if temporal(t) {
            let tk = format!("tm-{i}-{sid}");
            let mut tm = keyed("ruleml:Time", format!(":{tk}"));
            tm.comment(text(&t["comment"]));
            tm.push(arg(1, data("xs:date", text(&t["date"]))));
            p.collection(
                "lrml:Times",
                "lrml:hasTimes",
                "ts",
                wrap("lrml:hasTime", tm),
            );
            let ck = format!("tc-{i}-{sid}");
            let mut tc = keyed("lrml:TemporalCharacteristic", &ck);
            tc.comment(phrase);
            tc.push(el("lrml:forStatus").attr("iri", APPLICABLE));
            tc.push(
                el("lrml:hasStatusDevelopment")
                    .attr("iri", if kind == "from_date" { STARTS } else { ENDS }),
            );
            tc.push(reference("lrml:atTime", &tk));
            p.collection(
                "lrml:TemporalCharacteristics",
                "lrml:hasTemporalCharacteristics",
                "cs",
                wrap("lrml:hasTemporalCharacteristic", tc),
            );
            self.link(p, &t["source"], &ck);
            p.associate(
                vec![reference("lrml:appliesTemporalCharacteristic", &ck)],
                &format!("st-{sid}"),
            );
            return None;
        }
        let k = format!("ti-{i}-{sid}");
        let mut atom = keyed("ruleml:Atom", format!(":{k}"));
        self.link(p, &t["source"], &k);
        let standard = kind == "standard";
        atom.comment(text(&t["comment"]));
        if !standard {
            atom.paraphrase(phrase);
        }
        atom.push(op(if standard { STANDARD } else { time_kinds(kind) }));
        atom.push(arg(1, occurrence()));
        if standard {
            atom.push(arg(2, data("xs:string", phrase)));
        }
        let d = &t["duration"];
        if !d.is_null() {
            let value = &d["numeric_duration"];
            let mut literal = value.to_string();
            if value.is_f64() {
                literal = value.as_f64().unwrap().to_string();
                if !literal.contains('.') {
                    literal.push_str(".0");
                }
            }
            let expr = wrap(
                "ruleml:Expr",
                wrap("ruleml:op", el("ruleml:Fun").attr("iri", DURATION)),
            )
            .with(slot(NUMERIC_DURATION, data("xs:decimal", &literal)))
            .with(slot(UNIT_TYPE, ind(units(text(&d["unit_type"])))));
            atom.push(slot(HAS_DURATION, expr));
        }
        if let Some(s) = t["comparator"].as_str() {
            atom.push(slot(COMPARATOR, data("xs:string", s)));
        }
        if let Some(s) = t["has_beginning"].as_str() {
            atom.push(slot(HAS_BEGINNING, el("ruleml:Ind").words(s)));
        }
        let begins = &t["beginnings"];
        if !begins.is_null() {
            let fun = el("ruleml:Fun").attr("iri", beginning_ops(text(&begins["op"])));
            let mut expr = wrap("ruleml:Expr", wrap("ruleml:op", fun));
            for (n, event) in items(&begins["events"]).iter().enumerate() {
                expr.push(arg(n + 1, el("ruleml:Ind").words(text(event))));
            }
            atom.push(slot(BEGINNINGS, expr));
        }
        if let Some(s) = t["conforms_to"].as_str() {
            atom.push(slot(CONFORMS_TO, ind(conventions(s))));
        }
        if let Some(s) = t["qualifier"].as_str() {
            atom.push(slot(QUALIFIER, data("xs:string", s)));
        }
        if let Some(s) = t["date"].as_str() {
            atom.push(slot(IN_XSD_DATE, data("xs:date", s)));
        }
        Some(if standard && !conclusion {
            judgement(atom)
        } else {
            atom
        })
    }
    fn head(&mut self, p: &mut Parts, s: &V) -> Node {
        let sid = key(s);
        let cons = s["modality"].is_null();
        let times: Vec<_> = items(&s["times"])
            .iter()
            .enumerate()
            .filter_map(|(i, t)| self.time(p, t, i, cons))
            .collect();
        let timed = !times.is_empty();
        let mut atom = keyed("ruleml:Atom", format!(":ac-{sid}"));
        if cons {
            atom.paraphrase(text(&s["paraphrase"]));
        }
        atom.push(wrap(
            "ruleml:op",
            el("ruleml:Rel").words(text(&s["action"]["text"])),
        ));
        self.link(p, &s["action"]["source"], &format!("ac-{sid}"));
        if timed {
            atom.push(arg(1, occurrence()));
        }
        if let Some(obj) = s["object"]["text"].as_str() {
            atom.push(arg(
                1 + usize::from(timed),
                keyed("ruleml:Ind", format!(":ob-{sid}")).words(obj),
            ));
            self.link(p, &s["object"]["source"], &format!("ob-{sid}"));
        }
        let mut roles = vec![];
        for (field, iri, tag) in [
            ("bearer", BEARER, "lrml:Bearer"),
            ("auxiliary_party", AUXILIARY_PARTY, "lrml:AuxiliaryParty"),
        ] {
            if let Some(id) = s[field].as_str() {
                let party = ind(&format!("{}#pa-{id}", self.base)).words(self.labels[id]);
                if cons {
                    atom.push(slot(iri, party));
                } else {
                    roles.push(wrap("ruleml:slot", el(tag)).with(party));
                }
            }
        }
        if let Some(kind) = s["presumption"]["kind"].as_str() {
            let key = format!("pr-{sid}");
            self.link(p, &s["presumption"]["source"], &key);
            let kind = keyed("ruleml:Ind", format!(":{key}")).attr("iri", presumptions(kind));
            atom.push(slot(PRESUMPTION, kind));
            if let Some(id) = s["presumption"]["burden"].as_str() {
                let party = ind(&format!("{}#pa-{id}", self.base)).words(self.labels[id]);
                atom.push(slot(BURDEN, party));
            }
        }
        let mut parts = vec![atom];
        if !s["requirements"].is_null() {
            parts.push(self.formula(p, &s["requirements"], "q", cons));
        }
        parts.extend(times);
        let mut content = if parts.len() == 1 {
            parts.pop().unwrap()
        } else {
            junction("ruleml:And", &format!(":ct-{sid}"), parts)
        };
        if timed {
            content = keyed("ruleml:Exists", format!(":ex-{sid}"))
                .with(wrap("ruleml:declare", occurrence()))
                .with(wrap("ruleml:formula", content));
        }
        if cons {
            return content;
        }
        let mut d = keyed(deontic(s), format!("dn-{sid}"));
        d.paraphrase(text(&s["paraphrase"]));
        d.children.extend(roles);
        d.with(wrap("ruleml:formula", content))
    }
    fn targets(&self, p: &mut Parts, s: &V, kind: &str) -> Vec<(usize, String, String)> {
        let mut targets = vec![];
        for (i, r) in items(&s["relations"]).iter().enumerate() {
            if r["type"] != kind {
                continue;
            }
            let t = text(&r["target"]);
            if t.contains(':') {
                let k = format!("sr-{i}-{}", key(s));
                p.collection(
                    "lrml:Sources",
                    "lrml:hasSources",
                    "sx",
                    wrap("lrml:hasSource", keyed("lrml:Source", &k).attr("sameAs", t)),
                );
                targets.push((i, i.to_string(), format!("#{k}")));
            } else if let Some(members) = self.members.get(t) {
                for (j, m) in members.iter().enumerate() {
                    targets.push((i, format!("{i}.{j}"), format!("#st-{m}")));
                }
            } else {
                targets.push((i, i.to_string(), format!("#st-{t}")));
            }
        }
        targets
    }
    fn single(&mut self, s: &V, alt: Option<&V>) -> Parts {
        let sid = key(s);
        let mut p = Parts::new(sid);
        let id = format!("st-{sid}");
        let mut n = keyed(
            if s["modality"].is_null() {
                "lrml:ConstitutiveStatement"
            } else {
                "lrml:PrescriptiveStatement"
            },
            &id,
        );
        if let Some(a) = alt {
            if a["primary"] == true {
                n = n.attr("type", PRIMARY_READING);
            }
            n.comment(text(&a["answer"]));
        }
        self.cite(&mut p, s, &id);
        let mut rule = keyed("ruleml:Rule", format!(":ru-{sid}"));
        rule.comment(text(&s["description"]));
        let scoped = !s["scope"].is_null();
        if s["closed"] == true {
            rule = rule.attr("style", if scoped { CLOSED_IN_SCOPE } else { CLOSED });
        }
        let repairs = self.targets(&mut p, s, "reparation");
        let mut violations = vec![];
        for (i, path, target) in &repairs {
            let r = &s["relations"][*i];
            let k = format!("re-{path}-{sid}");
            self.link(&mut p, &r["source"], &k);
            violations.push(inferred(
                keyed("lrml:Violation", k).attr("keyref", target),
                r,
            ));
        }
        let mut pre = vec![];
        if !s["if"].is_null() {
            pre.push(self.formula(&mut p, &s["if"], "c", false));
        }
        if violations.len() > 1 {
            pre.push(junction("ruleml:Or", &format!(":cn-b-{sid}"), violations));
        } else {
            pre.extend(violations);
        }
        if pre.len() > 1 {
            pre = vec![junction("ruleml:And", &format!(":cn-r-{sid}"), pre)];
        }
        if scoped {
            pre.insert(0, self.formula(&mut p, &s["scope"], "s", false));
            pre = vec![junction("ruleml:And", &format!(":cn-a-{sid}"), pre)];
        }
        if let Some(condition) = pre.pop() {
            rule.push(wrap("ruleml:if", condition));
        }
        rule.push(wrap("ruleml:then", self.head(&mut p, s)));
        n.push(wrap("lrml:hasTemplate", rule));
        let mut nodes =
            keyed("lrml:Statements", format!("ss-{sid}")).with(wrap("lrml:hasStatement", n));
        for (i, path, target) in self.targets(&mut p, s, "override") {
            let r = &s["relations"][i];
            let k = format!("re-{path}-{sid}");
            self.link(&mut p, &r["source"], &k);
            let o = keyed("lrml:Override", k)
                .attr("over", format!("#{id}"))
                .attr("under", target);
            nodes.push(statement(
                "lrml:OverrideStatement",
                &format!("rs-{path}-{sid}"),
                inferred(o, r),
            ));
        }
        let native = !repairs.is_empty()
            && !s["modality"].is_null()
            && s["if"].is_null()
            && !scoped
            && !items(&s["times"]).iter().any(temporal)
            && !self.overridden.contains(sid)
            && repairs.iter().all(|(_, _, target)| {
                matches!(
                    target
                        .strip_prefix("#st-")
                        .and_then(|k| self.modality.get(k))
                        .copied(),
                    Some("obligation" | "prohibition")
                )
            });
        if native {
            for (i, path, target) in repairs {
                let rep = keyed("lrml:Reparation", format!("rn-{path}-{sid}"))
                    .with(reference("lrml:appliesPenalty", &format!("pn-{sid}")))
                    .with(el("lrml:toPrescriptiveStatement").attr("keyref", target));
                nodes.push(statement(
                    "lrml:ReparationStatement",
                    &format!("rs-{path}-{sid}"),
                    inferred(rep, &s["relations"][i]),
                ));
            }
            nodes.push(statement(
                "lrml:PenaltyStatement",
                &format!("pn-{sid}"),
                reference(deontic(s), &format!("dn-{sid}")),
            ));
        }
        p.context("lrml:inScope", &id);
        p.tiers[2].push(wrap("lrml:hasStatements", nodes));
        p
    }
    fn statement(&mut self, s: &V) -> Parts {
        if s["alternatives"].is_null() {
            return self.single(s, None);
        }
        let mut p = Parts::new(key(s));
        let id = format!("al-{}", key(s));
        let mut node = keyed("lrml:Alternatives", &id);
        node.comment(text(&s["question"]));
        let alts = items(&s["alternatives"]);
        for a in alts {
            node.push(reference(
                "lrml:hasAlternative",
                &format!("st-{}", key(&a["statement"])),
            ));
        }
        self.cite(&mut p, s, &id);
        p.tiers[2].push(wrap("lrml:hasAlternatives", node));
        p.context("lrml:appliesAlternatives", &id);
        for a in alts {
            let inner = self.single(&a["statement"], Some(a));
            for (tier, nodes) in p.tiers.iter_mut().zip(inner.tiers) {
                tier.extend(nodes);
            }
        }
        p
    }
}

pub fn write(doc: &V, compact: bool) -> Written {
    let mut w = Writer::new(doc);
    let mut register = w.register();
    let mut parts: Vec<_> = items(&doc["statements"])
        .iter()
        .map(|s| w.statement(s))
        .collect();
    if !w.judged.is_empty() {
        register.tiers[2][0].children[0].push(facts("fs-judged", std::mem::take(&mut w.judged)));
    }
    let mut root = el("lrml:LegalRuleML")
        .attr("xml:base", &w.base)
        .attr("type", DOCUMENT);
    root.children = w.header();
    let mut fragments = vec![];
    for p in &parts {
        let mut fragment = String::new();
        for n in p.tiers.iter().flatten() {
            n.render(&mut fragment, 0, compact, "");
        }
        fragments.push((p.sid.clone(), fragment));
    }
    for i in 0..3 {
        root.children.append(&mut register.tiers[i]);
        for p in &mut parts {
            root.children.append(&mut p.tiers[i]);
        }
    }
    let mut out = String::from("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n");
    root.render(&mut out, 0, compact, "");
    Written {
        text: out,
        fragments,
    }
}
