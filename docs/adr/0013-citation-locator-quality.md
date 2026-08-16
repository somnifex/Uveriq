# ADR-0013: Citation Locator Quality

Status: accepted
Date: 2026-08-15

## Context

A citation quote is validated against canonical document nodes but not guaranteed to be a contiguous subspan of the original Markdown/PDF/DOCX bytes. The UI only downloads the whole source file, so a reader cannot jump to the supporting location. Parser provenance already stores `page`, `bbox`, and `line_start`/`line_end` in `document_nodes.source_location`, but the citation layer drops everything except `page` and `section`.

## Decision

- Distinguish two layers on every `Citation`: the canonical `quote` (always validated) and a `locator` that points into the raw source when the format supports it.
- Represent the locator as a structured object with `quality`, `page`, `bbox`, `line_start`, `line_end`, and `section`. `quality` is one of `page`, `line`, `section`, or `unavailable`, derived from the persisted `source_location`.
- Carry the locator from `document_nodes.source_location` through `MaterializedEvidence` into `Citation`. It never includes object-store keys or credentials.
- Mark `unavailable` explicitly when no precise locator exists; the UI must not imply a jump target that cannot be honored.
- Full page/bbox rendering stays a later source-preview concern; the locator contract makes it possible without changing the data model.

## Consequences

Citations remain traceable to canonical evidence while exposing honest, format-dependent locator quality. The public contract adds one structured field per citation. Source access still rechecks authorization at read time, and raw object keys stay out of every public response.
