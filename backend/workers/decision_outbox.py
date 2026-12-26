"""One delivery per invocation. Consumers commit effects on the supplied connection."""
from sqlalchemy import text

from backend.ingestion import store


def dispatch_one(consume):
    with store._engine().begin() as db:
        event = db.execute(text("""
            SELECT e.* FROM decision_outbox o JOIN decision_events e USING (tenant_id,event_id)
            WHERE o.state='pending' AND o.next_attempt_at <= now()
              AND NOT EXISTS (
                SELECT 1 FROM decision_events p JOIN decision_outbox d USING (tenant_id,event_id)
                WHERE p.tenant_id=e.tenant_id AND p.decision_id=e.decision_id
                  AND p.sequence < e.sequence AND d.state='pending')
            ORDER BY o.next_attempt_at LIMIT 1 FOR UPDATE OF o SKIP LOCKED
        """)).mappings().first()
        if not event:
            return False
        try:
            with db.begin_nested():
                consume(db, event)
        except Exception as exc:
            failure = exc
        else:
            failure = None
        db.execute(text("""
            UPDATE decision_outbox SET attempts=attempts+1, state=:state,
                next_attempt_at=now()+interval '30 seconds'
            WHERE tenant_id=:tenant_id AND event_id=:event_id
        """), {**event, "state": "pending" if failure else "dispatched"})
    if failure:
        raise failure
    return True
