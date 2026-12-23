//! Positive verification only. Require structural equality except at specific
//! non-operative metadata fields individually accounted for by the ledger.
//! Any other result goes to the general reader for its diagnostic and audit.
use serde_json::Value as V;
use std::collections::HashSet;

type Reported = HashSet<(String, String)>;

fn matches(x: &V, y: &V, path: &str, reported: &Reported) -> bool {
    match (x, y) {
        (V::Object(a), V::Object(b)) => {
            // The reader may not silently add a field or change the shape of a list.
            if b.keys().any(|k| !a.contains_key(k)) {
                return false;
            }
            a.iter().all(|(k, left)| {
                let child = if path.is_empty() {
                    k.clone()
                } else {
                    format!("{path}.{k}")
                };
                // The term occurrence owns its source link. The label and
                // identifier are data and must still match independently.
                if k == "source"
                    && path.starts_with("terms[")
                    && reported.contains(&("term".into(), path.into()))
                {
                    return true;
                }
                let metadata = match k.as_str() {
                    "base" if path.is_empty() => Some("base"),
                    "description" => Some("description"),
                    "jurisdiction" => Some("jurisdiction"),
                    "source" if path.starts_with("roles[") => Some("role.source"),
                    "source" if path.starts_with("statements[") => Some("association"),
                    "is_defined_by" if path.starts_with("terms[") => Some("term.defined_by"),
                    _ => None,
                };
                if let Some(c) = metadata
                    && reported.contains(&(c.to_owned(), child.clone()))
                {
                    return true;
                }
                b.get(k)
                    .is_some_and(|right| matches(left, right, &child, reported))
            })
        }
        (V::Array(a), V::Array(b)) => {
            a.len() == b.len()
                && a.iter().zip(b).enumerate().all(|(i, (left, right))| {
                    matches(left, right, &format!("{path}[{i}]"), reported)
                })
        }
        _ => x == y,
    }
}

/// Check a canonical model against the actual emitted bytes. A negative answer
/// means that the caller must run the general verifier, including for syntax
/// outside the generated subset or a reordered but equivalent keyed list.
pub fn verified(doc: &V, target: &str, output: &str, reported: &[(String, String)]) -> bool {
    if doc.get("ruleml").is_some() || crate::needs_reference(doc) {
        return false;
    }
    match target {
        "json" => serde_json::from_str::<V>(output).is_ok_and(|back| &back == doc),
        "lean" => {
            if !crate::schema::valid(doc) || !crate::consistency::clean(doc, true) {
                return false;
            }
            let Some(back) = crate::lean_read::read(output) else {
                return false;
            };
            matches(doc, &back, "", &reported.iter().cloned().collect())
        }
        _ => false,
    }
}

/// # Safety
/// Both pointers must be readable for their indicated byte lengths until return.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn panformal_verified(
    input: *const u8,
    len: usize,
    output: *const u8,
    size: usize,
) -> bool {
    // SAFETY: The Python binding holds the two bytes objects across this call.
    let (data, bytes) = unsafe {
        (
            std::slice::from_raw_parts(input, len),
            std::slice::from_raw_parts(output, size),
        )
    };
    std::panic::catch_unwind(|| {
        let (doc, target, reported): (V, &str, Vec<(String, String)>) =
            serde_json::from_slice(data).ok()?;
        Some(verified(
            &doc,
            target,
            std::str::from_utf8(bytes).ok()?,
            &reported,
        ))
    })
    .ok()
    .flatten()
    .unwrap_or(false)
}
