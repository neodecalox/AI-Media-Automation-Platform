# ADR 0003: Local S3-compatible object storage

- Status: Accepted for development
- Date: 2026-12-26

## Context

The PRD requires S3-compatible storage and allows MinIO only for development/local lab. The historical Docker Hub repository `minio/minio` was not resolvable during M0 bootstrap (HTTP 404 from the public tag API).

## Decision

- Production and staging storage remain an owner-selected S3-compatible provider.
- Official MinIO community images are not usable for anonymous pulls as of this bootstrap (`minio/minio` on Docker Hub returned 404; `quay.io/minio/minio` requires auth).
- Development Compose uses the maintained MinIO-compatible image `pgsty/silo:RELEASE.2026-12-16T00-00-00Z`, which still speaks the S3 API and accepts `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`.
- Media upload remains an M1 acceptance item (AC-04). M0 only requires the storage service to be present in Compose and reachable on the internal network.
- Buckets are private by default. Signed URLs arrive in M1.

## Consequences

M0 does not claim asset upload works. The storage service is part of the Compose topology so M1 can implement signed upload without changing networking.
