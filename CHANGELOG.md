# Changelog

## 0.2.0 (unreleased)

- Added a Linux x86-64 wheel with Rust validation and rendering for all seven
  output formats. Python users keep the existing API and CLI. A portable
  Python wheel remains available.
- Added native read-back for generated Lean and JSON with the existing
  Python diagnostics on fallback. Verification caches distinguish builds.
- Added `read_structure` for foreign LegalRuleML and the versioned `ruleml`
  JSON extension. Schema-valid foreign slots attached to an Atom or Expr
  now trigger structural preservation in the ordinary reader.
- **Compatibility**. L4, Lean, Catala and s(CASP) refuse models containing
  foreign structure. Re-import old projections from the original XML to
  recover omitted constraints. Older clients must reject unfamiliar
  extensions. The profile version remains 0.1.
- Added a foreign RuleML row to CLI coverage and separate structural and
  execution statuses to the ledger for interchange documents.
