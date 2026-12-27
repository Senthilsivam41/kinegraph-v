"""Versioned PostgreSQL migrations. Run only with the direct Neon connection."""

import os

from sqlalchemy import create_engine, text


MIGRATIONS = (
    (
        1,
        (
            """CREATE TABLE ingest_documents (
                doc_id uuid PRIMARY KEY,
                owner_sub text NOT NULL,
                idempotency_key text,
                content_sha256 text NOT NULL,
                source_key text,
                file_name text NOT NULL,
                kind text NOT NULL CHECK (kind IN ('pdf', 'docx', 'text')),
                metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
                size_bytes bigint NOT NULL CHECK (size_bytes > 0),
                state text NOT NULL CHECK (state IN ('uploading', 'accepted', 'processing', 'done', 'failed')),
                stage text NOT NULL,
                attempt integer NOT NULL DEFAULT 0,
                error_code text,
                validation jsonb,
                lease_until timestamptz,
                expires_at timestamptz,
                created_at timestamptz NOT NULL DEFAULT now(),
                updated_at timestamptz NOT NULL DEFAULT now(),
                completed_at timestamptz
            )""",
            "CREATE UNIQUE INDEX ingest_documents_idempotency ON ingest_documents(owner_sub, idempotency_key) WHERE idempotency_key IS NOT NULL",
            "CREATE INDEX ingest_documents_reconcile ON ingest_documents(state, lease_until, expires_at)",
            """CREATE TABLE ingest_stages (
                doc_id uuid NOT NULL REFERENCES ingest_documents(doc_id) ON DELETE CASCADE,
                stage text NOT NULL,
                state text NOT NULL,
                attempt integer NOT NULL DEFAULT 0,
                error_code text,
                updated_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (doc_id, stage)
            )""",
            """CREATE TABLE ingest_outbox (
                event_id uuid PRIMARY KEY,
                doc_id uuid NOT NULL REFERENCES ingest_documents(doc_id) ON DELETE CASCADE,
                kind text NOT NULL,
                state text NOT NULL DEFAULT 'pending',
                attempts integer NOT NULL DEFAULT 0,
                next_attempt_at timestamptz NOT NULL DEFAULT now(),
                created_at timestamptz NOT NULL DEFAULT now(),
                UNIQUE (doc_id, kind)
            )""",
            "CREATE INDEX ingest_outbox_pending ON ingest_outbox(state, next_attempt_at)",
        ),
    ),
    (
        2,
        (
            """CREATE TABLE decision_events (
                tenant_id text NOT NULL CHECK (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$'),
                event_id uuid NOT NULL,
                decision_id uuid NOT NULL,
                sequence bigint NOT NULL CHECK (sequence > 0),
                previous_sequence bigint GENERATED ALWAYS AS (NULLIF(sequence, 1) - 1) STORED,
                schema_version text NOT NULL CHECK (schema_version = 'decision.v1'),
                actor_id uuid NOT NULL,
                policy_id uuid NOT NULL,
                revision_id uuid NOT NULL,
                policy_version text NOT NULL CHECK (policy_version ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'),
                event_time timestamptz NOT NULL,
                recorded_time timestamptz NOT NULL,
                action_kind text NOT NULL,
                context_refs uuid[],
                proposal_ref uuid,
                outcome_ref uuid,
                PRIMARY KEY (tenant_id, event_id),
                UNIQUE (tenant_id, decision_id, sequence),
                FOREIGN KEY (tenant_id, decision_id, previous_sequence)
                    REFERENCES decision_events(tenant_id, decision_id, sequence),
                CHECK (
                    (action_kind = 'impact_confirmed' AND sequence = 1
                     AND context_refs IS NOT NULL AND cardinality(context_refs) > 0
                     AND array_position(context_refs, NULL) IS NULL
                     AND proposal_ref IS NOT NULL AND outcome_ref IS NULL)
                    OR
                    (action_kind = 'outcome_recorded' AND sequence > 1
                     AND context_refs IS NULL AND proposal_ref IS NULL AND outcome_ref IS NOT NULL)
                )
            )""",
            """CREATE FUNCTION reject_decision_history_change() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'decision_events is append-only' USING ERRCODE = '55000';
                END;
                $$""",
            """CREATE TRIGGER decision_events_append_only
                BEFORE UPDATE OR DELETE OR TRUNCATE ON decision_events
                FOR EACH STATEMENT EXECUTE FUNCTION reject_decision_history_change()""",
            """CREATE TABLE decision_outbox (
                tenant_id text NOT NULL,
                event_id uuid NOT NULL,
                state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'dispatched')),
                attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
                next_attempt_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (tenant_id, event_id),
                FOREIGN KEY (tenant_id, event_id) REFERENCES decision_events(tenant_id, event_id)
            )""",
            "CREATE INDEX decision_outbox_pending ON decision_outbox(next_attempt_at) WHERE state = 'pending'",
        ),
    ),
    (
        3,
        (
            """CREATE TABLE leave_amendments (
                tenant_id text NOT NULL,
                revision_id uuid NOT NULL,
                policy_id uuid NOT NULL,
                policy_version text NOT NULL CHECK (policy_version ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'),
                maintainer_id uuid NOT NULL,
                amendment_summary text NOT NULL CHECK (btrim(amendment_summary) <> ''),
                impact_assessment text NOT NULL CHECK (btrim(impact_assessment) <> ''),
                proposal_ref uuid NOT NULL,
                context_refs uuid[] NOT NULL CHECK (cardinality(context_refs) > 0
                    AND array_position(context_refs, NULL) IS NULL),
                is_current boolean NOT NULL DEFAULT true,
                confirmed_event_id uuid,
                PRIMARY KEY (tenant_id, revision_id),
                FOREIGN KEY (tenant_id, confirmed_event_id) REFERENCES decision_events(tenant_id, event_id)
            )""",
            "CREATE UNIQUE INDEX current_leave_amendment ON leave_amendments(tenant_id, policy_id) WHERE is_current",
            # Changing the assessed content requires a new revision, even before confirmation.
            """CREATE FUNCTION guard_leave_revision() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF NOT OLD.is_current OR
                       (OLD.confirmed_event_id IS NOT NULL AND NEW.confirmed_event_id IS DISTINCT FROM OLD.confirmed_event_id)
                       OR (to_jsonb(OLD) - 'is_current' - 'confirmed_event_id')
                          <> (to_jsonb(NEW) - 'is_current' - 'confirmed_event_id') THEN
                        RAISE EXCEPTION 'leave revision is immutable' USING ERRCODE = '55000';
                    END IF;
                    RETURN NEW;
                END;
                $$""",
            """CREATE TRIGGER guard_leave_revision BEFORE UPDATE ON leave_amendments
                FOR EACH ROW EXECUTE FUNCTION guard_leave_revision()""",
        ),
    ),
    (
        4,
        (
            """ALTER TABLE leave_amendments ADD COLUMN impact text NOT NULL DEFAULT 'uncertain'
                CHECK (impact IN ('nonfinancial','financial','uncertain')),
                ADD COLUMN within_limits boolean NOT NULL DEFAULT false""",
            """ALTER TABLE decision_events DROP CONSTRAINT decision_events_check,
                ADD COLUMN incident_ref uuid, ADD COLUMN evidence_ref uuid,
                ADD COLUMN impact text CHECK (impact IN ('nonfinancial','financial','uncertain')),
                ADD COLUMN escalated boolean,
                ADD CONSTRAINT decision_event_shape CHECK (
                    (action_kind IN ('impact_confirmed','impact_disputed') AND sequence = 1
                     AND context_refs IS NOT NULL AND cardinality(context_refs) > 0
                     AND array_position(context_refs, NULL) IS NULL AND proposal_ref IS NOT NULL
                     AND outcome_ref IS NULL AND incident_ref IS NULL)
                    OR (sequence > 1 AND context_refs IS NULL AND proposal_ref IS NULL AND (
                        (action_kind = 'outcome_recorded' AND outcome_ref IS NOT NULL AND incident_ref IS NULL)
                        OR (action_kind IN ('approved','rejected','published') AND incident_ref IS NULL AND outcome_ref IS NULL)
                        OR (action_kind IN ('proposed','confirmed','declined','disputed','retained','revoked')
                            AND incident_ref IS NOT NULL AND outcome_ref IS NULL)
                    )))""",
            """CREATE UNIQUE INDEX one_publication ON decision_events(tenant_id, revision_id)
                WHERE action_kind = 'published'""",
            """CREATE VIEW published_leave_policies AS
                SELECT DISTINCT ON (e.tenant_id, e.policy_id) e.tenant_id, e.policy_id, e.revision_id,
                       e.policy_version, a.amendment_summary, e.recorded_time AS published_at
                FROM decision_events e JOIN leave_amendments a USING (tenant_id, revision_id)
                WHERE e.action_kind = 'published'
                ORDER BY e.tenant_id, e.policy_id, e.recorded_time DESC, e.sequence DESC""",
        ),
    ),
    (
        5,
        (
            """ALTER TABLE decision_events ADD COLUMN outcome_class text
                CHECK (outcome_class IS NULL OR
                    (action_kind = 'outcome_recorded' AND outcome_class IN ('override','exception','significant')))""",
        ),
    ),
    (
        6,
        (
            """ALTER TABLE decision_outbox
                ADD COLUMN graph_at timestamptz, ADD COLUMN vector_at timestamptz,
                ADD COLUMN graph_retry timestamptz, ADD COLUMN vector_retry timestamptz""",
            """CREATE TABLE deleted_decision_evidence (
                tenant_id text NOT NULL, evidence_ref uuid NOT NULL,
                deleted_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, evidence_ref)
            )""",
            """CREATE TRIGGER preserve_evidence_deletions
                BEFORE UPDATE OR DELETE OR TRUNCATE ON deleted_decision_evidence
                FOR EACH STATEMENT EXECUTE FUNCTION reject_decision_history_change()""",
            """CREATE VIEW withdrawn_decisions AS
                SELECT e.tenant_id,e.decision_id,d.evidence_ref FROM decision_events e
                JOIN deleted_decision_evidence d ON d.tenant_id=e.tenant_id
                AND (d.evidence_ref=ANY(e.context_refs) OR d.evidence_ref IN
                    (e.proposal_ref,e.outcome_ref,e.incident_ref,e.evidence_ref))""",
            """CREATE VIEW available_leave_amendments AS SELECT a.* FROM leave_amendments a
                WHERE NOT EXISTS (SELECT 1 FROM deleted_decision_evidence d WHERE d.tenant_id=a.tenant_id
                    AND (d.evidence_ref=ANY(a.context_refs) OR d.evidence_ref=a.proposal_ref))
                AND NOT EXISTS (SELECT 1 FROM withdrawn_decisions w JOIN decision_events e
                    USING (tenant_id,decision_id) WHERE e.tenant_id=a.tenant_id AND e.event_id=a.confirmed_event_id)""",
        ),
    ),
    (
        7,
        (
            # Migration 5 used a PostgreSQL-generated name for this two-column check.
            """DO $$ DECLARE old_name name; BEGIN
                SELECT conname INTO STRICT old_name FROM pg_constraint
                WHERE conrelid='decision_events'::regclass AND contype='c'
                  AND pg_get_constraintdef(oid) LIKE '%outcome_class%';
                EXECUTE format('ALTER TABLE decision_events DROP CONSTRAINT %I',old_name);
            END $$""",
            """ALTER TABLE decision_events
                ADD CONSTRAINT decision_events_outcome_class_check CHECK (outcome_class IS NULL OR
                    (action_kind='outcome_recorded' AND outcome_class IN ('override','exception','significant','risk'))),
                ADD COLUMN risk_snapshot jsonb,
                ADD COLUMN reassessment_reason text""",
            """CREATE TABLE pending_risk_reviews (
                tenant_id text NOT NULL, revision_id uuid NOT NULL, actor_id uuid NOT NULL,
                review_id uuid NOT NULL, snapshot jsonb NOT NULL,
                PRIMARY KEY (tenant_id,revision_id,actor_id),
                FOREIGN KEY (tenant_id,revision_id) REFERENCES leave_amendments(tenant_id,revision_id)
            )""",
        ),
    ),
)


def migrate(url: str | None = None) -> None:
    """Apply each migration atomically; never use a pooled connection here."""
    # Keep the migration entry point independent from application settings so
    # it does not require provider keys or graph credentials just to migrate.
    direct_url = url or os.environ.get("INGEST_MIGRATION_DATABASE_URL")
    if not direct_url or "-pooler" in direct_url.split("@")[-1].split("/")[0]:
        raise ValueError("A direct INGEST_MIGRATION_DATABASE_URL is required")
    engine = create_engine(direct_url, pool_pre_ping=True)
    try:
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(482320)"))
            connection.execute(text("CREATE TABLE IF NOT EXISTS ingest_schema_migrations (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"))
        for version, statements in MIGRATIONS:
            with engine.begin() as connection:
                connection.execute(text("SELECT pg_advisory_xact_lock(482320)"))
                if connection.execute(text("SELECT 1 FROM ingest_schema_migrations WHERE version=:version"), {"version": version}).scalar():
                    continue
                for statement in statements:
                    connection.execute(text(statement))
                connection.execute(text("INSERT INTO ingest_schema_migrations(version) VALUES (:version)"), {"version": version})
    finally:
        engine.dispose()


if __name__ == "__main__":
    migrate()
