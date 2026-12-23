//! Structural validation against the shipped Panformal schema. Only a positive
//! result is authoritative. The reference validator produces all diagnostics.
use serde_json::Value;
use std::sync::LazyLock;

static SCHEMA: LazyLock<Value> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../src/panformal/model/schema.json")).unwrap()
});

pub fn valid(doc: &Value) -> bool {
    doc.get("ruleml").is_none() && matches(doc, &SCHEMA)
}

fn matches(v: &Value, s: &Value) -> bool {
    if let Some(name) = s["$ref"].as_str() {
        let target = &SCHEMA["$defs"][name.strip_prefix("#/$defs/").unwrap()];
        if !matches(v, target) {
            return false;
        }
    }
    if let Some(ty) = s["type"].as_str() {
        let ok = match ty {
            "object" => v.is_object(),
            "string" => v.is_string(),
            "boolean" => v.is_boolean(),
            "number" => v.is_number(),
            "array" => v.is_array(),
            "null" => v.is_null(),
            _ => false,
        };
        if !ok {
            return false;
        }
    }
    if let Some(c) = s.get("const")
        && c != v
    {
        return false;
    }
    if let Some(values) = s["enum"].as_array()
        && !values.contains(v)
    {
        return false;
    }
    if let Some(branches) = s["oneOf"].as_array()
        && branches.iter().filter(|b| matches(v, b)).take(2).count() != 1
    {
        return false;
    }
    if let Some(excluded) = s.get("not")
        && matches(v, excluded)
    {
        return false;
    }
    if let Some(test) = s.get("if") {
        let branch = if matches(v, test) { "then" } else { "else" };
        if !matches(v, &s[branch]) {
            return false;
        }
    }
    match v {
        Value::Object(obj) => {
            let has_all = |keys: &Value| {
                keys.as_array()
                    .is_none_or(|keys| keys.iter().all(|k| obj.contains_key(k.as_str().unwrap())))
            };
            if !has_all(&s["required"]) {
                return false;
            }
            if let Some(deps) = s["dependentRequired"].as_object() {
                for (key, keys) in deps {
                    if obj.contains_key(key) && !has_all(keys) {
                        return false;
                    }
                }
            }
            if let Some(deps) = s["dependentSchemas"].as_object() {
                for (key, schema) in deps {
                    if obj.contains_key(key) && !matches(v, schema) {
                        return false;
                    }
                }
            }
            if let Some(names) = s["propertyNames"]["enum"].as_array()
                && obj.keys().any(|k| !names.iter().any(|n| n == k))
            {
                return false;
            }
            if let Some(props) = s["properties"].as_object() {
                // Check the discriminator first even when the input keys are shuffled.
                if let (Some(op), Some(kind)) = (obj.get("op"), props.get("op"))
                    && !matches(op, kind)
                {
                    return false;
                }
                for (k, item) in obj {
                    if let Some(sub) = props.get(k) {
                        if k != "op" && !matches(item, sub) {
                            return false;
                        }
                    } else if s["additionalProperties"] == false {
                        return false;
                    }
                }
            }
            true
        }
        Value::Array(a) => {
            let n = a.len() as u64;
            n >= s["minItems"].as_u64().unwrap_or(0)
                && n <= s["maxItems"].as_u64().unwrap_or(u64::MAX)
                && (s["uniqueItems"] != true
                    || a.iter().enumerate().all(|(i, x)| !a[..i].contains(x)))
                && s.get("items")
                    .is_none_or(|item| a.iter().all(|x| matches(x, item)))
        }
        Value::String(text) => {
            if s["minLength"] == 1 && text.is_empty() {
                return false;
            }
            match s["pattern"].as_str() {
                None => true,
                Some("^[A-Za-z][A-Za-z0-9_.-]*$") => {
                    text.as_bytes().first().is_some_and(u8::is_ascii_alphabetic)
                        && text
                            .bytes()
                            .all(|b| b.is_ascii_alphanumeric() || b"_.-".contains(&b))
                }
                Some("^[0-9]{4}-[0-9]{2}-[0-9]{2}$") => {
                    text.len() == 10
                        && text.bytes().enumerate().all(|(i, b)| {
                            if i == 4 || i == 7 {
                                b == b'-'
                            } else {
                                b.is_ascii_digit()
                            }
                        })
                }
                _ => false,
            }
        }
        Value::Number(n) => s["exclusiveMinimum"]
            .as_f64()
            .is_none_or(|lo| n.as_f64().is_some_and(|f| f > lo)),
        _ => true,
    }
}
