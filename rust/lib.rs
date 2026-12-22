//! Native model validation, rendering and generated Lean and JSON read-back.
mod catala;
mod consistency;
mod graph;
include!("invisible.rs");
mod l4;
mod lean;
mod lean_read;
mod lrml;
mod model;
mod scasp;
mod schema;
mod verify;
pub use verify::verified;

use serde_json::Value;
use std::ffi::{CString, c_char};

/// Fields only the Python reference path carries (`_PYTHON_ONLY` in _native.py). The
/// schema allows them, so a document with one is turned away before it is rendered
/// without the field.
const REFERENCE_ONLY: [&str; 1] = ["outcome"];

fn needs_reference(value: &Value) -> bool {
    match value {
        Value::Object(fields) => fields
            .iter()
            .any(|(key, child)| REFERENCE_ONLY.contains(&key.as_str()) || needs_reference(child)),
        Value::Array(items) => items.iter().any(needs_reference),
        _ => false,
    }
}

pub fn is_clean(input: &[u8]) -> bool {
    serde_json::from_slice::<Value>(input).is_ok_and(|doc| {
        !needs_reference(&doc) && schema::valid(&doc) && consistency::clean(&doc, false)
    })
}

#[derive(Debug, PartialEq)]
pub struct Written {
    pub text: String,
    pub fragments: Vec<(String, String)>,
}

fn render(doc: &Value, target: &str) -> Option<Written> {
    Some(match target {
        "json" => model::json(doc),
        "l4" => l4::write(doc),
        "legalruleml" => lrml::write(doc, false),
        "legalruleml-compact" => lrml::write(doc, true),
        "lean" => lean::write(doc),
        "catala" => catala::write(doc),
        "scasp" => scasp::write(doc),
        _ => return None,
    })
}

/// Validate and canonicalize each model once for all outputs. A document with
/// diagnostics or an unsupported target returns None for reference processing.
pub fn write_many(docs: Vec<Value>, targets: &[&str]) -> Vec<Option<Vec<Written>>> {
    docs.into_iter()
        .map(|doc| {
            if needs_reference(&doc) || !schema::valid(&doc) || !consistency::clean(&doc, true) {
                return None;
            }
            let doc = model::canonical("document", doc);
            targets.iter().map(|t| render(&doc, t)).collect()
        })
        .collect()
}

/// Serialize in input and target order. Each output is [text, ordered fragment pairs].
pub fn write_rows<W: std::io::Write>(
    out: W,
    rows: Vec<Option<Vec<Written>>>,
) -> serde_json::Result<()> {
    let values: Vec<_> = rows
        .into_iter()
        .map(|row| {
            row.map(|outputs| {
                outputs
                    .into_iter()
                    .map(|w| (w.text, w.fragments))
                    .collect::<Vec<_>>()
            })
        })
        .collect();
    serde_json::to_writer(out, &values)
}

/// # Safety
/// The caller must keep the input slice readable for the duration of the call.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn panformal_validate(data: *const u8, len: usize) -> bool {
    // SAFETY: the Python binding holds a bytes object over the whole call.
    let input = unsafe { std::slice::from_raw_parts(data, len) };
    std::panic::catch_unwind(|| is_clean(input)).unwrap_or(false)
}

/// # Safety
/// The caller keeps both byte slices readable during the call and passes the
/// returned pointer to panformal_free exactly once (unless null).
#[unsafe(no_mangle)]
pub unsafe extern "C" fn panformal_write_many(
    data: *const u8,
    len: usize,
    target: *const u8,
    n: usize,
) -> *mut c_char {
    // SAFETY: Both slices are borrowed from the caller and never escape.
    let (raw, fmt) = unsafe {
        (
            std::slice::from_raw_parts(data, len),
            std::slice::from_raw_parts(target, n),
        )
    };
    std::panic::catch_unwind(|| {
        let docs = serde_json::from_slice(raw).ok()?;
        let targets: Vec<&str> = serde_json::from_slice(fmt).ok()?;
        let rows = write_many(docs, &targets);
        let mut wire = Vec::new();
        write_rows(&mut wire, rows).ok()?;
        Some(CString::new(wire).ok()?.into_raw())
    })
    .ok()
    .flatten()
    .unwrap_or(std::ptr::null_mut())
}

/// # Safety
/// The pointer must be an unmodified, live return value from panformal_write_many.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn panformal_free(data: *mut c_char) {
    // SAFETY: The allocation was transferred by CString::into_raw above.
    unsafe {
        drop(CString::from_raw(data));
    }
}

#[cfg(test)]
mod tests;
