//! Render an array of models from stdin. This is the low-level writer interface.
//! The Python converter adds import handling, loss reports and verification.
use std::io::{self, BufWriter, Write};
use std::process::ExitCode;

fn run() -> Result<(), String> {
    let names: Vec<_> = std::env::args().skip(1).collect();
    if names.is_empty() {
        return Err("usage: panformal-render TARGET... < models.json\nOutputs unverified text and fragments only. Use panformal for loss reports.".into());
    }
    let targets: Vec<_> = names.iter().map(String::as_str).collect();
    let docs = serde_json::from_reader(io::stdin().lock()).map_err(|e| e.to_string())?;
    let rows = panformal::write_many(docs, &targets);
    if let Some(index) = rows.iter().position(Option::is_none) {
        return Err(format!(
            "cannot render model at index {index} for {names:?}. Use panformal for diagnostics."
        ));
    }
    let mut output = BufWriter::new(io::stdout().lock());
    panformal::write_rows(&mut output, rows).map_err(|e| e.to_string())?;
    output.flush().map_err(|e| e.to_string())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}
