# Leave amendment decision events

[Issue #98](https://github.com/Senthilsivam41/kinegraph-v/issues/98) covers a
Maintainer confirming a leave impact assessment and the outcomes recorded later.
The [Python contract](../../backend/core/decision_events.py) defines the
`decision.v1` JSON format. A confirmation records the assessment only.
It grants no approval or publication authority.

## Map the authenticated action

The server builds the event after authorizing the action. Never accept a complete
event from the browser. An ID alone proves neither identity nor access.

| Field | Authoritative source |
| --- | --- |
| `tenant_id` | Authorized workspace key. The current [workspace check](../../backend/ingestion/auth.py) returns the single key `workspace`. |
| `actor_id` | Internal UUID mapped from the verified principal performing this action. An outcome may have a different reporter. |
| `revision` | Load the workspace-owned amendment under review. Copy its policy UUID, exact revision UUID and policy version token. A new revision requires a fresh decision. |
| `decision_id`, `event_id`, `sequence` | Assign one decision UUID per review. Allocate a distinct UUID and consecutive position for each event. Reuse both on delivery retries. |
| `event_time`, `recorded_time` | Preserve when the action happened and when the system recorded it as separate timestamps with offsets. Order by sequence so late reports do not rewrite earlier knowledge. |
| `action` | For `impact_confirmed`, record the `leave_amendment` trigger, context UUIDs, proposal UUID and `confirmed` resolution. For `outcome_recorded`, reference the later outcome by UUID. |

Keep prompts, source text, tool output and incident details behind authorized
references. An outcome reference alone does not establish a validated causal link.

## Validate and replay

Use `DecisionEvent.model_validate_json(data)` for a single delivery and
`DecisionTrace.model_validate_json(data)` for a complete JSON array starting
at sequence 1. The trace checks scope, revision, event identity and ordering
across records. A partial delivery can arrive before its predecessor.
Export the structural schema with `DecisionEvent.model_json_schema()`.

The [synthetic example and rejection tests](../../tests/test_decision_events.py)
run with `python -m pytest -q tests/test_decision_events.py`.

## Confirm an assigned leave assessment

[Migration 3](../../backend/ingestion/migrations.py) adds `leave_amendments`.
Run the existing migration command before using the [review page](../../frontend/leave-reviews.html).
Serve the page and API on the same origin behind the configured sign-in proxy.

1. Configure `OIDC_MAINTAINER_GROUP` separately from `OIDC_ALLOWED_GROUP`.
   A reviewer needs both groups. Missing or identical configuration disables
   review access. Only enable trusted proxy headers behind the protected edge.
   The confirmation API needs read access to assigned amendments, permission
   to update `confirmed_event_id`, and insert and receipt read access on the
   event and outbox tables. Keep assignment and retirement permissions separate.
2. The trusted policy workflow supplies a current row with the exact revision,
   amendment summary, impact assessment, assigned Maintainer, proposal and
   evidence IDs. This slice does not expose a browser endpoint to create or
   assign reviews. The [integration fixture](../../tests/integration/test_leave_confirmation.py)
   shows a synthetic assignment.
3. For this single-workspace pilot, use `tenant_id = 'workspace'`. The assigned
   `maintainer_id` is Python `uuid5(NAMESPACE_URL, f"{issuer}#{subject}")`.
   The issuer is the configured OIDC issuer. Use the verified bearer subject
   or trusted proxy user. Configure the proxy to forward the same stable
   identifier as the bearer subject for consistent assignments across paths.
4. Open **Review leave amendments** in the sidebar. Check the displayed change
   and assessment before confirming. To change any review content, retire the
   old row with `is_current = false` and insert a new revision in one transaction.

`GET /api/v1/leave-amendments` lists only current, unconfirmed assignments.
`POST /api/v1/leave-amendments/{revision_id}/confirm` takes a JSON object with
only the `proposal_ref` UUID returned by the list. The server locks the assigned
row, inserts the event, records its ID on the amendment and queues delivery in
one transaction. A retry on the same current revision and proposal returns the
original `event_id`, even if the first response was lost.

An inaccessible revision returns 404. A superseded revision or changed proposal
returns 409 and requires a refresh. On a database failure, retry the same request.
Confirmation never publishes a revision or grants Creator approval.

## PostgreSQL storage

[Migration 2](../../backend/ingestion/migrations.py) uses the existing direct
connection migration command `python -m backend.ingestion.migrations`.
The database schema version advances independently of the event format.

- Store each event once under `(tenant_id, event_id)`. Within a tenant and
  decision, every sequence after 1 must have a predecessor. The database
  generates `previous_sequence`. Producers still check exact revision identity.
- Flatten the revision and action into typed columns. For `decision.v1`,
  `action_kind = impact_confirmed` implies `trigger = leave_amendment` and
  `resolution = confirmed`. Only UUID references carry evidence.
- Insert the matching `decision_outbox` key in the same transaction. Delivery
  changes only `state`, `attempts` and `next_attempt_at`. The outbox never holds
  another copy of the event.
- Use a non-owner runtime role. Grant only the required reads, inserts and
  delivery column updates. A trigger also rejects updates, deletes and truncation
  of history. Database owners can change triggers. Tenant keys enforce
  referential integrity, while callers must authorize every read and write.

Include `decision_events`, `decision_outbox` and `leave_amendments` together
in catalog snapshots. Restore events before the two referencing tables.
Restore older backups with matching code before migrating.

Run the [database tests](../../tests/integration/test_decision_migration.py)
with `P0_RUN_LIVE_TESTS=1` and `P0_TEST_DATABASE_URL` pointing to the disposable
local P0 database (`p0source`, user `p0`). They create a temporary schema and
exercise mutations as a non-owner.

```sh
python -m pytest -q tests/integration/test_decision_migration.py tests/integration/test_leave_confirmation.py
```

## Decision lifecycle (migration 4)

Configure `OIDC_CREATOR_GROUP` separately from the workspace and Maintainer
groups. Creators review workspace decisions. Only the assigned Maintainer
can confirm, challenge, publish or propose an incident. Both roles can
dispute an active incident link. Only Creators resolve proposals and disputes.

The trusted revision producer supplies `impact` (nonfinancial, financial or
uncertain), `within_limits` and the supporting policy references. Only a
nonfinancial confirmation within limits can proceed directly to publication.
A challenge requires an evidence UUID and always escalates. Existing rows
without an assessment classification require Creator review. Corrections to
a policy require a new revision and fresh assessment.

Use `GET /api/v1/leave-amendments/lifecycle` for available actions, evidence
references, incident states and ordered history. For a challenge, include
`evidence_ref` in the original confirmation request. Subsequent actions use
`POST /api/v1/leave-amendments/{revision_id}/actions` with the current
`proposal_ref`, observed `sequence` and an `action` object. For example,
a Creator can send `{"kind":"approved"}` as the action. Incident actions
also require `incident_ref` and `evidence_ref` UUIDs. A repeat of the same
command at the same position returns the previous receipt. Refresh on 409.

| Action | Effect |
| --- | --- |
| approved / rejected | Allow or block publication of this revision. |
| published | Update the published_leave_policies catalog view through the immutable event. |
| proposed / declined | Keep the incident inactive. |
| confirmed / retained | Activate the incident or clear its dispute. |
| disputed | Keep the confirmed link active while flagging the dispute. |
| revoked | Exclude the link from future warnings after projection. |

The policy catalog records publication. Serving the revision through retrieval
still requires the separate indexing and effective-date checks. No graph or
vector consumer is enabled here. The worker entry point
`backend.workers.decision_outbox.dispatch_one(consume)` claims one ready event.
Consumers must use the supplied transaction for local effects and deduplicate
external deliveries by tenant and event ID. Failed attempts retry after 30
seconds on a subsequent invocation. Leave events pending until a consumer
is configured.

## Selective backfill (migration 5)

The review API and [projection selector](../../backend/ingestion/decision_projection.py)
share one eligibility rule. Include disagreements, explicit escalations, Creator
approvals and rejections, and active incident links. Disputed links remain
active. Revoking the last link removes a trace unless another reason qualifies it.
Publication, a missing legacy classification or an incident proposal alone
does not qualify a decision.

A trusted outcome producer can classify an outcome as `override`, `exception`
or `significant` using the optional `outcome_class` field. Unclassified
outcomes keep their original wire format. This field grants no approval
authority and does not validate an incident link.

For tenant replay, iterate `eligible_traces(db, tenant_id)` inside a transaction.
Each tuple contains the entire ordered history, including the original evidence
IDs. Reserve `dispatch_one(projection_consumer(replace))` for transactional
consumers. Use the independent receipts below for Neo4j and Chroma.

## Private decision projections (migration 6)

Run `python -m backend.ingestion.migrations` before upgrading readers or workers.
Grant reviewers read access to the two new views. Workers need event and view
reads and outbox read/insert/update access. Restrict insertion into
`deleted_decision_evidence` to trusted deletion operators.

Use a dedicated Neo4j instance with separate credentials and network access.
Set `DECISION_NEO4J_URI`, `DECISION_NEO4J_USER` and `DECISION_NEO4J_PASSWORD`.
The driver rejects the configured policy endpoint, but cannot detect every DNS
alias. Prevent policy readers from connecting to the private instance. Allow
constraint creation during initialization. Restrict direct Chroma access to
trusted services. Each workspace uses a separate hashed collection and the
existing ChromaService embedding configuration. Vector writes and searches
can incur provider charges. Only categorical summaries are embedded on write.

Schedule each delivery command independently for each tenant. Commands drain
available work and exit. Failures exit nonzero and defer the failed write for
30 seconds. Restart failed commands. Each worker reloads authoritative history
under a tenant and store lock. A crash before acknowledgment may repeat an
idempotent replacement. Lag measures seconds since the oldest unacknowledged
event per store, including retry gaps. Idle is zero and unknown is JSON null.

```sh
python -m backend.workers.decision_projections workspace deliver graph
python -m backend.workers.decision_projections workspace deliver vector
python -m backend.workers.decision_projections workspace lag
```

After a restore or projection schema change, rebuild each store separately.
This clears only the specified workspace in the selected store. Allow two
database connections per rebuild. Reads may be incomplete until replay finishes.

```sh
python -m backend.workers.decision_projections workspace rebuild graph
python -m backend.workers.decision_projections workspace rebuild vector
```

Use `DecisionGraph.evidence` and `DecisionVectors.search` with a server-authenticated
Reviewer and a catalog connection. An explicit context UUID referencing an
earlier decision in the same workspace identifies a precedent. Check access
to both decisions before showing the reference. Recorded outcomes alone
do not imply causation. Only active Creator-validated incidents get causal edges.

Run `python -m backend.workers.decision_projections workspace withdraw "$EVIDENCE_UUID"`
when removing evidence. This permanently hides affected reviews and traces,
retains immutable audit records, and queues removal from both stores. Run
both delivery commands to propagate removal. Source object erasure remains
the responsibility of the owning service. Keep deletion records in backups.

The integration test uses disposable PostgreSQL as above. Set `DECISION_TEST_PASSWORD`
only for a disposable local Neo4j at 127.0.0.1 port 19787 with user neo4j.
The test clears its workspace and uses a temporary persistent Chroma directory with local test vectors.

## Historical risk recommendations (migration 7)

Run migration 7 before upgrading. Keep `DECISION_RISK_ENABLED=false` until the
release checks pass. For an isolated trial set it to `true` on the review API,
configure the private graph and vector services above, and grant the API
read access to the projections, outbox, retained document metadata and source
storage. The API needs select, insert, update and delete on
`pending_risk_reviews`. This disposable table holds the latest pending display per
reviewer and revision. Refresh after restoring a backup. Completed snapshots
travel with the immutable decision events.

Chroma suggests candidates using the impact category. For this leave workflow,
an applicable constraint means the same policy UUID and version. A shared
dependency means an original context UUID still listed on the reviewed revision.
Remove retired dependencies from new revisions. The graph must also show a
rejection, active confirmed or disputed incident, or explicit `risk` outcome.
An override, exception or significant outcome alone does not establish risk.

The slower known projection determines freshness. The single known delay
suffices when the other is unknown. At or below `DECISION_RISK_MAX_LAG_SECONDS`
(default 300) a match is active. Older or entirely unknown freshness makes a
match advisory. Retrieval failure produces `unavailable` and a sanitized log.
No warning changes existing escalation, approval or publication authority.

Fetch the pending assessment or lifecycle list before confirming. Send the
latest server-issued `risk.review_id` as `review_id` with the proposal UUID.
A refresh supersedes earlier tabs. Missing or superseded receipts return 409.
Keeping an assessment under an active warning requires a nonblank `reason`
(up to 2000 characters). A challenge still requires its evidence UUID. The
first event saves the displayed evidence, sequence, delays, threshold, check
time and response atomically. Keep sensitive material out of the reason.
Historical cards show the saved assessment. Expansion fetches authorized
history again and identifies later events. Linked workspace documents must
still be retained, complete and unexpired. Downloads recheck access.

Disable the flag and refresh pending reviews to roll back live recommendations.
Existing audit records remain intact. The optional browser test uses
`RISK_TEST_CHROME` pointing to a local Chrome executable.

## Historical review and override rate (#115)

On the leave review page, expand **Policy evidence and review history** and
choose an event timestamp. The replay shows the original assessment separately
from subsequent actions through that time. The surrounding review card still
shows current history. Expand **Override rate across accessible decisions**
for the current report.

- `GET /api/v1/leave-amendments/{revision_id}/audit?as_of=2026-12-01T12:00:00Z`
  requires an offset-aware timestamp. The cutoff includes events recorded at
  that instant. A backdated event cannot appear until it and every preceding
  sequence have been recorded. A missing or inaccessible assessment returns 404.
- `GET /api/v1/leave-amendments/override-report` accepts the same optional
  `as_of` parameter, defaulting to now. The numerator counts distinct decisions
  with an explicit override outcome through the cutoff. The denominator counts
  all accessible recorded decisions, including superseded and routine reviews.
  Repeated outcomes and delivery retries cannot increase either count. The
  ratio is null for an empty scope. Confirming despite a warning does not itself
  classify an outcome as an override.

Both reads use PostgreSQL and enforce current workspace, assignment, Creator
and withdrawal rules even for earlier cutoffs. Replay uses the saved warning
and its original threshold. The largest known delay above that threshold
explains stale advice. Two missing delays mean unknown freshness. Reviews
predating risk capture have no snapshot. Neither read queries live projections
or changes a pending confirmation receipt.

## Recovery and rollback release gate ([#116](https://github.com/Senthilsivam41/kinegraph-v/issues/116))

The [release test](../../tests/integration/test_leave_confirmation.py) runs synthetic
leave decisions through FastAPI. Chrome requests are forwarded to TestClient.
The test uses a real PostgreSQL schema, dedicated Neo4j, embedded persistent
Chroma and deterministic local vectors. It pauses delivery by withholding
worker calls, then runs each consumer independently. No live recommendation
setting is changed.

### Reproduce

Use disposable stores only. Configure PostgreSQL as in the database tests above,
an empty Neo4j workspace on the local test port described under migration 6,
and Playwright with local Chrome. Supply the test password through the environment.
Run serially. The test rebuilds and clears the Neo4j test workspace.

```sh
export P0_RUN_LIVE_TESTS=1
: "${P0_TEST_DATABASE_URL:?Set the disposable PostgreSQL URL}"
: "${DECISION_TEST_PASSWORD:?Set the disposable Neo4j password}"
: "${RISK_TEST_CHROME:?Set the Chrome executable path}"
python -m pytest -q -s tests/integration/test_leave_confirmation.py \
  tests/integration/test_decision_migration.py tests/test_decision_events.py \
  tests/test_leave_authorization.py tests/test_decision_risk.py tests/integration/test_risk_browser.py
```

Require the release test and private projection test to pass without skips.
Treat missing prerequisites, a stale warning after recovery, or a partial write
as a failed gate.

### Local evidence, 2026-12-30

PostgreSQL 16.2, Neo4j Community 5.26.0 and Chroma 0.5.20. The targeted suite
passed 85 tests with no skips. The smoke suite passed 485 Python tests, four
browser-client tests and the DeepEval import check. The temporary environment
used PyArrow 21 with NumPy 1.26.4.

| Delivery stage | Observed graph lag (s) | Observed vector lag (s) | Configured limit (s) | API and browser |
| --- | ---: | ---: | ---: | --- |
| Disputed incident | 0 | 0 | 300 | Active |
| Revoked, both consumers paused | 0.020378 | 0.020718 | 300 | Active |
| Vector caught up | 0.057168 | 0 | 0 | Advisory |
| Both caught up | 0 | 0 | 300 | No match |
| Both rebuilt | 0 | 0 | 300 | No match |

These are individual samples of oldest pending event age. The zero-second
limit exercised the advisory path without waiting five minutes. The normal
limit stayed at 300 seconds outside that check. During the delay a revoked
incident still appeared disputed. Recovery removed the causal edge. Replay
preserved sequence 5, authorized edges, vector metadata and audit counts.

An injected outbox failure returned HTTP 503 and Chrome reported failure.
The amendment, event and outbox counts were unchanged. Retrying the same
review after removing the fault added one of each. With recommendations off,
a financial amendment still required Creator approval before publication.
The journey ended with three assessments, nine events and nine outbox rows.

### Rollback

1. Set `DECISION_RISK_ENABLED=false` on all review API instances and restart
   or redeploy them. Refresh open reviews to discard pending warning IDs.
2. Verify a new assessment has no recommendation, records its event and
   outbox row, and still follows approval and publication controls. Preserve
   historical snapshots and deletion records.
3. Keep delivery running where healthy. Repair failed consumers, drain pending
   work and check both lag values with the migration 6 commands. Rebuild only
   the affected store and workspace if replay diverges.
4. Repeat the isolated gate before considering enablement. Local tests do
   not establish hosted latency, provider quality or deployment readiness.
