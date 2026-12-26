"""Tenant-scoped selection from authoritative history for replay and outbox delivery."""
from contextlib import closing
from itertools import groupby

from sqlalchemy import text

from backend.ingestion.leave import projection_eligible, replay


def eligible_traces(db, tenant_id, decision_id=None):
    """Stream complete eligible histories, including the original evidence references."""
    query = "SELECT * FROM decision_events WHERE tenant_id=:tenant"
    if decision_id is not None:
        query += " AND decision_id=:decision"
    query += " ORDER BY decision_id, sequence"
    params = {"tenant": tenant_id, "decision": decision_id}
    with db.execute(text(query).execution_options(yield_per=256), params) as rows:
        for _, events in groupby(rows.mappings(), key=lambda row: row["decision_id"]):
            history = tuple(events)
            _, links = replay(history)
            if projection_eligible(history, links):
                yield history


def projection_consumer(replace):
    """Adapt a transactional replace/delete consumer to dispatch_one."""
    def consume(db, event):
        tenant, decision = event["tenant_id"], event["decision_id"]
        # A delivery identifies the decision. Its contents may already be obsolete.
        if not tenant or not decision:
            raise ValueError("A delivery requires tenant and decision IDs")
        with closing(eligible_traces(db, tenant, decision)) as traces:
            history = next(traces, ())
        replace(db, tenant, decision, history)

    return consume
