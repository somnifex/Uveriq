# ADR-0002: Ephemeral Development Infrastructure

Status: accepted
Date: 2026-08-15
Supersedes: [ADR-0001](0001-local-infrastructure-images.md) persistence decision

## Context

The development stack is used only for tests and does not require data persistence. The repository is on NTFS/DrvFS, which cannot preserve PostgreSQL's required Unix data-directory modes for a bind mount.

## Decision

- Keep the pinned images and `uveriq-dev` project boundary from ADR-0001.
- Store PostgreSQL, OpenSearch, and SeaweedFS data in explicit container `tmpfs` mounts.
- Create no Docker named volumes and discard all service data on scoped `down`.
- Keep generated test artifacts, caches, and logs that must outlive a container under repository `.runtime/`.

## Consequences

Each infrastructure start is clean and migrations, indexes, and buckets must be recreated deterministically. This is desirable for tests but unsuitable for production or durable local datasets.

## Validation

Validate the Compose model, confirm all three services become healthy, verify no project volume exists, run scoped `down`, and confirm no `uveriq-dev` container or volume remains.
