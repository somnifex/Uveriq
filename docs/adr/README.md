# Architecture Decision Records

Use an ADR for durable choices that affect boundaries, data contracts, infrastructure, security, or replaceable providers. Do not create one for routine implementation details.

## Naming

```text
NNNN-short-kebab-title.md
```

Numbers are monotonic. Accepted ADRs are immutable; supersede them with a new ADR and cross-link both records.

## Template

```markdown
# ADR-NNNN: Title

Status: proposed | accepted | superseded
Date: YYYY-MM-DD

## Context

What constraint or decision is required?

## Decision

What was chosen and what is explicitly excluded?

## Consequences

What becomes easier, harder, or constrained?

## Validation

How will the decision be verified or revisited?
```

Never include credentials, private endpoint secrets, or transient chat reasoning.

