//! Cross-field checks for structurally valid models. A failed check sends the
//! original document to the reference diagnostic path, including warnings.
use super::model::*;
use serde_json::Value as V;
use std::collections::{HashMap, HashSet};

fn date(s: &str) -> bool {
    if s.len() != 10 {
        return false;
    }
    let year = s[..4].parse::<u32>().unwrap();
    let month = s[5..7].parse::<usize>().unwrap();
    let day = s[8..].parse::<u32>().unwrap();
    let leap = year.is_multiple_of(4) && (!year.is_multiple_of(100) || year.is_multiple_of(400));
    let lengths = [
        0,
        31,
        if leap { 29 } else { 28 },
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ];
    year > 0 && day > 0 && lengths.get(month).is_some_and(|&n| day <= n)
}

fn strings(v: &V) -> bool {
    match v {
        V::String(s) => !s
            .chars()
            .any(|c| matches!(c,'\0'..='\x08'|'\x0b'|'\x0c'|'\x0e'..='\x1f'|'\u{fffe}'|'\u{ffff}')),
        V::Array(a) => a.iter().all(strings),
        V::Object(m) => m.iter().all(|(k, x)| {
            if matches!(k.as_str(), "base" | "system_source" | "same_as") {
                let iri = text(x);
                if !iri.contains(':')
                    || iri.chars().any(char::is_whitespace)
                    || ((k == "base" || m.contains_key("quote")) && iri.contains('#'))
                {
                    return false;
                }
            }
            strings(x)
        }),
        _ => true,
    }
}

fn target(v: &V, ids: &HashSet<&str>) -> bool {
    let id = text(&v["target"]);
    id.contains(':') || ids.contains(id)
}
fn formula(v: &V, ids: &HashSet<&str>) -> bool {
    (v["kind"] != "holds" || target(v, ids))
        && items(&v["formulas"]).iter().all(|c| formula(c, ids))
}

pub fn clean(doc: &V, allow_warnings: bool) -> bool {
    if doc["primary_source"]["version_date"]
        .as_str()
        .is_some_and(|s| !date(s))
    {
        return false;
    }
    let mut roles = HashMap::new();
    for r in items(&doc["roles"]) {
        if roles.insert(key(r), r["sub_class_of"].as_str()).is_some() {
            return false;
        }
    }
    let mut done = HashSet::new();
    for &role in roles.keys() {
        let mut parent = Some(role);
        let mut chain = HashSet::new();
        while let Some(id) = parent {
            if done.contains(id) {
                break;
            }
            if !chain.insert(id) {
                return false;
            }
            let Some(&next) = roles.get(id) else {
                return false;
            };
            parent = next;
        }
        done.extend(chain);
    }
    let mut terms = HashSet::new();
    if items(&doc["terms"]).iter().any(|v| !terms.insert(key(v))) {
        return false;
    }
    let mut ids = HashSet::new();
    let mut bodies = vec![];
    for s in items(&doc["statements"]) {
        if !ids.insert(key(s)) {
            return false;
        }
        let alts = items(&s["alternatives"]);
        if alts.is_empty() {
            bodies.push(s);
            continue;
        }
        if alts.iter().filter(|a| a["primary"] == true).count() != 1 {
            return false;
        }
        for a in alts {
            let body = &a["statement"];
            if !ids.insert(key(body)) {
                return false;
            }
            bodies.push(body);
        }
    }
    let mut overrides: HashMap<&str, Vec<&str>> = HashMap::new();
    let mut incoming = HashMap::new();
    for s in bodies {
        for f in ["bearer", "auxiliary_party"] {
            if s[f].as_str().is_some_and(|id| !roles.contains_key(id)) {
                return false;
            }
        }
        let presumption = &s["presumption"];
        let burden = presumption["burden"].as_str();
        if !presumption.is_null() && !s["modality"].is_null()
            || burden
                .is_some_and(|id| !roles.contains_key(id) || presumption["kind"] != "rebuttable")
        {
            return false;
        }
        if s["closed"] == true && s["if"].is_null() {
            return false;
        }
        if items(&s["times"]).iter().any(|t| {
            t["date"].as_str().is_some_and(|s| !date(s))
                || t["duration"]["numeric_duration"].as_f64().is_some_and(|n| {
                    !n.is_finite() || (n.fract() == 0.0 && n >= 9_007_199_254_740_992.0)
                })
        }) {
            return false;
        }
        for f in ["scope", "if", "requirements"] {
            if !formula(&s[f], &ids) {
                return false;
            }
        }
        for r in items(&s["relations"]) {
            if !target(r, &ids)
                || r["target"] == s["key"]
                || (r["inferred"] == false && r["source"]["quote"].is_null())
            {
                return false;
            }
            let to = text(&r["target"]);
            if !allow_warnings && r["type"] == "override" && ids.contains(to) {
                overrides.entry(key(s)).or_default().push(to);
                *incoming.entry(to).or_insert(0usize) += 1;
            }
        }
    }
    // A cycle is valid but the Python diagnostic path must emit a warning.
    let mut ready: Vec<_> = overrides
        .keys()
        .copied()
        .filter(|id| !incoming.contains_key(id))
        .collect();
    while let Some(id) = ready.pop() {
        for &to in overrides.get(id).into_iter().flatten() {
            let count = incoming.get_mut(to).unwrap();
            *count -= 1;
            if *count == 0 {
                ready.push(to);
            }
        }
    }
    incoming.values().all(|&n| n == 0) && strings(doc)
}
