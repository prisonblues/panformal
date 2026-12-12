use super::{is_clean, write_many};
use serde_json::{Value, json};
use std::{fs, path::Path};

#[test]
fn all_writers_match_pinned_bytes() {
    let formats = [
        "json",
        "l4",
        "lean",
        "legalruleml",
        "legalruleml-compact",
        "catala",
        "scasp",
    ];
    let mut count = 0;
    for entry in fs::read_dir(Path::new(env!("CARGO_MANIFEST_DIR")).join("fixtures")).unwrap() {
        let dir = entry.unwrap().path();
        if !dir.join("reading.lrml").is_file() {
            continue;
        }
        let raw = fs::read(dir.join("expected/json/output.panformal.json")).unwrap();
        assert!(is_clean(&raw), "{}", dir.display());
        let doc: Value = serde_json::from_slice(&raw).unwrap();
        let n = doc["statements"].as_array().unwrap().len();
        let row = write_many(vec![doc], &formats).pop().unwrap().unwrap();
        for (name, got) in formats.iter().zip(row) {
            let expected = if *name == "legalruleml" {
                dir.join("reading.lrml")
            } else {
                fs::read_dir(dir.join("expected").join(name))
                    .unwrap()
                    .map(|entry| entry.unwrap().path())
                    .find(|path| {
                        path.file_name()
                            .unwrap()
                            .to_string_lossy()
                            .starts_with("output.")
                    })
                    .unwrap()
            };
            assert_eq!(got.fragments.len(), n);
            assert_eq!(
                got.text,
                fs::read_to_string(&expected).unwrap(),
                "{}",
                expected.display()
            );
            count += 1;
        }
    }
    assert!(count >= 28 * formats.len());
}

fn empty() -> Value {
    json!({"profile_version":"0.1","primary_source":{"same_as":"urn:test"},"statements":[]})
}

#[test]
fn an_empty_array_survives_and_an_invalid_document_does_not_stop_a_batch() {
    let mut invalid = empty();
    invalid["unknown"] = json!("unexpected");
    let rows = write_many(vec![invalid, empty()], &["json", "legalruleml"]);
    assert!(rows[0].is_none());
    let row = rows[1].as_ref().unwrap();
    let back: Value = serde_json::from_str(&row[0].text).unwrap();
    assert_eq!(back, empty());
    assert!(row[1].text.contains("ni:///sha-256;"));
}

#[test]
fn no_execution_when_the_model_contains_foreign_structure() {
    let mut doc = empty();
    doc["ruleml"] = json!({"version":1,"root":{"name":"foreign"}});
    assert!(write_many(vec![doc], &["lean"])[0].is_none());
}

#[test]
fn reject_bad_names_references_dates_and_missing_fields() {
    let mut doc = empty();
    doc["statements"] = json!([{"key":"s","source":{"system_source":"urn:test"},"modality":"permission","bearer":null,"action":{"text":"file"}}]);
    let valid = |v: &Value| is_clean(&serde_json::to_vec(v).unwrap());
    assert!(valid(&doc));
    for (field, value) in [
        ("key", json!("23")),
        ("bearer", json!("nobody")),
        ("closed", json!(true)),
        ("action", json!({})),
        (
            "if",
            json!({"op":"atom","kind":"holds","rel":"x","target":"missing"}),
        ),
        (
            "times",
            json!([{"kind":"until","date":"2025-02-29","duration":null,"comment":"x","paraphrase":"y"}]),
        ),
    ] {
        let mut bad = doc.clone();
        bad["statements"][0][field] = value;
        assert!(!valid(&bad), "{field}");
    }
}

#[test]
fn verification_reads_output_and_respects_the_exact_ledger_path() {
    let mut doc = empty();
    doc["base"] = json!("urn:document");
    doc["roles"] = json!([{"key":"p","label":"Provider"}]);
    doc["statements"] = json!([{
        "key":"s","modality":"obligation","bearer":"p",
        "action":{"text":"post \"notice\"\nnow","source":{"system_source":"urn:test","quote":"notice","prefix":"the "}},
        "if":{"op":"neg","formulas":[{"op":"atom","kind":"fact","rel":"expired"}]},
        "times":[{"kind":"deadline","paraphrase":"six hours","duration":{"numeric_duration":6,"unit_type":"hour"}}],
        "source":{"system_source":"urn:test"}
    }]);
    let lean = super::lean::write(&doc).text;
    let mut ledger = vec![("base".to_string(), "base".to_string())];
    assert!(!super::verified(&doc, "lean", &lean, &ledger));
    ledger.push(("association".into(), "statements[0].source".into()));
    assert!(!super::verified(&doc, "lean", &lean, &ledger));
    ledger.push(("association".into(), "statements[0].action.source".into()));
    assert!(super::verified(&doc, "lean", &lean, &ledger));
    for (before, after) in [
        ("post ", "remove "),
        (".obligation", ".permission"),
        (".fact ", ".judgement "),
        ("expired", "active"),
        ("value := 6", "value := 60"),
        ("unit := .hour", "unit := .day"),
        ("some p", "some missing"),
        ("norms := [.single s]", "norms := []"),
        ("source := source", "source := s"),
        ("output version 3", "output version 9"),
    ] {
        let changed = lean.replace(before, after);
        assert_ne!(changed, lean);
        assert!(
            !super::verified(&doc, "lean", &changed, &ledger),
            "{before}"
        );
    }
    assert!(!super::verified(
        &doc,
        "lean",
        &format!("{lean}garbage"),
        &ledger
    ));
    let raw = doc.to_string();
    assert!(super::verified(&doc, "json", &raw, &[]));
    assert!(!super::verified(
        &doc,
        "json",
        &raw.replace("expired", "active"),
        &[]
    ));
}
