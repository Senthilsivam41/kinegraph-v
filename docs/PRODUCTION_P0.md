# Production P0 implementation and release gates

The target is one authorized workspace. This change supplies the P0 code and
local recovery tooling. Production sign-off remains blocked by the live gates
below; offline tests and a local restore do not certify a deployed environment.

## Implemented boundaries

- Query and upload failures return bounded public errors. Query diagnostics no
  longer contain provider exception messages or raw intent-router prompts.
  OIDC bearer validation enforces signature, expiry, issuer, audience and group;
  a JWKS outage returns 503. Caddy strips incoming identity headers and adds
  transport/browser security headers. Docker builds exclude credentials and data.
- In production, every corpus query is intersected with the workspace's committed,
  validated `done` document IDs. Caller filters cannot widen this scope. Vector,
  graph and lexical channels preserve it; graph evidence is reloaded from
  authoritative in-scope chunks instead of mixed entity descriptions. Legacy
  indexes without durable catalog records must be reingested before release.
- Workers fence state updates by durable attempt, stop superseded attempts and
  cap total attempts at four, including worker-loss replays. Admission/outbox
  intent survives broker failure; reconciliation recovers expired leases and
  unstarted dispatches. Partial writes remain hidden until completion. Lexical
  persistence is required for durable completion. Workers and API share a
  persistent lexical/document-cache volume.
- Successful source objects are retained for `INGEST_SOURCE_RETENTION_DAYS`
  (30 by default); failed sources retain the existing 24-hour policy. Retained
  objects count toward the storage admission ceiling. New retention cannot
  recover originals deleted by older releases.
- The quality runner requires 20 unique cases, successful RAGAS evaluation,
  exact citation membership, a finite composite at least 0.75, complete candidate
  provenance and a clean revision. Output records the revision, corpus, dataset,
  audit, models and profile. Corpus identity is verified before paid calls.

## Encrypted cold backup and restore

Use the Python environment with the repository requirements installed and a
Docker-capable account. Provide a separate secret-manager-managed 32-byte key
as base64 in `BACKUP_ENCRYPTION_KEY`; keep the key outside the application `.env`
and escrow it separately from the backup. Without it, recovery is impossible.
For a new key, `openssl rand -base64 32` generates the value locally.

```bash
python scripts/backup_restore.py backup --project kinegraph \
  --archive /var/backups/kinegraph/release-001.enc

# Use a fresh project and an env file pointing to an EMPTY destination
# database and private source bucket. Pull the exact recorded store images.
python scripts/backup_restore.py restore --project kinegraph-recovered \
  --env-file /etc/kinegraph/recovery.env \
  --archive /var/backups/kinegraph/release-001.enc
```

The backup stops the application/control workers and local stores, copies
ingestion tables in a repeatable-read PostgreSQL transaction, verifies retained
source checksums, and archives Chroma, Neo4j, Redis, lexical data and Caddy state.
It restores the previously running services even when snapshot creation fails.
The output uses streaming AES-256-GCM authenticated encryption, private file
permissions and SHA-256 checksums. Plaintext scratch data is private and removed
on normal exit; use an encrypted scratch disk and account for crash cleanup.
Reserve disk space for sources, volume archives and the assembled bundle.

Restore authenticates and validates archives before applying data. It refuses
existing destination containers/volumes, nonempty ingestion tables/buckets,
different source files, and different store image IDs. It never overwrites or
deletes an existing deployment. Store the exact source revision/dependencies
and image digests alongside the encrypted backup. Keep the same architecture.
Services remain stopped after restore; inspect partial state after a failure
and use fresh destinations for the next attempt.

Initial operational targets are **RPO 24 hours** and **RTO 4 hours**, pending
representative staging measurements and owner approval. Configure daily and
pre-deployment backups, encrypted off-host copies, retention/deletion policy,
key escrow and periodic restore drills on the deployment host. No scheduler or
off-host destination has been installed by this local change. Readiness must
pass and restored query/source evidence must be checked before traffic opens.

## Evidence and remaining blockers

Local evidence is recorded in `reports/test-runs/2026-11-08/p0/`. The synthetic
drill uses PostgreSQL, TLS S3-compatible storage, Redis, Chroma and Neo4j in a
separate Compose project. Embeddings/extraction are deterministic test doubles;
no provider calls are made. These results establish local store behavior, not
real Neon, a real OIDC browser session, or provider answer quality.

Release remains blocked until:

1. The corrected reference audit in
   `eval/drafts/production-p0-reference-audit.json` is reviewed. The previous
   audit is explicitly unaccepted because source hashes drifted and the old
   privacy reference was misleading. No human approvals were manufactured.
2. An authorized live benchmark passes the unchanged 0.75 floor and citation
   checks on the release revision/configuration, including production document
   scoping. No accepted baseline is promoted by this change.
3. Staging Neon migrations, private-bucket operations, real OIDC cookie/bearer
   access and forged-header rejection pass. Credential revocation/rotation is
   confirmed by the provider/account owner where applicable.
4. The dependency audit is triaged and reachable vulnerabilities are remediated.
   The recorded environment audit found 181 advisory entries across 21 packages;
   this is not a clean security result. Upload-parser and compatibility fixes do
   not resolve the legacy framework's wider advisory set. Do not force-upgrade
   that stack or silently accept vulnerabilities based only on this test run.
5. A real off-host restore and representative upload/concurrency/retention
   checks meet the agreed recovery targets. Verify an upgrade with existing
   catalog/index data before enabling production filtering.

The snapshot uses PostgreSQL's transactional
[COPY protocol](https://www.psycopg.org/psycopg3/docs/basic/copy.html).
Neo4j Community backups require the database to be stopped; see the
[offline backup guidance](https://neo4j.com/docs/operations-manual/current/backup-restore/offline-backup/).
