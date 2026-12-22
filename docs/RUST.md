# Running PanFormal with Rust

The Linux wheel installs a single Python package named `panformal`. The same
API, CLI, readers, loss reports, verification and plugins work with either
wheel. Choose the build for the deployment machine.

```sh
uv run --no-project --with 'wheel==0.46.3' python rust/build_wheel.py
uv pip install --reinstall dist/panformal-$(uv version --short)-py3-none-linux_*.whl
```

The build needs Cargo and a recent stable Rust compiler.
The native wheel includes the dependency notices in `panformal/RUST-LICENSES.txt`. The local wheel
targets the build machine's Linux platform. The release workflow separately
checks the wheel with auditwheel and tests the repaired manylinux artifact. A consumer using a compatible wheel needs no compiler. The usual
`uv build --wheel` produces the portable Python build. Set `PANFORMAL_NATIVE=0`
before starting Python to run the reference implementation with either wheel.

## Calls from Python

```python
import panformal as pf

result = pf.convert_many(models, ["l4", "lean"], workers=1)
```

A batch of model dictionaries makes one call for validation and rendering
across all built-in targets. The binding encodes the inputs as UTF-8 JSON and
decodes the returned text and fragment pairs. Verification can make additional
calls. Text inputs first use the Python readers. Process pools run per-item
conversions in the workers. Single conversions also use the native library.
The Python path handles diagnostics, unsupported numbers, plugins, foreign
RuleML trees and documents that use `outcome`, which the Rust writers do not carry
yet. Verification and reporting still cost time in either build.

## Read-back verification

The wheel verifies generated Lean v5 by parsing the emitted file independently
in Rust. It resolves named parties, terms, statements and alternative readings,
reads conditions and time bounds, and compares the resulting model with the
input. A difference in metadata must be covered by the ledger at the relevant
location. JSON uses a native parse and equality check. If either check is
inconclusive, the general Python reader and verifier determine the verdict
and diagnostics. Plugins and the other targets keep their existing readers.
The verification cache still checks the output hash on every hit.

The comparison script checks that the Lean and JSON fixtures actually used
native verification. The Lean benchmark's `only change verification` row uses
the Rust writer for both columns, switching from Python to Rust read-back.
All other paired rows compare the Python reference to the native wheel.

## Direct Rust use

`panformal::write_many` accepts a vector of serde_json values and a slice of
target names. Results are in input order. A missing row means the input or
target requires reference processing. Call `panformal::verified` with the
canonical model, target name, output
and ledger pairs to check a generated Lean or JSON result. A false result
requires the general verifier. The standalone program uses only `write_many`.
Give it a JSON array of ordinary models on standard input.

```sh
cargo build --release --locked
target/release/panformal-render l4 lean < models.json > outputs.json
```

Each output row contains one pair per target, in argument order. The pair
holds the whole text and the ordered statement key and fragment pairs.
An unsupported row fails the command before it emits output. This low-level
interface omits read-back checks, diagnostics and loss reports. Use the
Python conversion API when a consumer needs those guarantees.

## Checking equivalence

```sh
cargo test --release --locked
cargo build --release --locked
PANFORMAL_NATIVE="$PWD/target/release/libpanformal.so" uv run python rust/compare.py --renderer target/release/panformal-render
```

The Rust tests check pinned bytes. The comparison also checks fragments,
reports and exit codes against the Python reference for every fixture and
target, then times five interleaved rounds after warmup. Pass `--check` to
skip timing. Results are specific to the host and workload.

## Lean conversion benchmark

Run against a file containing independent plain statements with actions.

```sh
PANFORMAL_NATIVE="$PWD/target/release/libpanformal.so" uv run python rust/lean_bench.py \
  --renderer target/release/panformal-render --variants 500 reading.panformal.json
```

The script varies statement keys and action text and retains each template's
nested conditions and source metadata. It measures the same synthetic statements
as one document and as individual documents. It never writes the generated
statements to the input. Omit `--variants` and pass one or more model files
to time the original readings instead.

All times cover conversion of models already in memory. Verified conversion
includes the PanFormal Lean reader and report. It does not run the Lean
compiler. The run without read-back keeps validation and the report. The
render-only run includes validation and production of the output text and
fragments. Serialized byte timings assume the input has already been encoded
and leave the result encoded. The CLI measurement includes process startup
and pipes. Fixture generation, comparison and warmup are outside the timers.

The warm verification cache measurement uses separate in-memory stores and
revisits the same documents after a successful verification. A changed
document still requires the full check.
