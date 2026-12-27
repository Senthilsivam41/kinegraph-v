"""Independent, at-least-once projection delivery from the decision outbox."""
from contextlib import nullcontext

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from backend.ingestion import store
from backend.ingestion.decision_projection import projection_consumer


def _lock(db, tenant, name):
    if not tenant:
        raise ValueError("Tenant required")
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:tenant, :seed))"),
               {"tenant": tenant, "seed": 107 if name == "graph" else 108})


def lag_seconds(engine, tenant, name):
    if name not in ("graph", "vector"):
        raise ValueError("Unknown projection")
    try:
        # Keep a failed lag query from aborting the caller's review transaction.
        connection = nullcontext(engine) if isinstance(engine, Connection) else engine.connect()
        with connection as db, db.begin_nested():
            return db.execute(text(f"""
                SELECT COALESCE(GREATEST(0, extract(epoch FROM statement_timestamp()-min(e.recorded_time))),0)::float
                FROM decision_outbox o JOIN decision_events e USING (tenant_id,event_id)
                WHERE o.tenant_id=:tenant AND o.{name}_at IS NULL
            """), {"tenant": tenant}).scalar_one()
    except SQLAlchemyError:
        return None


def withdraw_evidence(engine, tenant, ref):
    """Trusted deletion hook. Block reads and durably enqueue both removals."""
    with engine.begin() as db:
        _lock(db, tenant, "graph")
        _lock(db, tenant, "vector")
        db.execute(text("""INSERT INTO deleted_decision_evidence(tenant_id,evidence_ref)
                           VALUES (:tenant,:ref) ON CONFLICT DO NOTHING"""), dict(tenant=tenant, ref=ref))
        db.execute(text("""
            UPDATE decision_outbox o SET state='pending', graph_at=NULL,vector_at=NULL,
                graph_retry=NULL,vector_retry=NULL,next_attempt_at=now()
            FROM decision_events e JOIN withdrawn_decisions w USING (tenant_id,decision_id)
            WHERE o.tenant_id=:tenant AND e.tenant_id=o.tenant_id AND e.event_id=o.event_id
              AND w.evidence_ref=:ref
        """), {"tenant": tenant, "ref": ref})


def deliver(engine, tenant, target):
    """Refresh one decision. A failed store does not roll back another store's receipt."""
    name = target.name
    if name not in ("graph", "vector"):
        raise ValueError("Unknown projection")
    other = "graph" if name == "vector" else "vector"
    with engine.begin() as db:
        _lock(db, tenant, name)
        event = db.execute(text(f"""
            SELECT e.tenant_id,e.decision_id,e.sequence FROM decision_events e
            JOIN decision_outbox o USING (tenant_id,event_id)
            WHERE o.tenant_id=:tenant AND o.{name}_at IS NULL
              AND (o.{name}_retry IS NULL OR o.{name}_retry <= now())
            ORDER BY e.recorded_time,e.event_id LIMIT 1
        """), {"tenant": tenant}).mappings().first()
        if not event:
            return False
        # Never acknowledge events appended during the external write.
        params = dict(tenant=tenant, decision=event["decision_id"])
        params["upto"] = db.execute(text("""SELECT max(sequence) FROM decision_events
            WHERE tenant_id=:tenant AND decision_id=:decision"""), params).scalar_one()
        try:
            projection_consumer(lambda conn, t, d, history: target.replace(t, d, history))(db, event)
        except Exception as exc:
            failure = exc
            change = f"{name}_retry=now()+interval '30 seconds'"
        else:
            failure = None
            change = f"""{name}_at=now(), {name}_retry=NULL,
                state=CASE WHEN o.{other}_at IS NOT NULL THEN 'dispatched' ELSE 'pending' END"""
        db.execute(text(f"""UPDATE decision_outbox o SET attempts=attempts+1, {change}
            FROM decision_events e WHERE e.tenant_id=:tenant AND e.decision_id=:decision
                AND e.sequence<=:upto AND o.tenant_id=e.tenant_id AND o.event_id=e.event_id
                AND o.{name}_at IS NULL"""), params)
    if failure:
        raise failure
    return True


def rebuild(engine, tenant, target):
    if target.name not in ("graph", "vector"):
        raise ValueError("Unknown projection")
    name = target.name
    # Hold the lock across both the durable reset and the external clear.
    with engine.begin() as lock:
        _lock(lock, tenant, name)
        with engine.begin() as db:
            db.execute(text(f"""INSERT INTO decision_outbox (tenant_id,event_id)
                SELECT tenant_id,event_id FROM decision_events WHERE tenant_id=:tenant
                ON CONFLICT (tenant_id,event_id) DO UPDATE SET {name}_at=NULL,
                    {name}_retry=NULL,state='pending'"""), {"tenant": tenant})
        target.clear(tenant)
    while deliver(engine, tenant, target):
        pass


def main():
    import argparse
    import json
    import os
    import sys
    from uuid import UUID

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tenant")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("lag")
    commands.add_parser("withdraw").add_argument("ref", type=UUID)
    for action in ("deliver", "rebuild"):
        commands.add_parser(action).add_argument("store", choices=("graph", "vector"))
    args = parser.parse_args()
    engine, tenant = store._engine(), args.tenant
    if args.action == "lag":
        json.dump({name: lag_seconds(engine, tenant, name) for name in ("graph", "vector")}, sys.stdout)
        sys.stdout.write("\n")
        return
    if args.action == "withdraw":
        withdraw_evidence(engine, tenant, args.ref)
        return

    from backend.services.decision_stores import DecisionGraph, DecisionVectors
    if args.store == "graph":
        target = DecisionGraph(os.environ["DECISION_NEO4J_URI"], os.environ["DECISION_NEO4J_USER"],
                               os.environ["DECISION_NEO4J_PASSWORD"])
        close = target.driver.close
    else:
        from backend.services.chroma_service import ChromaService
        service = ChromaService()
        target = DecisionVectors(service.client, service.embeddings.embed_query)
        close = service.close
    try:
        if args.action == "rebuild":
            rebuild(engine, tenant, target)
        else:
            while deliver(engine, tenant, target):
                pass
    finally:
        close()


if __name__ == "__main__":
    main()
