"""Regenerate the Rust writer vocabulary with PYTHONPATH=src."""

import json
from pathlib import Path

from panformal import vocab

lines = ["// Generated from panformal.vocab by rust/generate_vocab.py."]
for key, value in vars(vocab).items():
    if not key.isupper():
        continue
    if isinstance(value, str):
        lines.append(f"pub const {key}: &str = {json.dumps(value)};")
    elif isinstance(value, dict):
        lines.extend([f"pub fn {key.lower()}(name:&str)->&'static str{{", "match name {"])
        for name, iri in value.items():
            lines.append(f"{json.dumps(name)} => {json.dumps(iri)},")
        lines.extend(['_ => unreachable!("unknown vocabulary term {name}"),', "}", "}"])
Path(__file__).with_name("lrml").joinpath("vocab.rs").write_text("\n".join(lines) + "\n")
