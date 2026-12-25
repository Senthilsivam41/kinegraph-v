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
