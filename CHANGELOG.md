# Changelog

<!--next-version-placeholder-->

## v0.1.2 (30/04/2026)

- Added runnable examples for config provenance, API response cleanup, traced
  business logic, safe serialization, and CLI inspection.
- Reworked the README around practical workflows rather than abstract feature
  lists.
- Added tests that exercise the public examples and verify their redaction and
  lineage behavior.

## v0.1.1 (30/04/2026)

- Tightened redaction so redacted values also hide parent origin metadata during
  lineage rendering and serialization.
- Made JSON loading stricter by rejecting duplicate keys, malformed nested
  values, reserved user keys, oversized payloads, and non-string object keys.
- Improved path handling for `base_dir`, bounded CLI inspection reads, and
  cycle handling while unwrapping traced inputs.
- Simplified the public wrapper name around `Track`, exported
  `SerializationError`, added a PEP 561 marker, and broadened Python support to
  Python 3.11+.

## v0.1.0 (29/04/2026)

- Added the first complete Origpy library API: `Origin`, `Track`, `track`,
  `@traced`, IO helpers, lineage rendering, safe JSON serialization, and a
  small `origpy inspect` CLI.
- Added security-minded defaults for redaction, environment variable handling,
  bounded file reads, strict metadata validation, and cycle-safe lineage.
- Added focused tests for tracking, transformations, IO, serialization,
  decorators, redaction, and malformed input handling.
