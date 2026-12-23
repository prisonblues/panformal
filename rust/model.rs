use serde_json::Value as V;

pub fn items(v: &V) -> &[V] {
    v.as_array().map_or(&[], Vec::as_slice)
}
pub fn text(v: &V) -> &str {
    v.as_str().unwrap_or("")
}
pub fn key(v: &V) -> &str {
    text(&v["key"])
}

// Field order is part of the on-disk format (including the L4 model comments).
fn fields(kind: &str, atom: bool) -> &'static str {
    match kind {
        "document" => "profile_version base primary_source roles terms statements",
        "primary_source" => "same_as title version_date language",
        "source" | "is_defined_by" => "system_source ref_id quote prefix",
        "roles" => "key label sub_class_of source",
        "terms" => "key label is_defined_by source",
        "statements" | "statement" => {
            "key description modality paraphrase presumption bearer auxiliary_party action object scope if closed requirements times relations question alternatives source jurisdiction"
        }
        "action" | "object" => "text source",
        "scope" | "if" | "requirements" | "formulas" => {
            if atom {
                "op kind rel target source"
            } else {
                "op formulas"
            }
        }
        "times" => {
            "kind paraphrase duration comment comparator has_beginning beginnings conforms_to qualifier date source"
        }
        "beginnings" => "op events",
        "presumption" => "kind burden source",
        "duration" => "numeric_duration unit_type",
        "relations" => "type target inferred source",
        "alternatives" => "primary answer statement",
        _ => unreachable!("unexpected object in {kind}"),
    }
}

/// What a comment says of a presumption (`PRESUMPTION_WORDS` in constructs.py).
pub fn presumption_words(p: &V) -> &'static str {
    match text(&p["kind"]) {
        "rebuttable" => "Presumed, not proved: the text lets the contrary be proved.",
        "conclusive" => "Presumed, not proved: the text does not let the contrary be proved.",
        _ => "Presumed, not proved: the text does not say whether the contrary can be proved.",
    }
}

pub fn canonical(kind: &str, v: V) -> V {
    match v {
        V::Array(a) => V::Array(a.into_iter().map(|x| canonical(kind, x)).collect()),
        V::Object(mut obj) => {
            let order = fields(kind, obj.get("op").is_some_and(|o| o == "atom"));
            let mut out = serde_json::Map::with_capacity(obj.len());
            for field in order.split_ascii_whitespace() {
                let Some(value) = obj.swap_remove(field) else {
                    continue;
                };
                if (value.is_null() && !matches!(field, "modality" | "bearer" | "duration"))
                    || (field == "closed" && value == false)
                    || (field != "statements" && value.as_array().is_some_and(Vec::is_empty))
                    || value.as_object().is_some_and(serde_json::Map::is_empty)
                {
                    continue;
                }
                if field == "numeric_duration"
                    && let Some(n) = value.as_f64()
                    && n.is_finite()
                    && n.fract() == 0.0
                    && (0.0..9_007_199_254_740_992.0).contains(&n)
                {
                    out.insert(field.into(), V::from(n as u64));
                    continue;
                }
                out.insert(field.into(), canonical(field, value));
            }
            V::Object(out)
        }
        x => x,
    }
}

pub fn json(doc: &V) -> super::Written {
    let dump = |x: &V| serde_json::to_string_pretty(x).unwrap() + "\n";
    super::Written {
        text: dump(doc),
        fragments: items(&doc["statements"])
            .iter()
            .map(|s| (key(s).to_owned(), dump(s)))
            .collect(),
    }
}
