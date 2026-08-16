# ADR-0001: Local Infrastructure Images

Status: superseded by [ADR-0002](0002-ephemeral-development-infrastructure.md)
Date: 2026-08-15

## Context

Phase 0 needs project-owned PostgreSQL, OpenSearch, and S3-compatible storage with fixed versions, commercially usable licenses, and repository-local persistence. Graph storage is not required until Phase 8.

## Decision

- Use `postgres:18.4-bookworm`; PostgreSQL uses the permissive PostgreSQL License.
- Use `opensearchproject/opensearch:3.7.0`; OpenSearch uses Apache License 2.0.
- Use `chrislusf/seaweedfs:4.29`; SeaweedFS uses Apache License 2.0 and exposes the development S3 endpoint.
- Defer Apache AGE and all graph services until Phase 8 establishes an evidence-linked graph contract.
- Run the services only through `infra/docker-compose.dev.yml` with the `uveriq-dev` project name and bind mounts below `.runtime/`.

## Consequences

The baseline uses permissively licensed, replaceable infrastructure without introducing graph coupling. SeaweedFS differs operationally from MinIO, so object-store business code must depend on the S3-compatible `ObjectStore` boundary rather than vendor behavior.

## Validation

Validate the Compose model, start all services with `--wait`, confirm three healthy containers, and verify that scoped `down` leaves no `uveriq-dev` containers while preserving `.runtime/` data.
